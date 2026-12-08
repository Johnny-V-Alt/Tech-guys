"""Actual-archive evaluation runner. Missing real services produce NOT_RUN rows."""
import argparse
import contextlib
import json
import os
import time
from pathlib import Path
from .live import configuration, write_json
from .eval import load_dataset, evaluate, report_metrics
from .config import create_index, QueryIndex
from .tasks import TaskStore
from .agent import run_task

MODES=('keyword','vector','hybrid','rerank')


def usage_totals(records, attempted_calls=None):
    if not records or (attempted_calls is not None and attempted_calls != len(records)) or any(r.get('provider_usage') is None for r in records):
        return {'input_tokens':None,'output_tokens':None,'generation_cost_estimate':None,'currency':None}
    usages=[r['provider_usage'] for r in records]
    inputs=[u.get('prompt_tokens',u.get('input_tokens')) for u in usages]
    outputs=[u.get('completion_tokens',u.get('output_tokens')) for u in usages]
    if any(type(v) is not int for v in inputs+outputs):
        return {'input_tokens':None,'output_tokens':None,'generation_cost_estimate':None,'currency':None}
    cost=None
    rates=[os.environ.get('RESEARCH_PRICE_'+k+'_PER_MILLION') for k in ('INPUT','OUTPUT')]
    if all(r is not None for r in rates):
        prices=[float(r) for r in rates]
        if not all(0<=v<=100000 for v in prices):raise ValueError('invalid_price')
        cost=(sum(inputs)*prices[0]+sum(outputs)*prices[1])/1000000
    return {'input_tokens':sum(inputs),'output_tokens':sum(outputs),'generation_cost_estimate':cost,
            'currency':'USD' if cost is not None else None,
            'cost_note':'Operator supplied per-million rates; excludes embedding/rerank, caching and provider-specific charges.'}


