package cli

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"strings"
	"testing"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"k8s.io/apimachinery/pkg/runtime"
)

type hMap = map[string]any

type retainedFixture struct {
	decision                        string
	stack, run, child               hMap
	list                            []hMap
	native                          string
	deny, deleted, replaced, mutate bool
	reads                           int
}

func historyFixture(t *testing.T, engine string) *retainedFixture {
	t.Helper()
	i := execution.Intent{Stack: "stack", UID: "stack-uid", Namespace: "team", Generation: 4, Inputs: map[string]any{"key": "PRIVATE", "config": hMap{"n": int64(9007199254740991), "flags": []any{false, 1.25}}}, Operation: execution.Apply}
	i.WorkflowRef = &api.WorkflowRef{Name: "manual"}
	i.SourceRef.Repository, i.SourceRef.Path, i.SourceRef.Version = "repo", "path", "v1"
	d, e := runtime.DefaultUnstructuredConverter.ToUnstructured(&i)
	if e != nil {
		t.Fatal(e)
	}
	req := execution.Request{Identity: execution.AttemptIdentity(d, 2), Intent: i}
	wire, _ := json.Marshal(req)
	meta := hMap{"name": req.Workflow, "uid": "native-uid", "namespace": "workflows"}
	spec := hMap{"serviceAccountName": "runner", "workflowTemplateRef": hMap{"name": "manual"}, "arguments": hMap{"parameters": []any{hMap{"name": "intent", "value": string(wire)}}}}
	x := hMap{"namespace": "workflows", "templateRef": "manual", "serviceAccountName": "runner", "intent": "intent", "state": "state", "authorization": "authorization", "result": "result", "resolvedSource": "source"}
	stack := hMap{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack", "metadata": hMap{"name": "stack", "namespace": "team", "uid": "stack-uid"}, "status": hMap{"execution": hMap{"workflow": "current", "workflowUID": "current-uid", "sequence": 3, "integration": x}}}
	meta["labels"] = hMap{"iacstack.io/stack-name": "stack", "iacstack.io/stack-namespace": "team", "iacstack.io/stack-uid": "stack-uid", "iacstack.io/workflow": "iacstack"}
	step := hMap{"type": "Pod", "phase": "Failed", "name": req.Workflow + ".plan", "displayName": "plan", "id": "node", "outputs": hMap{"artifacts": []any{hMap{"name": "review"}}}}
	run := hMap{"apiVersion": "argoproj.io/v1alpha1", "kind": "Workflow", "metadata": meta, "spec": spec, "status": hMap{"phase": "Failed", "nodes": hMap{"node": step}}}
	f := &retainedFixture{stack: stack, run: run, list: []hMap{run}, native: req.Workflow}
	if engine == "tekton" {
		delete(meta, "labels")
		meta["annotations"] = hMap{"iacstack.io/stack": "stack", "iacstack.io/namespace": "team", "iacstack.io/uid": "stack-uid"}
		task := hMap{"steps": []any{hMap{"name": "main", "image": "demo"}}}
		pipeline := hMap{"tasks": []any{hMap{"name": "plan", "taskSpec": task}, hMap{"name": "apply", "taskSpec": task}}}
		x["engine"], x["apiVersion"], x["kind"], x["pipelineRef"], x["sha256"] = "tekton", "tekton.dev/v1", "PipelineRun", "manual", tekton.Digest(pipeline)
		run["kind"], run["apiVersion"] = "PipelineRun", "tekton.dev/v1"
		run["spec"] = hMap{"pipelineSpec": pipeline, "params": spec["arguments"].(hMap)["parameters"], "taskRunTemplate": hMap{"serviceAccountName": "runner"}}
		conditions := []any{hMap{"type": "Succeeded", "status": "False"}}
		run["status"] = hMap{"conditions": conditions, "childReferences": []any{hMap{"name": "plan-child", "kind": "TaskRun", "pipelineTaskName": "plan"}}}
		owner := hMap{"controller": true, "kind": "PipelineRun", "apiVersion": "tekton.dev/v1", "name": req.Workflow, "uid": "native-uid"}
		f.child = hMap{"apiVersion": "tekton.dev/v1", "kind": "TaskRun", "metadata": hMap{"uid": "task-uid", "namespace": "workflows", "name": "plan-child", "ownerReferences": []any{owner}}, "spec": hMap{"serviceAccountName": "runner"}, "status": hMap{"conditions": conditions, "podName": "plan-pod"}}
	}
	return f
}

func (f *retainedFixture) kube(_ context.Context, input io.Reader, out io.Writer, args ...string) error {
	call := strings.Join(args, " ")
	var reply any
	switch call {
	case "create -f -":
		data, err := io.ReadAll(input)
		f.decision = string(data)
		return err
	case "-n team get iacstacks.iacstack.io stack -o json":
		f.reads++
		if f.replaced && f.reads > 1 {
			f.stack["metadata"].(hMap)["uid"] = "new-stack"
		}
		reply = f.stack
	case "-n workflows get workflows.argoproj.io -l iacstack.io/stack-uid=stack-uid -o json", "-n workflows get pipelineruns.tekton.dev -o json":
		if f.deny {
			return errors.New("forbidden")
		}
		reply = hMap{"kind": "List", "items": f.list}
	case "-n workflows get workflows.argoproj.io " + f.native + " -o json", "-n workflows get pipelineruns.tekton.dev " + f.native + " -o json":
		if f.deleted {
			return errors.New("gone")
		}
		if f.mutate {
			f.run["metadata"].(hMap)["uid"] = "changed"
		}
		reply = f.run
	case "-n workflows get taskruns.tekton.dev plan-child -o json":
		reply = f.child
	case "-n workflows get pods -l workflows.argoproj.io/workflow=" + f.native + " -o json":
		reply = hMap{"items": []any{hMap{"metadata": hMap{"name": "plan-pod", "namespace": "workflows", "annotations": hMap{"workflows.argoproj.io/node-id": "node"}, "ownerReferences": []any{hMap{"controller": true, "name": f.native, "kind": "Workflow", "apiVersion": "argoproj.io/v1alpha1", "uid": "native-uid"}}}}}}
	case "-n workflows get pods plan-pod -o json":
		reply = hMap{"kind": "Pod", "apiVersion": "v1", "metadata": hMap{"name": "plan-pod", "namespace": "workflows", "uid": "pod-uid", "ownerReferences": []any{hMap{"controller": true, "name": "plan-child", "kind": "TaskRun", "apiVersion": "tekton.dev/v1", "uid": "task-uid"}}}}
	case "-n workflows logs pod/plan-pod -c main", "-n workflows logs pod/plan-pod -c step-main":
		_, err := io.WriteString(out, "\nrunner error\n\n")
		return err
	default:
		return fmt.Errorf("unexpected kubectl call %s", call)
	}
	return json.NewEncoder(out).Encode(reply)
}
func (f *retainedFixture) call(cmd string) (string, error) {
	opt, err := parseOperatorOptions(strings.Fields(cmd + " -n team"))
	if err != nil {
		return "", err
	}
	var out strings.Builder
	err = runOperator(context.Background(), opt, f.kube, nil, &out)
	return out.String(), err
}

func TestHistoryByNativeIdentity(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		t.Run(engine, func(t *testing.T) {
			f := historyFixture(t, engine)
			cases := map[string]string{
				"history stack -o json":                     `"sequence":2`,
				"status stack --sequence 2 -o json":         `"nativeState":"Failed"`,
				"steps stack --sequence 2":                  "plan\t",
				"steps stack --sequence 2 --verbose":        "NODE_ID",
				"logs stack --sequence 2 --step plan":       "runner error\n",
				"logs stack --sequence=2 --step plan --raw": "\nrunner error\n\n",
			}
			if engine == "argo" {
				cases["artifacts stack --sequence 2"] = "plan\tnode\treview"
			}
			for cmd, want := range cases {
				out, err := f.call(cmd)
				if err != nil || !strings.Contains(out, want) || strings.Contains(out, "PRIVATE") || strings.Contains(out, "current-uid") {
					t.Errorf("%s: %v %q", cmd, err, out)
				}
				if strings.HasPrefix(cmd, "logs") && out != want {
					t.Errorf("log format %q", out)
				}
			}
			if engine == "tekton" {
				f.child["metadata"].(hMap)["ownerReferences"].([]any)[0].(hMap)["uid"] = "different"
				if out, err := f.call("logs stack --sequence 2 --step plan"); err == nil || out != "" {
					t.Errorf("untrusted child: %v %s", err, out)
				}
			}
		})
	}
}

