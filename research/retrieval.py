"""Immutable, traceable local research generations backed by Qdrant local mode.

qdrant-client is Apache-2.0. JSON snapshots are the authority, not the index.
Each read reloads that authority and rejects removed/disabled/revised evidence.
Article text is returned as inert plain data, preserving the exact raw character
slice for citation verification; callers must escape it when rendering HTML or
Markdown. Tools never fetch article URLs. Only configured model adapters use HTTP.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .providers import ProviderConfigurationError, _validate_vectors, tokens


class StaleSnapshotError(RuntimeError):
    """Source snapshot changed during construction; CURRENT was not activated."""


def _sha(value: bytes | str) -> str:
    return hashlib.sha256(value.encode('utf-8') if isinstance(value, str) else value).hexdigest()


def _json_write(path: Path, value) -> None:
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        json.dump(value, handle, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        handle.flush()
        os.fsync(handle.fileno())


@contextmanager
def _lock(path: Path, timeout: float = 30):
    """OS advisory lock released on errors/process exit; never delete lock inodes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a+b')
    handle.seek(0, os.SEEK_END)
    if handle.tell() == 0:
        handle.write(b'0')
        handle.flush()
    acquired = False
    deadline = time.monotonic() + timeout
    try:
        while not acquired:
            handle.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except (OSError, BlockingIOError):
                if time.monotonic() >= deadline:
                    raise TimeoutError('Research index is busy; lock wait timed out') from None
                time.sleep(0.025)
        yield
    finally:
        if acquired:
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def _load_snapshot(path: Path):
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("snapshot_size_limit")
    raw = path.read_bytes()
    snapshot = json.loads(raw.decode('utf-8-sig'))
    if snapshot.get('schema_version') != 1 or not isinstance(snapshot.get('articles'), list):
        raise ValueError('Research snapshot requires schema_version 1 and articles list')
    if len(snapshot['articles']) > 10000:
        raise ValueError('snapshot_article_limit')
    by_id = {}
    for article in snapshot['articles']:
        aid = str(article.get('id', ''))
        if not aid or aid in by_id:
            raise ValueError('Snapshot article IDs must be nonempty and unique')
        by_id[aid] = article
    authority = snapshot.get('authority')
    revision = b''
    if authority:
        # Only Node's operator-owned snapshot chooses these paths. Tools cannot.
        # Read SQLite in mode=ro, including while collector changes the database.
        import sqlite3
        db_path = Path(authority['db_path']).resolve()
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True, timeout=5) as db:
            db.row_factory = sqlite3.Row
            columns={row['name'] for row in db.execute('PRAGMA table_info(content_articles)')}
            fields=['id','canonical_url','title','content_status','content_text','published_at'] + [k for k in ('modified_at','event_at') if k in columns]
            facts = {row['id']: dict(row) for row in db.execute('SELECT '+','.join(fields)+' FROM content_articles')}
        source_bytes = Path(authority['sources_path']).read_bytes()
        source_config = json.loads(source_bytes.decode('utf-8-sig'))
        enabled = {row['id']:row for row in source_config['sources'] if row.get('enabled',True)}
        revision = json.dumps(facts, sort_keys=True, ensure_ascii=False).encode('utf-8') + source_bytes
        for aid, value in list(by_id.items()):
            live = facts.get(aid)
            sources = [source for source in value.get('sources',[]) if source.get('source_id') in enabled and enabled[source['source_id']].get('kind',source.get('kind'))==source.get('kind')]
            same = live is not None and all(live.get(k) == value.get(k) for k in fields if k!='id')
            by_id[aid] = {**value, 'sources': sources, 'enabled': bool(same and sources and value.get('enabled'))}
    return snapshot, by_id, _sha(raw + revision)


def _body(article: dict) -> str:
    if article.get('content_status') in {'full_text', 'source_summary'}:
        return str(article.get('content_text') or article.get('title') or '')
    return str(article.get('title') or '')


def _enabled_sources(article: dict) -> list[dict]:
    return [source for source in article.get('sources', [])
            if isinstance(source, dict) and source.get('enabled', True) is not False]


def _enabled(article: dict) -> bool:
    return article.get('enabled') is True and bool(_enabled_sources(article))


