#!/usr/bin/env python3
"""Exercise actual table-expression variable variants with promtool fixtures."""
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import argparse,json
p=argparse.ArgumentParser();p.add_argument('--query-rules',required=True,type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2]
d=json.loads((root/'examples/observability/grafana-dashboard.json').read_text())
table=next(x for x in d['panels'] if x['id']==27)
assert [x['id'] for x in table['transformations']]==['labelsToFields','merge','organize']
q=table['targets'][0]['expr']
for name in ['cluster','job','namespace','stack']:q=q.replace('$'+name,'.*')
views=['all','ready','running','approval','drifted','blocked','failed','suspended','idle','unknown','stale']
rules=[{'record':'dashboard_view_'+view,'expr':q.replace('$view',view)} for view in views]
for id in [4,5,6,7,8,9,10,11,12,13,14]:
    links=next(x for x in d['panels'] if x['id']==id)['fieldConfig']['defaults']['links']
    assert len(links)==1 and links[0]['url'].startswith('d/iacstack-fleet?')
    assert 'viewPanel=27&var-view=' in links[0]['url'] and 'namespace:queryparam' in links[0]['url'] and 'stack:queryparam' in links[0]['url']
a.query_rules.write_text(json.dumps({'groups':[{'name':'actual-table-view-variants','rules':rules}]},indent=2)+'\n')
print('PASS: 11 table views and native read-only scoped card links')