func TestHistoryFailClosed(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		for _, test := range []string{"mismatch", "collision", "rbac", "removed", "missing", "changed", "stack-recreated", "cross-namespace", "wrong-sequence", "forged-binding", "latest-uid"} {
			t.Run(engine+"/"+test, func(t *testing.T) {
				f := historyFixture(t, engine)
				m := f.run["metadata"].(hMap)
				switch test {
				case "mismatch":
					raw, _ := json.Marshal(f.run)
					if err := json.Unmarshal([]byte(strings.ReplaceAll(string(raw), "PRIVATE", "changed")), &f.run); err != nil {
						t.Fatal(err)
					}
				case "collision":
					f.list = append(f.list, f.run)
				case "rbac":
					f.deny = true
				case "removed":
					f.deleted = true
				case "missing":
					f.list = []hMap{}
				case "changed":
					f.mutate = true
				case "stack-recreated":
					f.replaced = true
				case "cross-namespace":
					m["namespace"] = "other"
				case "wrong-sequence":
					m["name"] = f.native + "0"
				case "forged-binding":
					if m["annotations"] == nil {
						m["annotations"] = hMap{}
					}
					m["annotations"].(hMap)["iacstack.io/native-binding"] = `{"namespace":"other"}`
				case "latest-uid":
					f.stack["status"].(hMap)["execution"].(hMap)["sequence"] = 2
				}
				out, err := f.call("steps stack --sequence 2")
				if err == nil || out != "" || strings.Contains(err.Error(), "PRIVATE") {
					t.Fatalf("unexpected %q %v", out, err)
				}
			})
		}
	}
}

