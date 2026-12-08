"""Real PraisonAI loop, mocked OpenAI wire responses. No model quality claim."""
import json
import os
import sys
import asyncio
from pathlib import Path
from unittest.mock import patch
import httpx
import pytest
from openai import OpenAI
from research.agent import run_task
from research.tasks import TaskStore
from research.test_retrieval import article, write_snapshot


@pytest.mark.parametrize("repeat_supplement,final_mode", [(False,"supported"),(True,"supported"),(False,"rejected"),(False,"malformed")])
@pytest.mark.parametrize("model_id", ["protocol-fixture", "local/fixture"])
def test_actual_praisonai_three_agent_supplement_loop(tmp_path, repeat_supplement, model_id, final_mode):
    from openai import AsyncOpenAI
    snapshot = tmp_path / 'snapshot.json'
    write_snapshot(snapshot, [article('a', 'Orion v2 supports two tools. This is a synthetic release.', title='Orion tool calling'), article('b', 'Patch CVE-2026-12345 applies to Agent tools.', title='Security patch')])
    state = {'calls': 0, 'seen': [], 'chunks': {}}
    def transport(request):
        payload=json.loads(request.content)
        assert payload['model']==model_id
        state['calls']+=1
        state['seen'].append(payload)
        step=state['calls']
        tools=[m for m in payload['messages'] if m['role']=='tool']
        def action(name, arguments, suffix):
            return {'id':f'{name}{suffix}', 'type':'function', 'function':{'name':name, 'arguments':json.dumps(arguments)}}
        if step in (1,5):
            query='Orion' if step==1 else 'CVE-2026-12345'
            if step==5:
                assert 'CVE-2026-12345' in payload['messages'][-1]['content'], 'Verifier supplement must enter retrieval input'
                assert state['chunks']['a']['chunk_id'] in payload['messages'][-1]['content'], 'New retrieval agent must actually receive previously accepted evidence'
            message={'role':'assistant','content':None,'tool_calls':[action('search_articles',{'query':query,'limit':2},step)]}
        elif step in (2,6):
            assert tools, 'Real executed tool results must enter the next model decision'
            chunks=json.loads(tools[-1]['content'])
            expected='a' if step==2 else 'b'
            assert chunks[0]['article_id']==expected
            state['chunks'][expected]=chunks[0]
            message={'role':'assistant','content':None,'tool_calls':[action('read_article',{'article_id':expected},step),action('get_event_history',{'article_id':expected},step)]}
        elif step in (3,7):
            assert tools and any('content_text' in m['content'] for m in tools)
            message={'role':'assistant','content':json.dumps({'evidence_chunk_ids':[state['chunks']['a' if step==3 else 'b']['chunk_id']], 'search_summary':'Read actual returned archive bodies', 'open_questions':[]})}
        elif step==4:
            assert 'Orion v2 supports two tools.' in payload['messages'][-1]['content']
            message={'role':'assistant','content':json.dumps({'decision':'request_more','accepted_chunk_ids':[state['chunks']['a']['chunk_id']], 'issues':[{'kind':'missing','chunk_ids':[],'reason':'Need the exact security patch evidence.'}], 'supplemental_queries':['CVE-2026-12345']})}
        elif step==8:
            assert 'Patch CVE-2026-12345' in payload['messages'][-1]['content']
            assert 'Orion v2 supports two tools.' in payload['messages'][-1]['content'], 'Verifier must receive old plus new evidence'
            message={'role':'assistant','content':json.dumps({'decision':'request_more' if repeat_supplement else 'ready','accepted_chunk_ids':[c['chunk_id'] for c in state['chunks'].values()],'issues':[],'supplemental_queries':['Need more evidence'] if repeat_supplement else []})}
        elif step==9:
            assert 'accepted_evidence' in payload['messages'][-1]['content']
            c=state['chunks']['b']
            message={'role':'assistant','content':json.dumps({'title':'Synthetic multi-agent result','claims':[{'text':c['text'],'verification':'source_report','citations':[{'chunk_id':c['chunk_id'],'quote':c['text']}]}], 'limitations':['Mock provider protocol; not a real model quality evaluation.']})}
        else:
            assert step==10
            material=json.loads(payload['messages'][-1]['content'])['data']
            assert 'draft_claims' in material and 'accepted_evidence' not in material
            assert set(material['claim_citation_evidence'])=={'claim-1'}
            assert [c['article_id'] for c in material['claim_citation_evidence']['claim-1']]==['b']
            assert 'Orion v2' not in json.dumps(material['claim_citation_evidence'])
            message={'role':'assistant','content':json.dumps({'checks':[{'claim_id':'claim-1','checked_chunk_ids':[state['chunks']['b']['chunk_id']],'supported':final_mode!='rejected','reason':'Exact synthetic source quote.'}]})}
        if step==10 and final_mode=='malformed': message['content']='not valid JSON'
        return httpx.Response(200,json={'id':f'mock-{step}','object':'chat.completion','created':0,'model':'protocol-fixture','choices':[{'index':0,'message':message,'finish_reason':'tool_calls' if step in (1,2,5,6) else 'stop'}], 'usage':{'prompt_tokens':11,'completion_tokens':7,'total_tokens':18}})
    clients=[]
    def factory():
        sync=OpenAI(api_key='test-placeholder',base_url='https://provider.invalid/v1',http_client=httpx.Client(transport=httpx.MockTransport(transport)))
        async_client=AsyncOpenAI(api_key='test-placeholder',base_url='https://provider.invalid/v1',http_client=httpx.AsyncClient(transport=httpx.MockTransport(transport)))
        clients.append((sync,async_client))
        return {'sync':sync,'async':async_client}
    with patch.dict(os.environ,{'RESEARCH_LIVE':'1','RESEARCH_MODEL':model_id,'OPENAI_API_KEY':'test-placeholder','OPENAI_BASE_URL':'https://provider.invalid/v1','PRAISONAI_TELEMETRY_DISABLED':'true','DO_NOT_TRACK':'1'}):
        store=TaskStore(tmp_path/'tasks')
        task=store.create({'question':'Orion tools security','mode':'keyword','execution':'praisonai'})
        result=run_task(store,task['id'],snapshot,provider_client_factory=factory)
    for sync,async_client in clients:
        sync.close()
        asyncio.run(async_client.close())
    if not repeat_supplement and final_mode!='supported':
        assert result['state']=='failed' and result['report'] is None
        assert result['failure_reason']==('invalid_model_json' if final_mode=='malformed' else 'consistency_check_rejected')
        assert len([e for e in result['events'] if e['type']=='model_usage'])==10
        return
    assert result['state']==('abstained' if repeat_supplement else 'succeeded'),(result['failure_reason'],state['calls'],state['seen'])
    if repeat_supplement:
        assert state['calls']==8
        assert result['report']['answer_status']=='abstained'
        assert result['report']['claims']==[]
        assert len([e for e in result['events'] if e['type']=='supplement_requested'])==1
        assert not any(e['type']=='agent_started' and e['data']['agent']=='writing' for e in result['events'])
        return
    assert state['calls']==10
    events=result['events']
    assert [e['data']['agent'] for e in events if e['type']=='agent_started']==['retrieval','verification','retrieval','verification','writing','verification']
    assert len([e for e in events if e['type']=='supplement_requested'])==1
    assert [e['tool'] for e in events if e['type']=='tool_result']==['search_articles','read_article','get_event_history']*2
    assert result['report']['provider_mode']=='mock_protocol'
    assert result['report']['model_verified'] is False
    assert result['report']['metrics']['actual_usage'][0]['total_tokens']==18
    record=Path(os.environ.get('RESEARCH_RECORD_PATH', str(tmp_path/'protocol-run.json')))
    record.write_text(json.dumps({'scope':'Actual PraisonAI 1.8.8 agents and tool executions; mocked OpenAI responses, no model quality claim', 'task':result},ensure_ascii=False,indent=2),encoding='utf-8',newline='\n')


