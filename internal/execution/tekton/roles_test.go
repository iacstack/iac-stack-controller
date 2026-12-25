package tekton

import (
	"context"
	"strings"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/types"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func roleFixture() M {
	makeTask := func(name, role string) M {
		args := []any{M{"name": roleParam, "value": "v1." + role}, M{"name": "uid", "value": "$(context.pipelineRun.uid)"}, M{"name": "intent", "value": "$(params.intent)"}}
		outputs := []any{M{"name": "signal"}, M{"name": "plan-id"}, M{"name": "decision"}}
		if role == "apply" {
			outputs = []any{M{"name": "result"}}
			args = append(args, M{"name": "plan-id", "value": "$(tasks.publish.results.plan-id)"})
		}
		var params []any
		for _, p := range args {
			params = append(params, M{"name": obj(p)["name"], "type": "string"})
		}
		return M{"name": name, "params": args, "taskSpec": M{"params": params, "results": outputs, "steps": []any{M{"name": "first"}, M{"name": "second"}}}}
	}
	return M{"params": []any{M{"name": "intent"}}, "tasks": []any{
		makeTask("publish", "plan"), makeTask("write", "apply"),
		M{"name": "plan", "retries": int64(1), "matrix": M{}, "taskRef": M{"name": "external-scan"}},
		M{"name": "review", "taskRef": M{"apiVersion": gateVersion, "kind": gateKind}, "params": []any{M{"name": roleParam, "value": "v1.approval"}, M{"name": "plan-id", "value": "$(tasks.publish.results.plan-id)"}}},
	}, "finally": []any{M{"name": "notify", "taskSpec": M{}}}}
}

func TestExplicitRoles(t *testing.T) {
	s := roleFixture()
	r, valid := resolveRoles(s)
	if !valid || r.byName["plan"] != "" || r.byRole["plan"] != "publish" || r.byRole["approval"] != "review" || r.byRole["apply"] != "write" {
		t.Fatal(r)
	}
	tasks := arr(s["tasks"])
	s["tasks"] = tasks[:1]
	if !safePipeline(s) {
		t.Fatal("plan-only profile")
	}
	for _, tc := range []string{"duplicate", "reserved-param", "unknown", "dynamic", "collision", "missing", "producer-matrix", "task-retry", "step-retry", "external", "ignored", "gate-timeout", "extra-gate", "finally", "missing-uid", "wrong-result", "duplicate-result", "duplicate-param", "intent-source", "role-type"} {
		t.Run(tc, func(t *testing.T) {
			s := roleFixture()
			tasks := arr(s["tasks"])
			p, g := obj(tasks[0]), obj(tasks[3])
			args := arr(p["params"])
			spec := obj(p["taskSpec"])
			marker := obj(args[0])
			step := obj(arr(spec["steps"])[1])
			switch tc {
			case "duplicate":
				obj(tasks[1])["name"] = "other"
				dup := obj(arr(roleFixture()["tasks"])[0])
				dup["name"] = "another"
				s["tasks"] = append(tasks, dup)
			case "reserved-param":
				s["params"] = append(arr(s["params"]), M{"name": roleParam})
			case "unknown":
				marker["value"] = "v2.plan"
			case "dynamic":
				marker["value"] = "$(params.role)"
			case "collision":
				obj(arr(s["finally"])[0])["name"] = "publish"
			case "missing":
				s["tasks"] = tasks[1:]
			case "producer-matrix":
				p["matrix"] = M{}
			case "task-retry":
				g["retries"] = int64(1)
			case "step-retry":
				step["retries"] = int64(1)
			case "external":
				p["taskRef"] = M{"name": "different"}
			case "ignored":
				step["onError"] = "continue"
			case "gate-timeout":
				g["timeout"] = "0s"
			case "extra-gate":
				delete(g, "params")
			case "finally":
				s["tasks"] = tasks[:3]
				s["finally"] = []any{g}
			case "missing-uid":
				spec["params"] = arr(spec["params"])[2:]
			case "wrong-result":
				obj(arr(spec["results"])[0])["type"] = "object"
			case "duplicate-result":
				spec["results"] = append(arr(spec["results"]), M{"name": "decision"})
			case "duplicate-param":
				p["params"] = append(args, marker)
			case "intent-source":
				obj(args[2])["value"] = "other"
			case "role-type":
				obj(arr(spec["params"])[0])["type"] = "array"
			}
			if safePipeline(s) {
				t.Fatal("unsafe producer accepted")
			}
		})
	}
}

