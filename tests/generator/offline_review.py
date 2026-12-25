"""Local plans and real Gate on the provider-free example. Git transport is substituted."""
import json, os, sys, tempfile, subprocess as sp, shutil, yaml
from pathlib import Path as P
from unittest.mock import patch
root=P(__file__).resolve().parents[2]
gate=P(os.environ['GATE_FIXTURES']).resolve(strict=True)
src=(root/'examples/orchestration/v1/workflow').resolve()
sys.path.insert(0,str(src))
import runner
for tool in ('terraform','opentofu'):
    with tempfile.TemporaryDirectory() as f:
        d=P(f)
        sp.run(['iacstack','generate','workflow','--preset','policy-gate','--tool',tool,'--output',d/'bundle'],check=True)
        wf=yaml.safe_load((d/'bundle/workflow.yaml').read_bytes())
        env=wf['spec']['templates'][0]['container']['env']
        cfg=json.loads(next(e['value'] for e in env if e['name']=='RECIPE'))
        i=yaml.safe_load((d/'bundle/examples/stack.example.yaml').read_bytes())['spec']
        intent=dict(stack='example',namespace='local',uid='test',generation=1,operation='apply',revisionAnnotation='',deleting=False,inputs=i['inputs'],sourceRef=i['sourceRef'])
        h=runner.fingerprint(intent)
        req=dict(workflow='example-'+h[:16]+'-1',intentHash=h,intent=intent)
        paths=dict(INTENT=json.dumps(req),WORKFLOW=req['workflow'],IACSTACK_WORKFLOW_UID='run-1',HOME=f,PATH=os.environ['PATH'])
        out=d/'outputs'
        for p in (out,d/'work',d/'state'):p.mkdir()
        def checkout(ref,role):
            if role=='module':
                dst=d/'module'
                shutil.copytree(src/'module',dst/i['sourceRef']['path'])
                return dst
            assert role=='policy' and ref==cfg['policy']
            return gate
        def cli(*args):
            assert args[:2]!=('authorization','claim')
            return runner.call('iacstack','--output-dir',out,*args)[0]
        def run(phase):runner.run(cfg,phase,checkout,d/'work',d/'state',out)
        with patch.dict(os.environ,paths,clear=True),patch.object(runner,'cli',cli):
            run('plan')
            assert (out/'route').read_text()=='RequireApproval'
            os.environ['PLAN_ID']=(out/'plan-id').read_text()
            original=P
            with patch.object(runner,'Path',lambda path:out/original(path).relative_to('/tmp')):
                def adjust(*args):return cli(*(str(out/'review.txt') if arg=='/tmp/review.txt' else arg for arg in args))
                with patch.object(runner,'cli',adjust):run('review')
            envelope=json.loads((out/'iacstack-approval-request').read_bytes())
            assert envelope['planID']==os.environ['PLAN_ID']
            assert envelope['preview']['sha256']==runner.sha256((out/'review.txt').read_bytes()).hexdigest()
            assert not (out/'authorization-request').exists()
            assert not (out/'execution-result').exists()
            print(tool,'offline plan + gate + review PASS, no claim')
