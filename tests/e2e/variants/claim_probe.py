"""Add observation points to a disposable source tree, never to shipped binaries."""
import os
from pathlib import Path
import shutil

if Path.cwd() != Path(os.environ["D"]) / "tree" or os.environ["GROUP"] != "handover":
    raise RuntimeError("Expected the isolated handover fixture")


def instrument(name, edits):
    path = Path(name)
    code = path.read_text()
    for before, after in [('import (', 'import (\n clockprobe "github.com/iacstack/iac-stack-controller/internal/claimclock"')] + edits:
        if code.count(before) != 1:
            raise RuntimeError(f"Source marker missing or ambiguous in {name}")
        code = code.replace(before, after)
    path.write_text(code)


probe = Path("internal/claimclock")
probe.mkdir()
shutil.copyfile(Path(__file__).with_name("claimclock.go.in"), probe / "clock.go")
instrument("cmd/main.go", [
    ('parent := tekton.Native("PipelineRun")', 'start:=time.Now(); defer clockprobe.Cost("map",start); parent := tekton.Native("PipelineRun")'),
    ('if !scope(ns) || name == "" {', 'clockprobe.Mark("engine-map",name,nil,0); if !scope(ns) || name == "" {'),
    ('e = manager.Start(ctrl.SetupSignalHandler())', '''
        go func() {
            <-manager.Elected()
            clockprobe.Mark("elected","manager",nil,0)
        }()
        e = manager.Start(ctrl.SetupSignalHandler())''')])
instrument("internal/controller/watch.go", [
    ('changed := predicate.Funcs{UpdateFunc:', '''changed := predicate.Funcs{
        CreateFunc: func(e event.CreateEvent) bool {
            if o,ok:=e.Object.(*unstructured.Unstructured); ok {
                clockprobe.Mark("initial-or-add",o.GetName(),o,0)
            }
            return true
        },
        UpdateFunc:'''),
    ('return e.ObjectOld.GetResourceVersion() != e.ObjectNew.GetResourceVersion()', '''
        if o,ok:=e.ObjectNew.(*unstructured.Unstructured); ok {
            clockprobe.Mark("watch-update",o.GetName(),o,0)
        }
        return e.ObjectOld.GetResourceVersion() != e.ObjectNew.GetResourceVersion()'''),
    ('name := str(obj(obj(raw.Object["spec"])["stackRef"])["name"])', '''
        name := str(obj(obj(raw.Object["spec"])["stackRef"])["name"])
        if raw.GetKind()=="IaCStackClaim" { clockprobe.Receipt("watch-claim",name,raw) }''')])
instrument("internal/controller/reconciler.go", [
    ('effectiveIntent := d', 'effectiveIntent := d; depStart:=time.Now(); clockprobe.Mark("deps-begin",o.GetName(),o,0)'),
    ('eligible := dependency == ""', 'clockprobe.Mark("deps-end",o.GetName(),o,time.Since(depStart).Microseconds()); eligible := dependency == ""'),
    ('err := r.Reader.List(ctx, list, opts...)', 'err := r.Reader.List(ctx, list, opts...); if operation=="reconcile_dependencies"{ clockprobe.Cost("dependency-list",start) } else {clockprobe.Cost("other-list",start)}'),
    ('if e := r.Reader.Get(ctx, req.NamespacedName, o);', '''
        clockprobe.Mark("dequeue",req.Name,nil,0)
        defer clockprobe.Mark("worker-end",req.Name,nil,0)
        if e := r.Reader.Get(ctx, req.NamespacedName, o);'''),
    ('logger := log.FromContext(ctx).WithValues("stack",', '''
        clockprobe.Mark("worker-get",req.Name,o,0)
        logger := log.FromContext(ctx).WithValues("stack",'''),
    ('e := r.writeStatus(ctx, o, reserve, old)', '''
        clockprobe.Mark("cas-request",o.GetName(),o,0)
        e := r.writeStatus(ctx, o, reserve, old)
        if e==nil { clockprobe.Mark("cas-ok",o.GetName(),o,0) } else {
            clockprobe.Mark("cas-error",o.GetName(),o,0)
        }''')])
instrument("internal/controller/grant.go", [
    ('end := now.Add(time.Minute)', '''
        clockprobe.Mark("authorize",o.GetName(),o,now.UnixMilli())
        end := now.Add(time.Minute)'''),
    ('expiry := end.Format(time.RFC3339Nano)', '''
        clockprobe.Mark("grant",o.GetName(),o,end.UnixMilli())
        expiry := end.Format(time.RFC3339Nano)'''),
    ('values["claim"] = M{', '''
        clockprobe.Receipt("accept-proposed",o.GetName(),claim)
        values["claim"] = M{''')])
instrument("internal/cli/claim.go", [
    ('intent, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)', '''
        deadline,_:=ctx.Deadline()
        clockprobe.Mark("runner-start",req.Intent.Stack,nil,deadline.UnixMilli())
        defer clockprobe.Mark("runner-end",req.Intent.Stack,nil,0)
        var probeRV string
        var count int64
        intent, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)'''),
    ('stack, err := client.Get(ctx, req.Intent.Stack)', '''
        stack, err := client.Get(ctx, req.Intent.Stack)
        count++
        clockprobe.Poll("get-grant",stack,&probeRV,count)'''),
    ('if err := s.client.Post()', '''
        clockprobe.Mark("create-attempt",req.Intent.Stack,stack,0)
        if err := s.client.Post()'''),
    ('fresh, err := s.Get(ctx, req.Intent.Stack)', '''
        fresh, err := s.Get(ctx, req.Intent.Stack)
        count++
        clockprobe.Poll("get-accept",fresh,&probeRV,count)'''),
    ('!reflect.DeepEqual(created.Object["spec"], spec) {\n\t\treturn errClaimUnknown\n\t}', '''!reflect.DeepEqual(created.Object["spec"], spec) {
            clockprobe.Mark("create-unknown",req.Intent.Stack,stack,0)
            return errClaimUnknown
        }
        clockprobe.Receipt("created",req.Intent.Stack,&created)
        var probeRV string
        var count int64'''),
    ('return nil\n\t\t}\n\t\tselect {', '''
            clockprobe.Mark("receipt-verified",req.Intent.Stack,fresh,count)
            return nil
        }
        select {''')])