def _date(value: str | None, *, upper: bool = False):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T[0-9:.]+(?:Z|[+\-]\d{2}:?\d{2})?)?', value):
        raise ValueError('Dates must be ISO 8601 timestamps or YYYY-MM-DD')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    parsed = parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    if upper and len(value) == 10:
        parsed += timedelta(days=1) - timedelta(microseconds=1)
    return parsed


def _publication(article: dict):
    if article.get('publication_precision') in (None, 'unknown'):
        return None
    try:
        return _date(article.get('published_at'))
    except (ValueError, TypeError):
        return None


def _split(text: str, size: int = 1200, overlap: int = 160):
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            boundary = text.rfind('\n', start + size // 2, end)
            if boundary > start:
                end = boundary + 1
        if text[start:end].strip():
            yield start, end, text[start:end]
        if end == len(text):
            break
        start = max(start + 1, end - overlap)


class ResearchIndex:
    """Snapshot-driven retrieval; model calls require explicitly injected providers.

    keyword works offline. vector/hybrid require embedding, rerank additionally
    requires reranker. Returned start/end are Python Unicode character offsets
    into the exact read_article().content_text. No tool accepts arbitrary URLs.
    """

    def __init__(self, root: Path, snapshot: Path, embedding=None, reranker=None):
        self.root, self.snapshot = Path(root).resolve(), Path(snapshot).resolve()
        self.embedding, self.reranker = embedding, reranker

    def _current(self):
        current = self.root / 'CURRENT'
        if not current.exists():
            return None, None
        manifest = json.loads(current.read_text(encoding='utf-8'))
        generation = manifest.get('generation', '')
        if not re.fullmatch(r'gen-[a-f0-9]{32}', generation):
            raise ValueError('Invalid index generation manifest')
        path = self.root / 'generations' / generation
        return path, json.loads((path / 'data.json').read_text(encoding='utf-8'))

    def build(self) -> dict:
        """Reuse unchanged chunks/vectors, then atomically activate a full generation.

        A failed/stale build leaves CURRENT untouched. Generations are immutable;
        abandoned staging paths are deliberately retained for diagnosis. The lock
        covers both generation construction and activation and is always released.
        """
        from qdrant_client import QdrantClient, models
        self.root.mkdir(parents=True, exist_ok=True)
        with _lock(self.root / 'build.lock'):
            _, articles, snapshot_hash = _load_snapshot(self.snapshot)
            _, previous = self._current()
            fingerprint = str(self.embedding.fingerprint) if self.embedding is not None else None
            if previous and previous.get('snapshot_sha256') == snapshot_hash and previous.get('embedding_fingerprint') == fingerprint:
                return {'generation': previous['generation'], 'snapshot_sha256': snapshot_hash, 'unchanged': True, 'chunks': len(previous['chunks']), 'embedding_fingerprint': fingerprint, 'embedded_chunks': 0, 'reused_chunks': len(previous['chunks']), 'reused_vectors': sum('vector' in c for c in previous['chunks']), 'embedding_label': previous.get('embedding_label')}
            previous_chunks = {chunk['chunk_id']: chunk for chunk in (previous or {}).get('chunks', [])}
            reusable_vectors = {}
            if fingerprint is not None and (previous or {}).get('embedding_fingerprint') == fingerprint:
                reusable_vectors = {chunk['chunk_hash']: chunk['vector'] for chunk in previous_chunks.values()
                                    if chunk.get('vector') is not None}
            chunks, reused_chunks, reused_vectors = [], 0, 0
            for aid, article in sorted(articles.items()):
                if not _enabled(article):
                    continue
                text = _body(article)
                body_hash = _sha(text)
                for start, end, fragment in _split(text):
                    chunk_id = _sha(f'{aid}:{body_hash}:{start}:{end}')
                    chunk_hash = _sha(fragment)
                    previous_chunk = previous_chunks.get(chunk_id)
                    chunk = {
                        'chunk_id': chunk_id, 'article_id': aid, 'body_version': body_hash,
                        'content_hash': body_hash, 'chunk_hash': chunk_hash,
                        'start': start, 'end': end, 'text': fragment,
                        'terms': dict(Counter(tokens(str(article.get('title', '')) + ' ' + fragment))),
                    }
                    if previous_chunk is not None:
                        reused_chunks += 1
                    if self.embedding is not None and chunk_hash in reusable_vectors:
                        chunk['vector'] = reusable_vectors[chunk_hash]
                        reused_vectors += 1
                    chunks.append(chunk)
                    if len(chunks) > 20000:
                        raise ValueError("index_chunk_limit")
            pending = [chunk for chunk in chunks if self.embedding is not None and 'vector' not in chunk]
            # Deduplicate identical new chunks before paying for external embeddings.
            unique = {}
            for chunk in pending:
                unique.setdefault(chunk['chunk_hash'], chunk['text'])
            new_vectors = {}
            unique_items = list(unique.items())
            for offset in range(0, len(unique_items), 64):
                batch = unique_items[offset:offset + 64]
                vectors = _validate_vectors(self.embedding.embed([text for _, text in batch]), len(batch))
                new_vectors.update({key: vector for (key, _), vector in zip(batch, vectors)})
            for chunk in pending:
                chunk['vector'] = new_vectors[chunk['chunk_hash']]
            dimensions = len(chunks[0]['vector']) if chunks and self.embedding is not None else None
            if self.embedding is not None and chunks:
                _validate_vectors([chunk['vector'] for chunk in chunks], len(chunks), dimensions)
            generation = 'gen-' + uuid.uuid4().hex
            generations = self.root / 'generations'
            generations.mkdir(exist_ok=True)
            stage = generations / ('.building-' + generation)
            stage.mkdir()
            data = {'schema_version': 1, 'generation': generation, 'snapshot_sha256': snapshot_hash,
                    'embedding_fingerprint': fingerprint,
                    'embedding_label': getattr(self.embedding, 'label', None),
                    'dimensions': dimensions, 'chunks': chunks}
            client = QdrantClient(path=str(stage / 'qdrant'))
            try:
                vectors_config = models.VectorParams(size=dimensions, distance=models.Distance.COSINE) if dimensions else {}
                client.create_collection('articles', vectors_config=vectors_config)
                for offset in range(0, len(chunks), 128):
                    points = [models.PointStruct(id=str(uuid.UUID(chunk['chunk_id'][:32])),
                                                 vector=chunk.get('vector', {}),
                                                 payload={'chunk_id': chunk['chunk_id'], 'article_id': chunk['article_id']})
                              for chunk in chunks[offset:offset + 128]]
                    client.upsert('articles', points=points, wait=True)
            finally:
                client.close()
            _json_write(stage / 'data.json', data)
            # Snapshot bytes are rechecked inside the activation lock immediately
            # before CURRENT changes. Searches revalidate again independently.
            if _load_snapshot(self.snapshot)[2] != snapshot_hash:
                raise StaleSnapshotError('Snapshot changed during build; generation was not activated')
            os.replace(stage, generations / generation)
            manifest = {'schema_version': 1, 'generation': generation,
                        'snapshot_sha256': snapshot_hash, 'embedding_fingerprint': fingerprint}
            temporary = self.root / ('CURRENT.' + uuid.uuid4().hex + '.tmp')
            _json_write(temporary, manifest)
            if _load_snapshot(self.snapshot)[2] != snapshot_hash:
                raise StaleSnapshotError('Snapshot changed before activation; CURRENT is unchanged')
            os.replace(temporary, self.root / 'CURRENT')
            return {**manifest, 'articles': len({chunk['article_id'] for chunk in chunks}),
                    'chunks': len(chunks), 'reused_chunks': reused_chunks,
                    'reused_vectors': reused_vectors, 'embedded_chunks': len(new_vectors),
                    'embedding_label': data['embedding_label']}

    @staticmethod
    def _eligible(article, start, end, sources, topic):
        if not _enabled(article):
            return False
        if topic is not None and topic not in article.get('topics', []):
            return False
        if sources and not any(any(str(source.get(key, '')) in sources for key in ('source_id', 'name', 'kind'))
                               for source in _enabled_sources(article)):
            return False
        if start is not None or end is not None:
            published = _publication(article)
            if published is None or (start is not None and published < start) or (end is not None and published > end):
                return False
        return True

    @staticmethod
    def _valid_chunk(chunk, articles, start, end, sources, topic):
        article = articles.get(chunk['article_id'])
        if article is None or not ResearchIndex._eligible(article, start, end, sources, topic):
            return False
        body = _body(article)
        return (_sha(body) == chunk['body_version'] and
                body[chunk['start']:chunk['end']] == chunk['text'])

    @staticmethod
    def _lexical(query_terms, chunks):
        if not chunks or not query_terms:
            return []
        frequencies = Counter()
        for chunk in chunks:
            frequencies.update(set(chunk['terms']).intersection(query_terms))
        ranked = []
        for chunk in chunks:
            score = sum((1 + math.log(chunk['terms'].get(term, 0))) *
                        math.log(1 + len(chunks) / (1 + frequencies[term]))
                        for term in query_terms if chunk['terms'].get(term, 0))
            if score > 0:
                ranked.append((chunk['chunk_id'], score))
        return sorted(ranked, key=lambda item: (-item[1], item[0]))

    def search_articles(self, query, mode='hybrid', limit=8, start=None, end=None,
                        sources=None, topic=None) -> list[dict]:
        """Search current evidence with original-publication, source and topic filters.

        Modes: keyword, vector, hybrid (RRF), rerank (RRF then injected scorer).
        Bounds: nonempty query <=2000 chars, limit 1..20, <=32 source filters.
        One strongest chunk per distinct body/dedup group supplies diverse citations.
        """
        if not isinstance(query, str) or not query.strip() or len(query) > 2000:
            raise ValueError('Query must contain 1 to 2000 characters')
        if mode not in {'keyword', 'vector', 'hybrid', 'rerank'}:
            raise ValueError('Unknown retrieval mode')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError('limit must be an integer between 1 and 20')
        if sources is not None and (not isinstance(sources, (list, tuple)) or len(sources) > 32 or
                                    any(not isinstance(value, str) or len(value) > 200 for value in sources)):
            raise ValueError('sources must be a list of at most 32 source IDs, names or kinds')
        if topic is not None and (not isinstance(topic, str) or len(topic) > 120):
            raise ValueError('topic must be a string of at most 120 characters')
        start_date, end_date = _date(start), _date(end, upper=True)
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ValueError('Date start must precede end')
        if mode != 'keyword' and self.embedding is None:
            raise ProviderConfigurationError(f'{mode} requires an explicitly configured embedding provider')
        if mode == 'rerank' and self.reranker is None:
            raise ProviderConfigurationError('rerank requires an explicitly configured reranker')
        _, articles, _ = _load_snapshot(self.snapshot)
        generation_path, data = self._current()
        if data is None:
            return []
        if mode != 'keyword' and data.get('embedding_fingerprint') != str(self.embedding.fingerprint):
            raise ProviderConfigurationError('Embedding provider differs from index; rebuild with the configured provider')
        candidates = [chunk for chunk in data['chunks']
                      if self._valid_chunk(chunk, articles, start_date, end_date, sources, topic)]
        if not candidates:
            return []
        by_chunk = {chunk['chunk_id']: chunk for chunk in candidates}
        keyword_rank = self._lexical(set(tokens(query)), candidates) if mode != 'vector' else []
        vector_rank = []
        if mode != 'keyword':
            from qdrant_client import QdrantClient, models
            vector = _validate_vectors(self.embedding.embed([query]), 1, data['dimensions'])[0]
            # Snapshot validation happens before candidate generation and after
            # ranking, so stale top hits cannot starve valid keyword/vector hits.
            allowed = list(by_chunk)
            with _lock(self.root / ('query-' + data['generation'] + '.lock')):
                client = QdrantClient(path=str(generation_path / 'qdrant'))
                try:
                    response = client.query_points('articles', query=vector,
                        query_filter=models.Filter(must=[models.FieldCondition(
                            key='chunk_id', match=models.MatchAny(any=allowed))]),
                        limit=len(allowed), with_payload=True)
                    vector_rank = [(point.payload['chunk_id'], float(point.score)) for point in response.points]
                finally:
                    client.close()
        def diverse(ranking):
            chosen, ids, bodies, groups = [], set(), set(), set()
            for cid, score in ranking:
                chunk = by_chunk[cid]
                aid, body = chunk['article_id'], chunk['body_version']
                group = articles[aid].get('dedup_key')
                if aid in ids or body in bodies or (group and group in groups):
                    continue
                chosen.append((cid,score)); ids.add(aid); bodies.add(body)
                if group: groups.add(group)
            return chosen
        # Collapse article/reprint groups before candidate cutoffs, so one long
        # source cannot consume all vector candidates or the rerank budget.
        keyword_rank, vector_rank = diverse(keyword_rank), diverse(vector_rank)
        if mode == 'keyword':
            ranked = keyword_rank
        elif mode == 'vector':
            ranked = vector_rank
        else:
            scores = Counter()
            for ranking in (keyword_rank, vector_rank):
                for rank, (cid, _) in enumerate(ranking[:max(64, limit * 8)], 1):
                    scores[cid] += 1 / (60 + rank)
            ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        if mode == 'rerank':
            pool = diverse(ranked)[:128]
            scores = self.reranker.rerank(query, [by_chunk[cid]['text'] for cid, _ in pool])
            if len(scores) != len(pool) or any(not math.isfinite(float(value)) for value in scores):
                raise ValueError('Reranker returned invalid scores')
            ranked = sorted([(cid, float(score)) for (cid, _), score in zip(pool, scores)],
                            key=lambda item: (-item[1], item[0]))
        # Reload on every query AND after provider calls, which may take seconds.
        _, latest, _ = _load_snapshot(self.snapshot)
        output, seen_bodies, seen_keys, seen_articles = [], set(), set(), set()
        for cid, score in ranked:
            chunk = by_chunk[cid]
            if not self._valid_chunk(chunk, latest, start_date, end_date, sources, topic):
                continue
            article = latest[chunk['article_id']]
            body_hash, dedup_key = chunk['body_version'], article.get('dedup_key')
            if article['id'] in seen_articles or body_hash in seen_bodies or (dedup_key and dedup_key in seen_keys):
                continue
            available_sources = _enabled_sources(article)
            matched = [source for source in available_sources
                       if sources and any(str(source.get(key, '')) in sources for key in ('source_id', 'name', 'kind'))]
            source = (matched or available_sources)[0]
            result = {key: chunk[key] for key in ('chunk_id', 'article_id', 'body_version', 'content_hash',
                                                   'start', 'end', 'text')}
            result.update(title=article.get('title', ''), source_url=article.get('canonical_url'),
                          published_at=article.get('published_at'), modified_at=article.get('modified_at'),
                          event_at=article.get('event_at'), source_kind=source.get('kind', 'unknown'),
                          source_id=source.get('source_id'), dedup_key=dedup_key, score=float(score),
                          content_status=article.get('content_status'),
                          publication_precision=article.get('publication_precision'), retrieval_mode=mode,
                          embedding_label=data.get('embedding_label') if mode != 'keyword' else None,
                          reranker_label=getattr(self.reranker, 'label', None) if mode == 'rerank' else None)
            output.append(result)
            seen_articles.add(article['id'])
            seen_bodies.add(body_hash)
            if dedup_key:
                seen_keys.add(dedup_key)
            if len(output) == limit:
                break
        return output

    def read_article(self, article_id) -> dict:
        """Read current enabled snapshot content; old generations are never consulted."""
        _, articles, _ = _load_snapshot(self.snapshot)
        article = articles.get(str(article_id))
        if article is None or not _enabled(article):
            raise KeyError('Article is unavailable or disabled')
        body = _body(article)
        return {**article, 'id': str(article['id']), 'content_text': body,
                'content_hash': _sha(body), 'body_version': _sha(body),
                'sources': _enabled_sources(article)}

    def get_event_history(self, article_id) -> list[dict]:
        """Return currently enabled members of the article's explicit event group.

        Event membership is authoritative snapshot data. Similarity does not invent
        a common event; original publication dates determine history ordering.
        """
        snapshot, articles, _ = _load_snapshot(self.snapshot)
        aid = str(article_id)
        article = articles.get(aid)
        if article is None or not _enabled(article):
            raise KeyError('Article is unavailable or disabled')
        related = {aid}
        event_id = article.get('event_id')
        for event in snapshot.get('events', []):
            members = [str(value) for value in event.get('article_ids', [])]
            if aid in members or (event_id and str(event.get('id')) == str(event_id)):
                related.update(members)
        if event_id:
            related.update(key for key, value in articles.items() if value.get('event_id') == event_id)
        history = []
        for member in related:
            value = articles.get(member)
            if value is not None and _enabled(value):
                body = _body(value)
                history.append({**value, 'id': member, 'content_text': body,
                                'content_hash': _sha(body), 'body_version': _sha(body),
                                'sources': _enabled_sources(value)})
        history.sort(key=lambda value: (_publication(value) is None,
                                        _publication(value) or datetime.max.replace(tzinfo=timezone.utc), value['id']))
        return history
