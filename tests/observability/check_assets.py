#!/usr/bin/env python3
"""Check the actual downloadable dashboard and emit every query for promtool."""
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import argparse
import json
import re

root = Path(__file__).resolve().parents[2]
examples = root / 'examples/observability'
parser = argparse.ArgumentParser()
parser.add_argument('--query-rules', required=True, type=Path)
args = parser.parse_args()
dashboard = json.loads((examples/'grafana-dashboard.json').read_text())
assert dashboard['id'] is None and dashboard['uid'] == 'iacstack-fleet'
assert not dashboard.get('__inputs'), 'Datasource selection must be a native variable'
variables = {v['name']:v for v in dashboard['templating']['list']}
assert variables['datasource']['type'] == 'datasource' and variables['datasource']['query'] == 'prometheus'
assert set(variables) == {'datasource','cluster','job','namespace','stack','view'}
assert variables['cluster']['allValue'] == '.*', 'Optional missing cluster labels must match All'
assert variables['view']['type'] == 'custom' and not variables['view']['multi']
assert variables['view']['current']['value'] == 'all'
ids = set()
queries = []
for panel in dashboard['panels']:
    assert panel['id'] not in ids
    ids.add(panel['id'])
    assert panel['type'] in {'row','stat','timeseries','table','text'}, 'External plugin dependency'
    assert not any(k in panel for k in ['scopedVars','alert']), 'No embedded environment or alert destination'
    assert '<script' not in panel.get('options',{}).get('content','').lower(), 'Executable text'
    refs = set()
    for target in panel.get('targets',[]):
        assert target['refId'] not in refs
        refs.add(target['refId'])
        query = target['expr'].replace('$__rate_interval','5m')
        for name in ['cluster','job','namespace','stack']:
            query = query.replace('$'+name,'.*')
        query = query.replace('$view','all')
        assert not re.search(r'\$(?!1\b)', query)
        assert not re.search(r'(?i)(workflowUID|intentHash|requestUID|planID|runtimeOverrides)',query), 'Identity/payload labels'
        assert 'on(job,instance)' not in query and 'on (job,instance)' not in query, 'Cross-cluster cache join'
        queries.append({'record':f'dashboard_check_{panel["id"]}_{target["refId"]}','expr':query})
standalone = (examples/'prometheus-rules.yaml').read_text().splitlines()[1:]
wrapped = (examples/'prometheus-rule.yaml').read_text().split('spec:\n',1)[1]
assert wrapped == ''.join('  '+line+'\n' for line in standalone), 'Operator/standalone rule drift'
service = (examples/'service-monitor.yaml').read_text()
assert 'honorLabels: true' in service, 'Stack namespace must survive scrape relabeling'
routing = (examples/'alertmanager-routing.example.yaml').read_text()
assert not re.search(r'(?m)^\s*(url|to|api_url|api_key|webhook_url|email_configs|slack_configs|webhook_configs):',routing), 'Reference must not send alerts'
args.query_rules.parent.mkdir(parents=True, exist_ok=True)
args.query_rules.write_text(json.dumps({'groups':[{'name':'dashboard-parsing','rules':queries}]},indent=2)+'\n')
print(f'PASS: {len(ids)} native panels, {len(queries)} actual queries, matching opt-in rules and destination-free routing')
