import json

from research.retrieval import ResearchIndex


def write_snapshot(path, articles):
    path.write_text(json.dumps({'schema_version': 1, 'articles': articles, 'events': []}), encoding='utf-8')


def article(aid='a', body='补丁修复 CVE-2026-12345 on GPT-4.1.', **extra):
    return {'id': aid, 'canonical_url': 'https://example.org/' + aid, 'title': '安全更新',
            'published_at': '2026-11-25T12:00:00Z', 'publication_precision': 'second',
            'content_status': 'full_text', 'content_text': body, 'enabled': True,
            'topics': ['security'], 'sources': [{'source_id': 'official', 'name': 'Vendor',
            'kind': 'official', 'url': 'https://example.org/feed'}], **extra}


def test_keyword_cjk_and_intact_identifiers(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    write_snapshot(snapshot, [article(), article('other', 'CVE-2026-12346 GPT-4.2 unrelated')])
    index = ResearchIndex(tmp_path / 'index', snapshot)
    index.build()
    assert [h['article_id'] for h in index.search_articles('CVE-2026-12345', mode='keyword')] == ['a']
    hit = index.search_articles('补丁', mode='keyword')[0]
    assert hit['article_id'] == 'a'
    assert hit['text'][hit['start']:hit['end']] == hit['text']
    assert [h['article_id'] for h in index.search_articles('GPT-4.1', mode='keyword')] == ['a']

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from research.providers import (
    HashDemoEmbedding, HTTPReranker, LexicalDemoReranker,
    OpenAIEmbeddingProvider, ProviderConfigurationError,
)
from research.retrieval import StaleSnapshotError


def test_live_snapshot_revokes_disabled_and_old_body_without_rebuild(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    rows = [article(), article('enabled', 'Still available security patch')]
    write_snapshot(snapshot, rows)
    index = ResearchIndex(tmp_path / 'index', snapshot)
    index.build()
    assert index.search_articles('CVE-2026-12345', mode='keyword')
    rows[0]['enabled'] = False
    write_snapshot(snapshot, rows)
    assert index.search_articles('CVE-2026-12345', mode='keyword') == []
    with pytest.raises(KeyError):
        index.read_article('a')
    rows[0]['enabled'] = True
    rows[0]['content_text'] = 'Replacement body CVE-2026-99999'
    # A producer accidentally retaining the supplied hash must not expose old text.
    rows[0]['content_sha256'] = hashlib.sha256(b'original body').hexdigest()
    write_snapshot(snapshot, rows)
    assert index.search_articles('CVE-2026-12345', mode='keyword') == []
    assert index.search_articles('CVE-2026-99999', mode='keyword') == []
    assert index.read_article('a')['content_text'] == 'Replacement body CVE-2026-99999'
    index.build()
    assert index.search_articles('CVE-2026-99999', mode='keyword')[0]['article_id'] == 'a'


def test_source_disable_filters_and_original_publication_dates(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    rows = [article('dated', 'Security patch original', modified_at='2026-12-01T00:00:00Z'),
            article('unknown', 'Security patch unknown', published_at=None, publication_precision='unknown'),
            article('date_only', 'Security patch day precision', published_at='2026-11-25', publication_precision='day'),
            article('other', 'Security patch elsewhere', topics=['ai'],
                    sources=[{'source_id': 'press', 'name': 'News', 'kind': 'tech_media'}])]
    write_snapshot(snapshot, rows)
    index = ResearchIndex(tmp_path / 'index', snapshot)
    index.build()
    hits = index.search_articles('Security', mode='keyword', start='2026-11-25', end='2026-11-25',
                                 sources=['official'], topic='security')
    assert {hit['article_id'] for hit in hits} == {'dated', 'date_only'}
    assert index.search_articles('Security', mode='keyword', start='2026-12-01') == []
    assert index.search_articles('Security', mode='keyword', sources=['press'])[0]['source_kind'] == 'tech_media'
    rows[0]['sources'][0]['enabled'] = False
    write_snapshot(snapshot, rows)
    assert 'dated' not in {hit['article_id'] for hit in index.search_articles('Security', mode='keyword')}
    with pytest.raises(ValueError):
        index.search_articles('Security', mode='keyword', start='2026-12-02', end='2026-11-01')


def test_exact_body_and_editorial_dedup_and_raw_offsets(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    raw = '🙂 Security **literal Markdown** <em>plain data</em>.\n' * 80
    rows = [article('a', raw), article('b', raw), article('c', 'Security distinct publisher report', dedup_key='same-event'),
            article('d', 'Security another syndication', dedup_key='same-event')]
    write_snapshot(snapshot, rows)
    index = ResearchIndex(tmp_path / 'index', snapshot)
    index.build()
    hits = index.search_articles('Security', mode='keyword', limit=20)
    assert len(hits) == 2
    for hit in hits:
        document = index.read_article(hit['article_id'])
        assert document['content_text'][hit['start']:hit['end']] == hit['text']
        assert document['body_version'] == hit['body_version']
    assert index.read_article('a')['content_text'] == raw


class CountingEmbedding(HashDemoEmbedding):
    def __init__(self, dimensions=128):
        super().__init__(dimensions)
        self.inputs = []

    def embed(self, texts):
        self.inputs.extend(texts)
        return super().embed(texts)


def test_incremental_reuses_vectors_and_model_fingerprint_invalidates(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    rows = [article('a', 'security original'), article('duplicate', 'security original')]
    write_snapshot(snapshot, rows)
    provider = CountingEmbedding()
    index = ResearchIndex(tmp_path / 'index', snapshot, provider)
    first = index.build()
    assert first['embedded_chunks'] == 1
    assert len(provider.inputs) == 1
    assert index.build()['reused_vectors'] == 2
    assert len(provider.inputs) == 1
    rows.append(article('new', 'security newly added'))
    write_snapshot(snapshot, rows)
    incremental = index.build()
    assert incremental['reused_chunks'] == 2 and incremental['embedded_chunks'] == 1
    new_provider = CountingEmbedding(32)
    rebuilt = ResearchIndex(tmp_path / 'index', snapshot, new_provider).build()
    assert rebuilt['reused_vectors'] == 0 and rebuilt['embedded_chunks'] == 2
    with pytest.raises(ProviderConfigurationError):
        index.search_articles('security', mode='vector')


def test_qdrant_persists_and_all_four_modes_are_explicit(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    write_snapshot(snapshot, [article(), article('b', 'unrelated database release')])
    provider = HashDemoEmbedding()
    index = ResearchIndex(tmp_path / 'index', snapshot, provider, LexicalDemoReranker())
    index.build()
    fresh = ResearchIndex(tmp_path / 'index', snapshot, HashDemoEmbedding(), LexicalDemoReranker())
    for mode in ('keyword', 'vector', 'hybrid', 'rerank'):
        hit = fresh.search_articles('补丁 CVE-2026-12345', mode=mode)[0]
        assert hit['article_id'] == 'a' and hit['retrieval_mode'] == mode
        if mode != 'keyword':
            assert hit['embedding_label'] == 'hash-demo-nonsemantic'
        if mode == 'rerank':
            assert hit['reranker_label'] == 'lexical-demo-nonsemantic'
    offline = ResearchIndex(tmp_path / 'offline', snapshot)
    offline.build()
    for mode in ('vector', 'hybrid', 'rerank'):
        with pytest.raises(ProviderConfigurationError):
            offline.search_articles('security', mode=mode)
    with pytest.raises(ProviderConfigurationError):
        ResearchIndex(tmp_path / 'index', snapshot, provider).search_articles('patch', mode='rerank')


def test_stale_build_cannot_activate_and_lock_releases_for_waiting_builder(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    write_snapshot(snapshot, [article('old', 'old security body')])
    root = tmp_path / 'index'
    ResearchIndex(root, snapshot).build()
    current_before = (root / 'CURRENT').read_bytes()
    entered, release = threading.Event(), threading.Event()

    class DelayedEmbedding(HashDemoEmbedding):
        def embed(self, texts):
            entered.set()
            assert release.wait(10), 'test failed to release provider'
            return super().embed(texts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        stale = pool.submit(ResearchIndex(root, snapshot, DelayedEmbedding()).build)
        assert entered.wait(10)
        write_snapshot(snapshot, [article('new', 'new security body')])
        following = pool.submit(ResearchIndex(root, snapshot).build)
        assert (root / 'CURRENT').read_bytes() == current_before
        release.set()
        with pytest.raises(StaleSnapshotError):
            stale.result(timeout=15)
        assert following.result(timeout=15)['articles'] == 1
    fresh = ResearchIndex(root, snapshot)
    assert fresh.search_articles('old', mode='keyword') == []
    assert fresh.search_articles('new', mode='keyword')[0]['article_id'] == 'new'


def test_snapshot_rechecked_after_slow_provider_query(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    rows = [article()]
    write_snapshot(snapshot, rows)

    class RevokingEmbedding(HashDemoEmbedding):
        revoke = False

        def embed(self, texts):
            if self.revoke:
                rows[0]['enabled'] = False
                write_snapshot(snapshot, rows)
            return super().embed(texts)

    provider = RevokingEmbedding()
    index = ResearchIndex(tmp_path / 'index', snapshot, provider)
    index.build()
    provider.revoke = True
    assert index.search_articles('CVE-2026-12345', mode='vector') == []


def test_event_history_uses_explicit_membership_and_filters_current_disabled(tmp_path):
    snapshot = tmp_path / 'snapshot.json'
    rows = [article('a', 'original', published_at='2026-11-20T12:00:00Z'),
            article('b', 'update', published_at='2026-11-21T12:00:00Z'),
            article('c', 'hidden', enabled=False), article('other', 'unrelated')]
    snapshot.write_text(json.dumps({'schema_version': 1, 'articles': rows,
                                   'events': [{'id': 'event-1', 'article_ids': ['a', 'b', 'c']}]}), encoding='utf-8')
    index = ResearchIndex(tmp_path / 'index', snapshot)
    assert [item['id'] for item in index.get_event_history('b')] == ['a', 'b']
    assert [item['id'] for item in index.get_event_history('other')] == ['other']


@pytest.mark.parametrize('options', [{'limit': 0}, {'limit': 21}, {'limit': True}, {'mode': 'magic'},
                                    {'sources': 'official'}, {'start': 'yesterday'}, {'query': ''}])
def test_public_search_bounds_reject_unbounded_or_invalid_requests(tmp_path, options):
    snapshot = tmp_path / 'snapshot.json'
    write_snapshot(snapshot, [])
    index = ResearchIndex(tmp_path / 'index', snapshot)
    request = {'query': 'patch', 'mode': 'keyword', **options}
    with pytest.raises(ValueError):
        index.search_articles(**request)


def test_real_http_adapters_use_configured_endpoints_validate_and_order_scores(monkeypatch):
    import httpx
    calls = []

    def handler(request):
        calls.append((str(request.url), json.loads(request.content)))
        assert request.headers['Authorization'] == 'Bearer test-key'
        if request.url.path == '/v1/embeddings':
            return httpx.Response(200, json={'data': [{'index': 1, 'embedding': [0, 1]},
                                                     {'index': 0, 'embedding': [1, 0]}]})
        return httpx.Response(200, json={'results': [{'index': 1, 'relevance_score': 0.9},
                                                    {'index': 0, 'relevance_score': 0.2}]})

    actual_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: actual_client(transport=httpx.MockTransport(handler), **kwargs))
    embedding = OpenAIEmbeddingProvider('https://configured.example/v1', 'embed-v1', 'test-key', dimensions=2)
    assert embedding.embed(['first', 'second']) == [[1.0, 0.0], [0.0, 1.0]]
    reranker = HTTPReranker('https://configured.example/rerank', 'rank-v1', 'test-key')
    assert reranker.rerank('question', ['first', 'second']) == [0.2, 0.9]
    assert calls[0][0] == 'https://configured.example/v1/embeddings'
    assert calls[0][1]['input'] == ['first', 'second']
    assert calls[1][1]['query'] == 'question'
    assert 'test-key' not in embedding.fingerprint
    with pytest.raises(ProviderConfigurationError):
        OpenAIEmbeddingProvider('http://unconfigured.example/v1', 'embed', 'key')