def test_actual_mcp_success_search_read_history(tmp_path):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    snapshot = tmp_path/'snapshot.json'
    write_snapshot(snapshot,[article('a', 'Orion tool calling supports two local tools.',title='Orion')])
    async def scenario():
        params=StdioServerParameters(command=sys.executable,args=['-m','research.cli','mcp','--state',str(tmp_path/'state'),'--snapshot',str(snapshot)],cwd=str(Path(__file__).resolve().parents[1]))
        with open(os.devnull,'w') as sink:
            async with stdio_client(params,errlog=sink) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    search=await session.call_tool('search_articles',{'query':'Orion','mode':'keyword'})
                    assert not search.is_error, search
                    data=search.structured_content
                    assert data['ok'] and data['data']['chunks'][0]['article_id']=='a'
                    body=await session.call_tool('read_article',{'article_id':'a'})
                    assert not body.is_error and 'Orion tool' in body.structured_content['data']['content_text']
                    history=await session.call_tool('get_event_history',{'article_id':'a'})
                    assert not history.is_error and history.structured_content['data']['events'][0]['id']=='a'
                    missing=await session.call_tool('read_article',{'article_id':'missing'})
                    assert missing.is_error
    asyncio.run(scenario())


def test_actual_mcp_inferred_seven_day_window_excludes_old_news(tmp_path):
    from datetime import datetime, timedelta, timezone
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    now = datetime.now(timezone.utc)
    snapshot = tmp_path/'snapshot.json'
    write_snapshot(snapshot, [
        article('old', 'Orion previously supported tool calling.', title='Orion old release',
                published_at=(now-timedelta(days=30)).isoformat()),
        article('recent', 'Orion adds tool calling support.', title='Orion recent release',
                published_at=(now-timedelta(days=1)).isoformat()),
    ])
    async def scenario():
        params = StdioServerParameters(command=sys.executable,
            args=['-m','research.cli','mcp','--state',str(tmp_path/'state'),'--snapshot',str(snapshot)],
            cwd=str(Path(__file__).resolve().parents[1]))
        with open(os.devnull,'w') as sink:
            async with stdio_client(params,errlog=sink) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    unbounded = await session.call_tool('search_articles', {'query':'Orion','mode':'keyword'})
                    assert not unbounded.is_error, unbounded
                    assert {c['article_id'] for c in unbounded.structured_content['data']['chunks']} == {'old','recent'}
                    bounded = await session.call_tool('search_articles', {'query':'past seven days Orion','mode':'keyword'})
                    assert not bounded.is_error, bounded
                    assert {c['article_id'] for c in bounded.structured_content['data']['chunks']} == {'recent'}
    asyncio.run(scenario())