type roleObjects map[string]*Object

func (r roleObjects) List(context.Context, client.ObjectList, ...client.ListOption) error {
	panic("unexpected list")
}
func (r roleObjects) Get(_ context.Context, k client.ObjectKey, o client.Object, _ ...client.GetOption) error {
	child := r[k.Name]
	if child == nil {
		return apierrors.NewNotFound(Native("TaskRun").GroupVersionKind().GroupVersion().WithResource("taskruns").GroupResource(), k.Name)
	}
	*o.(*Object) = *child.DeepCopy()
	return nil
}

func TestRoleChildIdentity(t *testing.T) {
	for _, tc := range []string{"bound", "first-read", "missing", "replaced", "owner", "controller", "namespace", "kind", "foreign", "duplicate", "marker", "uid", "intent", "retries"} {
		t.Run(tc, func(t *testing.T) {
			pr := Native("PipelineRun")
			pr.SetUID("parent")
			pr.SetName("job")
			pr.SetNamespace("test")
			pr.Object["spec"] = M{"pipelineSpec": roleFixture(), "params": []any{M{"name": "intent", "value": "request"}}}
			ref := M{"pipelineTaskName": "publish", "kind": "TaskRun", "name": "real", "apiVersion": "tekton.dev/v1"}
			// Matrix shards (including an auxiliary named plan) never require GET.
			refs := []any{M{"name": "a", "pipelineTaskName": "plan"}, M{"name": "b", "pipelineTaskName": "plan"}, ref}
			pr.Object["status"] = M{"childReferences": refs, "conditions": []any{M{"type": "Succeeded", "status": "Unknown"}}}
			child := Native("TaskRun")
			child.SetName("real")
			child.SetUID("child")
			child.SetNamespace("test")
			owner := *metav1.NewControllerRef(pr, pr.GroupVersionKind())
			params := []any{M{"name": roleParam, "value": "v1.plan"}, M{"name": "uid", "value": "parent"}, M{"name": "intent", "value": "request"}}
			child.Object["spec"] = M{"params": params}
			reader := roleObjects{"real": child}
			known := M{"plan": "child"}
			switch tc {
			case "first-read":
				known = nil
				delete(reader, "real")
			case "missing":
				delete(reader, "real")
			case "replaced":
				child.SetUID("other")
			case "owner":
				owner.UID = "old"
			case "controller":
				owner.Controller = nil
			case "namespace":
				child.SetNamespace("elsewhere")
			case "kind":
				child.SetKind("CustomRun")
			case "foreign":
				obj(refs[0])["pipelineTaskName"] = "unmapped"
			case "duplicate":
				obj(refs[0])["name"] = "real"
			case "marker":
				obj(params[0])["value"] = "v1.apply"
			case "uid":
				obj(params[1])["value"] = "wrong"
			case "intent":
				obj(params[2])["value"] = "different"
			case "retries":
				obj(child.Object["spec"])["retries"] = int64(2)
			}
			child.SetOwnerReferences([]metav1.OwnerReference{owner})
			got, err := Children(context.Background(), reader, pr, known)
			if tc == "first-read" {
				if err == nil || got != nil {
					t.Fatal("must retry transient read")
				}
				return
			}
			if err != nil || (tc == "bound") != (len(got) == 1 && got["plan"] != nil) {
				t.Fatal(got, err)
			}
		})
	}
}

