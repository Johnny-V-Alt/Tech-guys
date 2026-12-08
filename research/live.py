"""Explicit, bounded provider acceptance. Never substitutes fake models."""
import argparse
import contextlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

GROUPS = {
    'generation': ('RESEARCH_MODEL', 'OPENAI_API_KEY'),
    'embedding': ('RESEARCH_EMBEDDING_URL', 'RESEARCH_EMBEDDING_MODEL', 'RESEARCH_EMBEDDING_KEY'),
    'reranker': ('RESEARCH_RERANK_URL', 'RESEARCH_RERANK_MODEL', 'RESEARCH_RERANK_KEY'),
}


def configuration():
    return {'live_opt_in': os.environ.get('RESEARCH_LIVE') == '1',
            'services': {name: {'configured': all(os.environ.get(k) for k in keys),
                                'missing': [k for k in keys if not os.environ.get(k)]}
                         for name, keys in GROUPS.items()}}


def probe():
    """One actual request per configured service, no SDK mocks or demo vectors."""
    config = configuration()
    result = {'generated_at': datetime.now(timezone.utc).isoformat(),
              'execution_mode': 'live_provider_acceptance', 'configuration': config,
              'services': {}, 'status': 'NOT_RUN'}
    for name, item in config['services'].items():
        row = {'status': 'NOT_RUN', 'reason': 'configuration_missing_or_live_not_enabled',
               'actual_usage': None, 'latency_ms': None}
        if config['live_opt_in'] and item['configured']:
            started = time.perf_counter()
            try:
                if name == 'generation':
                    from openai import OpenAI
                    from .providers import _endpoint
                    url = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')
                    _endpoint(url, os.environ.get('RESEARCH_ALLOW_LOCAL_HTTP') == '1')
                    with OpenAI(api_key=os.environ['OPENAI_API_KEY'], base_url=url, timeout=20, max_retries=0) as client:
                        response = client.chat.completions.create(model=os.environ['RESEARCH_MODEL'],
                            messages=[{'role':'user','content':'Return exactly {"status":"ok"}.'}], max_tokens=32)
                    row.update(model=response.model, actual_usage=response.usage.model_dump() if response.usage else None)
                    if json.loads(response.choices[0].message.content) != {'status':'ok'}:
                        raise ValueError('provider_format_rejected')
                else:
                    from .providers import OpenAIEmbeddingProvider, HTTPReranker
                    prefix='RESEARCH_RERANK_' if name=='reranker' else 'RESEARCH_EMBEDDING_'
                    args=[os.environ[prefix+k] for k in ('URL','MODEL','KEY')]
                    adapter=HTTPReranker if name=='reranker' else OpenAIEmbeddingProvider
                    provider=adapter(*args,timeout=20,allow_http=os.environ.get('RESEARCH_ALLOW_LOCAL_HTTP')=='1')
                    output = provider.rerank('Agent tool calling', ['Tool calling research', 'Weather forecast']) if name == 'reranker' else provider.embed(['Agent tool calling'])
                    row.update(model=os.environ['RESEARCH_RERANK_MODEL' if name == 'reranker' else 'RESEARCH_EMBEDDING_MODEL'],
                               actual_usage=provider.usage, output_dimensions=len(output[0]) if name == 'embedding' else None)
                row.update(status='PASSED', reason=None)
            except Exception as error:
                row.update(status='FAILED', reason=type(error).__name__)
            row['latency_ms'] = round((time.perf_counter()-started)*1000, 3)
        result['services'][name] = row
    statuses = [r['status'] for r in result['services'].values()]
    result['status'] = 'PASSED' if all(s == 'PASSED' for s in statuses) else 'FAILED' if 'FAILED' in statuses else 'NOT_RUN'
    return result


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with open(os.devnull, 'w') as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        result = probe()
    write_json(args.output, result)
    print(json.dumps({'status':result['status'], 'output':str(args.output)}))


if __name__ == '__main__':
    main()