def compare(directory, root, output, *, split='all', k=8, run_models=False, sample_ids=None):
    manifest,snapshot,dataset=load_dataset(directory)
    if manifest.get('corpus_kind')!='actual_local_archive_not_independently_verified':
        raise ValueError('actual_archive_dataset_required')
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    config=configuration()
    semantic=config['live_opt_in'] and config['services']['embedding']['configured']
    rerank=semantic and config['services']['reranker']['configured']
    generation=config['live_opt_in'] and config['services']['generation']['configured']
    selected=[q for q in dataset['items'] if split=='all' or q['split']==split]
    defaults=['archive-01','archive-20','archive-28']
    selected_ids={q['id'] for q in selected}
    samples=sample_ids or [i for i in defaults if i in selected_ids] or [selected[0]['id']]
    if not 1<=len(samples)<=6 or len(set(samples))!=len(samples):raise ValueError('sample_count_limit')
    by_id={q['id']:q for q in selected}
    if any(i not in by_id for i in samples):raise ValueError('sample_not_in_partition')
    report={'status':'PARTIAL','dataset_id':manifest['dataset_id'],'corpus_sha256':manifest['sha256'],
            'scope':'Actual archived text; assistant-draft relevance labels, not human-reviewed accuracy.',
            'human_review_status':manifest['human_review_status'],'independently_human_checked_questions':0,
            'split':split,'k':k,'configuration':config,'retrieval':{},'agent_comparison':[],
            'limitations':manifest.get('limitations',[])}
    for mode in MODES:
        ready=mode=='keyword' or (rerank if mode=='rerank' else semantic)
        if not ready:
            result={'status':'NOT_RUN','reason':'real_embedding_or_reranker_not_configured',
                    'rows':[{'question_id':q['id'],'status':'NOT_RUN','recall_at_k':None,
                             'mrr_at_k':None,'ndcg_at_k':None,'citation_validity':None,
                             'unsupported_claim_rate':None,'refusal_correctness':None} for q in selected]}
        else:
            try:
                index=create_index(Path(root)/'retrieval',directory/'snapshot.json',mode)
                started=time.perf_counter(); build=index.build()
                measured=QueryIndex(Path(root)/'retrieval',directory/'snapshot.json')
                result=evaluate(measured,directory=directory,modes=(mode,),split=split,k=k)
                result.update(status='RAN',build=build,build_and_evaluation_ms=(time.perf_counter()-started)*1000,
                              provider_usage=measured.calls,configured_embedding_model=os.environ.get('RESEARCH_EMBEDDING_MODEL'),
                              configured_embedding_revision=os.environ.get('RESEARCH_EMBEDDING_REVISION'),
                              configured_reranker_model=os.environ.get('RESEARCH_RERANK_MODEL'))
            except Exception as error:
                result={'status':'FAILED','reason':type(error).__name__,'rows':[]}
        report['retrieval'][mode]=result
        write_json(output/f'retrieval-{mode}.json',result)
    articles={a['id']:a for a in snapshot['articles']}
    for question_id in samples:
        q=by_id[question_id]
        for pipeline in ('single_agent','three_agent'):
            row={'question_id':question_id,'pipeline':pipeline,'mode':'rerank','status':'NOT_RUN',
                 'reason':'pass_run_models_and_configure_all_real_services','quality':None,
                 'input_tokens':None,'output_tokens':None,'latency_ms':None,'generation_cost_estimate':None}
            if run_models and generation and semantic and rerank:
                # One state/index per pair arm avoids cross-arm task memory/cache.
                state=Path(root)/'agents'/question_id/pipeline
                store=TaskStore(state)
                task=store.create({'question':q['question'],'mode':'rerank','execution':'praisonai',**q.get('filters',{})})
                started=time.perf_counter()
                task=run_task(store,task['id'],directory/'snapshot.json',pipeline=pipeline)
                elapsed=(time.perf_counter()-started)*1000
                events=task['events']
                calls=[e['data'] for e in events if e['type']=='model_usage']
                attempted=sum(e['type']=='model_call' for e in events)
                result=task.get('report')
                hits=[hit for e in events if e['type']=='tool_result' and e.get('tool')=='search_articles' for hit in e['data'].get('output',[])]
                metrics=report_metrics(result,hits,q,articles)
                # Refusal is observed behavior, not a score derived from search emptiness.
                metrics['whole_claim_model_support'] = all(c.get('support_check',{}).get('supported') is True for c in result.get('claims',[])) if result and result.get('claims') and pipeline=='three_agent' else None
                metrics['refusal_correctness']=(task['state']=='abstained')==(not q['answerable']) if task['state'] in {'succeeded','abstained'} else None
                row.update(status='RAN' if task['state'] in {'succeeded','abstained'} else 'FAILED',
                    reason=task.get('failure_reason'),task_id=task['id'],task_state=task['state'],latency_ms=elapsed,
                    quality=metrics,tool_calls=sum(e['type']=='tool_call' for e in events),model_calls=attempted,
                    supplement_rounds=sum(e['type']=='supplement_requested' for e in events),
                    stages=[e['data']['agent'] for e in events if e['type']=='agent_started'],full_workflow_observed=(pipeline=='three_agent' and any(e['type']=='supplement_requested' for e in events) and
                        [e['data']['agent'] for e in events if e['type']=='agent_started']==['retrieval','verification','retrieval','verification','writing','verification'] and
                        {'search_articles','read_article','get_event_history'} <= {e.get('tool') for e in events if e['type']=='tool_result'}),
                    **usage_totals(calls, attempted))
                # Private trace holds actual tool inputs/outputs and the source excerpts.
                write_json(state/'run.json',task)
                row['trace_relative_to_state']=f'agents/{question_id}/{pipeline}/run.json'
            report['agent_comparison'].append(row)
            write_json(output/'agent-comparison.json',report['agent_comparison'])
    report['real_model_research_status']='RAN' if any(r['status']=='RAN' for r in report['agent_comparison']) else 'FAILED' if any(r['status']=='FAILED' for r in report['agent_comparison']) else 'NOT_RUN'
    report['status']='RAN' if all(r['status']=='RAN' for r in report['retrieval'].values()) and all(r['status']=='RAN' for r in report['agent_comparison']) else 'PARTIAL'
    write_json(output/'report.json',report)
    lines=['# 实际归档逐题运行记录','',report['scope'],'',
           '人工审核：pending（0题）。以下仅为运行观察；模型支持性与人工支持性分开。','',
           '| 题号 | 分区 | 类别 | '+ ' | '.join(MODES)+' |','|---|---|---|---|---|---|---|']
    for q in selected:
        cells=[]
        for mode in MODES:
            result=report['retrieval'][mode]
            row=next((r for r in result.get('rows',[]) if r['question_id']==q['id']),{})
            cells.append(result['status'] if result['status']!='RAN' else str(round(row['recall_at_k'],4)) if row.get('recall_at_k') is not None else '无答案检索诊断')
        lines.append('| '+' | '.join([q['id'],q['split'],','.join(q['categories']),*cells])+' |')
    lines += ['','数值为 Recall@K，相关标签未人工审核；MRR/nDCG/延迟及命中ID见各模式JSON。',
              'NOT_RUN 没有数值。无答案检索非空不代表生成系统拒答失败；拒答只在真实任务中计算。']
    (output/'per-question.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--split',choices=['all','dev','validation'],default='all')
    parser.add_argument('--k',type=int,default=8)
    parser.add_argument('--run-models',action='store_true')
    parser.add_argument('--sample-ids',nargs='+')
    args=parser.parse_args()
    with open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        result=compare(args.dataset,args.state,args.output,split=args.split,k=args.k,
                       run_models=args.run_models,sample_ids=args.sample_ids)
    print(json.dumps({'status':result['status'],'real_model_research_status':result['real_model_research_status']}))


if __name__=='__main__':main()
