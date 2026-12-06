"""Black-box acceptance against an explicitly isolated research-qa instance.

Never run against the user's normal content database. No model/API key needed.
"""
import argparse
import copy
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--url', default='http://127.0.0.1:4322')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    url = urlparse(args.url)
    if 'research-qa' not in root.name or url.hostname not in {'127.0.0.1', 'localhost'} or url.scheme != 'http':
        parser.error('Use a named research-qa directory and a loopback HTTP URL')
    config = json.loads((root/'config'/'sources.json').read_text(encoding='utf-8-sig'))
    if {s['id'] for s in config['sources']} != {'demo-official', 'demo-media'}:
        parser.error('This command only accepts the synthetic fixture source IDs')
    key = (root/'data'/'operations'/'admin-key.txt').read_text(encoding='utf-8-sig').strip()
    headers = {'Origin': args.url, 'x-tech-action': '1'}
    result = {'scope': 'Isolated synthetic HTTP acceptance; no real model',
              'generated_at': datetime.now(timezone.utc).isoformat()}
    with httpx.Client(base_url=args.url, timeout=30, trust_env=False) as client:
        def status(name, response, expected):
            result[name] = response.status_code
            assert response.status_code == expected, name
            return response

        status('unauthenticated_get', client.get('/api/admin/research'), 401)
        status('login', client.post('/api/admin/session', json={'key': key}, headers=headers), 200)
        status('cross_origin_write', client.post('/api/admin/research', json={}, headers={**headers, 'Origin': 'http://other.invalid'}), 403)
        status('missing_action_header', client.post('/api/admin/research', json={}, headers={'Origin': args.url}), 403)
        request = {'question': 'Orion 工具调用', 'start': '2026-12-01T00:00:00Z',
                   'end': '2026-12-05T00:00:00Z', 'mode': 'keyword'}
        status('invalid_request', client.post('/api/admin/research', headers=headers, json={'action':'create', 'request':{**request, 'mode':'unknown'}}), 400)
        result['tasks'] = []
        for execution, expected in [('praisonai', 'needs_configuration'), ('evidence_extract', 'succeeded')]:
            created = client.post('/api/admin/research', headers=headers, json={'action':'create','request':{**request,'execution':execution}})
            created.raise_for_status()
            task_id = created.json()['id']
            deadline = time.monotonic()+45
            while True:
                task = client.get('/api/admin/research', params={'id':task_id}).json()
                if task['state'] not in {'queued','running'}:
                    break
                assert time.monotonic()<deadline, 'task_timeout'
                time.sleep(.3)
            assert task['state']==expected, task.get('failure_reason')
            report = task.get('report') or {}
            result['tasks'].append({'id':task_id,'state':task['state'],
                'claims':len(report.get('claims',[])), 'evidence_current':task.get('evidence_current'),
                'tools':[e['tool'] for e in task['events'] if e['type']=='tool_result'],
                'metrics':report.get('metrics')})
            if expected=='succeeded':
                assert task['evidence_current'] is True and len(report['claims'])==2
                assert all('2025-' not in c['published_at'] for x in report['claims'] for c in x['citations'])
                result['old_news_excluded'] = True
                result['persisted_refresh'] = client.get('/api/admin/research',params={'id':task_id}).json()['report']==report
                disabled = copy.deepcopy(config)
                for source in disabled['sources']: source['enabled'] = False
                try:
                    response = client.post('/api/admin/action',headers=headers,json={'action':'sources','value':disabled})
                    response.raise_for_status()
                    result['disabled_source_revokes_report'] = client.get('/api/admin/research',params={'id':task_id}).json()['evidence_current'] is False
                    assert result['disabled_source_revokes_report']
                finally:
                    client.post('/api/admin/action',headers=headers,json={'action':'sources','value':config}).raise_for_status()
                assert client.get('/api/admin/research',params={'id':task_id}).json()['evidence_current'] is True
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'output':str(args.output),'tasks':[t['state'] for t in result['tasks']]}))


if __name__=='__main__':
    main()