func TestExplicitGrantAndClosure(t *testing.T) {
	id := strings.Repeat("c", 64)
	req := ex.Request{Identity: ex.Identity{Workflow: "job", IntentHash: id}}
	a := Adapter{Config: Config{Account: "runner"}}
	native := func(kind, name, state string) *Object {
		o := Native(kind)
		o.SetUID(types.UID(name))
		o.Object["spec"] = M{"serviceAccountName": "runner"}
		o.Object["status"] = M{"conditions": []any{M{"type": "Succeeded", "status": state}}}
		return o
	}
	pr, p, w := native("PipelineRun", "job", "Unknown"), native("TaskRun", "publish", "True"), native("TaskRun", "write", "Unknown")
	start := time.Now().UTC().Truncate(time.Second)
	pr.SetCreationTimestamp(metav1.NewTime(start))
	pr.Object["spec"] = M{"pipelineSpec": roleFixture(), "timeouts": M{"pipeline": "20m", "tasks": "15m"}}
	g := native("CustomRun", "review", "Unknown")
	g.SetCreationTimestamp(metav1.NewTime(start))
	obj(g.Object["spec"])["timeout"] = "5m"
	if !deadline(pr, g, start.Add(time.Hour)).Equal(start.Add(5 * time.Minute)) {
		t.Fatal("gate timeout")
	}
	sig := signal{Identity: req.Identity, UID: "job", Resolution: ex.Resolution{Reference: "commit", Binding: "target"}, Decision: "Allow", PlanID: id, ReviewDigest: id, SecretUID: "review"}
	dec := M{"name": "decision", "value": "Allow"}
	data := M{"name": "signal", "value": wire(sig)}
	obj(p.Object["status"])["results"] = []any{data, dec, M{"name": "plan-id", "value": id}, M{"name": "metrics", "value": M{"n": "2"}}, M{"name": "notes", "value": ""}, M{"name": "links", "value": []any{}}}
	param := M{"name": "plan-id", "value": id}
	obj(w.Object["spec"])["params"] = []any{param}
	children := map[string]*Object{"plan": p}
	observe := func() *ex.Run { r, _ := a.observe(req, pr, children); return r }
	if r := observe(); r.ContractError || r.Authorization != "" {
		t.Fatal("premature authorization")
	}
	children["apply"] = w
	if r := observe(); r.ContractError || r.Phase != ex.AuthorizationRequested || r.Authorization != id || !r.GrantDeadline.Equal(start.Add(15*time.Minute)) {
		t.Fatal(r)
	}
	param["value"] = "other"
	if !observe().ContractError {
		t.Fatal("wrong apply plan")
	}
	param["value"] = id
	sig.Decision = "RequireApproval"
	sig.Approval = &ex.ApprovalRequest{Identity: req.Identity, PlanID: id, Artifact: "plan", ExpiresAt: start.Add(time.Hour)}
	dec["value"] = sig.Decision
	data["value"] = wire(sig)
	if !observe().ContractError {
		t.Fatal("skipped gate")
	}
	sig.Decision = "Allow"
	sig.Approval = nil
	dec["value"] = sig.Decision
	data["value"] = wire(sig)
	obj(arr(obj(w.Object["status"])["conditions"])[0])["status"] = "True"
	if r := observe(); r.Phase != ex.Running || r.Result != nil {
		t.Fatal("premature success")
	}
	obj(arr(obj(pr.Object["status"])["conditions"])[0])["status"] = "True"
	if !observe().ContractError {
		t.Fatal("missing verification")
	}
	obj(w.Object["status"])["results"] = []any{M{"name": "result", "value": wire(ex.Result{Identity: req.Identity, Outcome: ex.Verified})}}
	if r := observe(); r.ContractError || r.Phase != ex.Succeeded {
		t.Fatal(r)
	}
	obj(p.Object["status"])["results"] = append(arr(obj(p.Object["status"])["results"]), data)
	if !observe().ContractError {
		t.Fatal("duplicate signal")
	}
}