func TestHistoryOptionsReadOnly(t *testing.T) {
	for _, cmd := range []string{"retry stack --sequence 1", "approve stack --plan-id id --sequence 1", "plan stack --sequence 1", "reject stack --plan-id id --sequence 1", "status stack --sequence -1", "history stack --sequence 3", "steps stack --sequence 0", "steps stack --sequence 02", "steps stack --sequence 1 --sequence 2", "logs stack --step plan --verbose", "steps stack --raw", "history stack --raw", "steps stack --verbose=false"} {
		if _, err := parseOperatorOptions(strings.Fields(cmd)); err == nil {
			t.Errorf("accepted %s", cmd)
		}
	}
}

func TestConciseStepsAndRelevantLogs(t *testing.T) {
	nodes := []operatorNode{{DisplayName: "wrapper", Type: "DAG", Phase: "Succeeded"}, {DisplayName: "plan", Type: "Pod", Phase: "Succeeded"}, {DisplayName: "Manual-Approval", Type: "Suspend", Phase: "Running"}}
	var out strings.Builder
	if err := showSteps(&out, nodes, false); err != nil || out.String() != "STEP\tSTATE\nplan\tSucceeded\nManual-Approval\tRunning\n" {
		t.Fatalf("concise: %q %v", out.String(), err)
	}
	long := strings.Repeat("e", 64000) + "\n"
	diagnostic := "time=\"2026-12-25T01:00:00Z\" level=info msg=\"sub-process exited\" argo=true error=\"failed\""
	kube := func(_ context.Context, _ io.Reader, w io.Writer, _ ...string) error {
		_, err := io.WriteString(w, "\n"+long+strings.Replace(diagnostic, "failed", "<nil>", 1)+"\n"+diagnostic)
		return err
	}
	out.Reset()
	if err := streamLogs(context.Background(), kube, &out, false); err != nil || out.String() != long+diagnostic {
		t.Fatalf("lost log bytes: %v", err)
	}
}
