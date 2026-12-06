import asyncio
import json
import sqlite3
import time
import subprocess
import sys
from pathlib import Path
import pytest
from research.agent import ProviderBudget, ResearchTools, Rejected, run_task
from research.retrieval import ResearchIndex, StaleSnapshotError
from research.providers import HashDemoEmbedding
from research.tasks import TaskStore
from research.test_retrieval import article, write_snapshot


def test_async_budget_stops_before_eleventh_provider_request():
    calls = []
    async def provider(**kwargs):
        calls.append(kwargs)
        return type('Response', (), {'usage': None})()
    budget = ProviderBudget(time.monotonic()+30, lambda *a, **k:None)
    guarded = budget.wrap_async(provider, 'verification')
    async def run():
        for _ in range(10): await guarded(messages=[{'role':'user','content':'test'}])
        with pytest.raises(Rejected,match='model_call_budget_exhausted'):
            await guarded(messages=[])
    asyncio.run(run())
    assert len(calls)==10 and all(c['timeout']<=20 and c['max_tokens']==1800 for c in calls)


def test_tool_deadline_and_allowlist_prevent_unsearched_read():
    tools=ResearchTools(None,{'mode':'keyword'},deadline=time.monotonic()-1)
    with pytest.raises(Rejected,match='research_timeout'): tools.search_articles('x')
    with pytest.raises(Rejected,match='article_not_in_search_results'): tools.read_article('../../secret')


def test_title_only_cannot_be_a_successful_extractive_report(tmp_path):
    snapshot=tmp_path/'snapshot.json'
    write_snapshot(snapshot,[article('a',None,title='Orion claimed result',content_status='title_only')])
    store=TaskStore(tmp_path/'state')
    task=store.create({'question':'Orion','mode':'keyword','execution':'evidence_extract'})
    result=run_task(store,task['id'],snapshot)
    assert result['state']=='failed' and result['failure_reason']=='no_usable_evidence' and result['report'] is None


def authority_fixture(tmp_path):
    db_path=tmp_path/'content.sqlite3'
    row=article('a','Original Orion evidence')
    with sqlite3.connect(db_path) as db:
        db.execute('CREATE TABLE content_articles(id TEXT PRIMARY KEY,canonical_url TEXT,title TEXT,content_status TEXT,content_text TEXT,published_at TEXT)')
        db.execute('INSERT INTO content_articles VALUES(?,?,?,?,?,?)',tuple(row[k] for k in ('id','canonical_url','title','content_status','content_text','published_at')))
    sources=tmp_path/'sources.json'
    sources.write_text(json.dumps({'sources':[{'id':'official','enabled':True}]}))
    snapshot=tmp_path/'snapshot.json'
    snapshot.write_text(json.dumps({'schema_version':1,'articles':[row],'events':[],'authority':{'db_path':str(db_path),'sources_path':str(sources)}}))
    return db_path,sources,snapshot


def test_live_sqlite_and_source_config_revoke_snapshot_without_new_export(tmp_path):
    db,sources,snapshot=authority_fixture(tmp_path)
    index=ResearchIndex(tmp_path/'index',snapshot)
    index.build()
    assert index.search_articles('Orion',mode='keyword')
    sources.write_text(json.dumps({'sources':[{'id':'official','enabled':False}]}))
    assert index.search_articles('Orion',mode='keyword')==[]
    sources.write_text(json.dumps({'sources':[{'id':'official','enabled':True}]}))
    with sqlite3.connect(db) as conn:conn.execute("UPDATE content_articles SET content_text='Revised source body'")
    assert index.search_articles('Orion',mode='keyword')==[]
    with pytest.raises(KeyError):index.read_article('a')


def test_authority_changes_during_embedding_do_not_activate_old_generation(tmp_path):
    db,sources,snapshot=authority_fixture(tmp_path)
    class UpdatingEmbedding(HashDemoEmbedding):
        def embed(self,texts):
            result=super().embed(texts)
            with sqlite3.connect(db) as conn:conn.execute("UPDATE content_articles SET content_text='Concurrent replacement'")
            return result
    index=ResearchIndex(tmp_path/'index',snapshot,UpdatingEmbedding())
    with pytest.raises(StaleSnapshotError):index.build()
    assert not (tmp_path/'index'/'CURRENT').exists()


def test_actual_dead_process_lease_is_queryable_and_retryable(tmp_path):
    store=TaskStore(tmp_path/'state')
    task=store.create({'question':'Orion','mode':'keyword'})
    code="from research.tasks import TaskStore;from pathlib import Path;import sys,os;s=TaskStore(Path(sys.argv[1]));s.claim(sys.argv[2],lease_seconds=0);os._exit(23)"
    p=subprocess.run([sys.executable,'-c',code,str(store.root),task['id']],cwd=Path(__file__).parents[1],timeout=10)
    assert p.returncode==23
    assert TaskStore(store.root).get(task['id'])['state']=='interrupted'
    assert store.retry(task['id'])['state']=='queued'


def test_expired_worker_cannot_revive_without_an_observer(tmp_path):
    from unittest.mock import patch
    from research.tasks import LeaseLost
    store=TaskStore(tmp_path/'state')
    task=store.create({'question':'Orion','mode':'keyword'})
    with patch('research.tasks.time.time',return_value=1000):token=store.claim(task['id'],lease_seconds=1)
    with patch('research.tasks.time.time',return_value=1002):
        for action in [lambda:store.heartbeat(task['id'],token),lambda:store.event(task['id'],token,'late'),lambda:store.checkpoint(task['id'],token,{}),lambda:store.finish(task['id'],token,'succeeded',report={})]:
            with pytest.raises(LeaseLost):action()
    assert store.get(task['id'])['state']=='interrupted'


def test_utf16_quote_bound_matches_node_and_preserves_emoji():
    from research.agent import clip_quote,utf16_length,validate_report
    body='x'*249+'😀'
    assert utf16_length(body)==251
    clipped=clip_quote(body)
    assert clipped=='x'*249 and utf16_length(clipped)<=250
    chunks={'c':{'chunk_id':'c','article_id':'a','text':body,'start':0}}
    with pytest.raises(Rejected,match='invalid_quote'):
        validate_report({'claims':[{'text':'x','verification':'source_report','citations':[{'chunk_id':'c','quote':body}]}]},chunks)


def test_long_article_does_not_hide_independent_vector_evidence(tmp_path):
    from research.providers import LexicalDemoReranker
    snapshot=tmp_path/'snapshot.json'
    write_snapshot(snapshot,[article('long',('security '*80+'\n')*130),article('independent','Independent security analysis with distinct conclusions.')])
    index=ResearchIndex(tmp_path/'index',snapshot,HashDemoEmbedding(),LexicalDemoReranker())
    index.build()
    for mode in ['keyword','vector','hybrid','rerank']:
        assert {h['article_id'] for h in index.search_articles('security',mode=mode,limit=2)}=={'long','independent'}
