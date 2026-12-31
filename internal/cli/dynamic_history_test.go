package cli

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"strings"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
)

func TestHistoryDynamicBinding(t *testing.T) {
	for _, engine := range []string{"argo", "tekton"} {
		t.Run(engine, func(t *testing.T) {
			f := historyFixture(t, engine)
			binding := hMap{}
			x := f.stack["status"].(hMap)["execution"].(hMap)["integration"].(hMap)
			for k, v := range x {
				binding[k] = v
			}
			binding["controllerClaim"], binding["reviewDigest"] = true, true
			spec := f.run["spec"].(hMap)
			meta := f.run["metadata"].(hMap)
			var digest string
			if engine == "argo" {
				binding["approvalRequest"] = "approval-request"
				delete(spec, "workflowTemplateRef")
				meta["annotations"] = hMap{}
				spec["entrypoint"] = "reconcile"
				spec["templates"] = []any{hMap{"name": "reconcile", "container": hMap{"image": "demo"}}}
				args := spec["arguments"]
				spec["arguments"] = hMap{"parameters": []any{hMap{"name": "intent"}}}
				digest = tekton.Digest(spec)
				spec["arguments"] = args
				check := hMap{"kind": "Workflow", "apiVersion": "argoproj.io/v1alpha1", "metadata": hMap{"name": "check-" + strings.Repeat("a", 40), "annotations": hMap{"iacstack.io/check-uid": "request-uid"}, "labels": meta["labels"]}}
				f.list = append(f.list, check)
			} else {
				digest = binding["sha256"].(string)
				x["sha256"] = strings.Repeat("f", 64)
			}
			binding["registration"] = hMap{"stackNamespace": "team", "templateUID": "old-template", "accountUID": "old-account", "digest": digest}
			raw, _ := json.Marshal(binding)
			meta["annotations"].(hMap)["iacstack.io/native-binding"] = string(raw)
			out, err := f.call("steps stack --sequence 2")
			if err != nil || !strings.Contains(out, "plan") {
				t.Fatalf("%s %v", out, err)
			}
			meta["annotations"].(hMap)["iacstack.io/native-binding"] = strings.ReplaceAll(string(raw), digest, strings.Repeat("0", 64))
			out, err = f.call("history stack")
			if err == nil || out != "" {
				t.Fatalf("substituted binding: %s %v", out, err)
			}
		})
	}
}

func TestNativeArgoReviewReadAndDecision(t *testing.T) {
	f := historyFixture(t, "argo")
	x := f.stack["status"].(hMap)["execution"].(hMap)
	f.stack["metadata"].(hMap)["generation"] = 4
	b := x["integration"].(hMap)
	b["approvalRequest"], b["controllerClaim"], b["reviewDigest"] = "approval-request", true, true
	spec := f.run["spec"].(hMap)
	delete(spec, "workflowTemplateRef")
	args := spec["arguments"].(hMap)
	req, err := execution.DecodeRequest([]byte(args["parameters"].([]any)[0].(hMap)["value"].(string)), f.native)
	if err != nil {
		t.Fatal(err)
	}
	spec["entrypoint"] = "reconcile"
	spec["templates"] = []any{hMap{"name": "reconcile", "container": hMap{"image": "demo"}}}
	spec["arguments"] = hMap{"parameters": []any{hMap{"name": "intent"}}}
	b["registration"] = hMap{"templateUID": "template", "accountUID": "account", "stackNamespace": "team", "digest": tekton.Digest(spec)}
	spec["arguments"] = args
	x["intent"], x["workflow"], x["workflowUID"], x["sequence"], x["intentHash"] = req.Intent, f.native, "native-uid", 2, req.IntentHash
	id := strings.Repeat("a", 64)
	digest := fmt.Sprintf("%x", sha256.Sum256([]byte("text")))
	x["approval"] = hMap{"workflow": req.Workflow, "intentHash": req.IntentHash, "workflowUID": "native-uid", "nodeID": "gate", "artifactNodeID": "node", "planID": id, "artifact": "review", "pending": true, "expiresAt": time.Now().Add(time.Hour).UTC(), "preview": hMap{"size": 4, "mediaType": "text/plain", "sha256": digest, "workflowUID": "native-uid"}}
	status := f.run["status"].(hMap)
	status["phase"] = "Running"
	raw := hMap{"data": "text"}
	node := status["nodes"].(hMap)["node"].(hMap)
	node["phase"] = "Succeeded"
	node["outputs"].(hMap)["artifacts"].([]any)[0].(hMap)["raw"] = raw
	for _, cmd := range []string{"plan stack", "artifacts stack --artifact review", "approve stack --plan-id " + id} {
		out, e := f.call(cmd)
		if e != nil || strings.HasPrefix(cmd, "approve") && !strings.Contains(f.decision, digest) || !strings.HasPrefix(cmd, "approve") && out != "text" {
			t.Errorf("%s %q %v", cmd, out, e)
		}
		f.decision = ""
		spec["entrypoint"] = "changed"
		if out, e = f.call(cmd); e == nil || out != "" || f.decision != "" {
			t.Fatalf("untrusted spec accepted %s", cmd)
		}
		spec["entrypoint"] = "reconcile"
		raw["data"] = "junk"
		if out, e = f.call(cmd); e == nil || out != "" || f.decision != "" {
			t.Fatalf("modified review accepted %s", cmd)
		}
		raw["data"] = "text"
	}
}

func TestCurrentManagedApprovalHintRequiresSummary(t *testing.T) {
	for _, managed := range []bool{true, false} {
		stack := strings.Replace(statusStack, `"status":{`, fmt.Sprintf(`"status":{"capabilities":{"managedApproval":%t},`, managed), 1)
		table := queryStatus(t, "table", statusRead{stack: stack})
		if strings.Contains(table, "kubectl iacstack plan stack -n team") {
			t.Fatal(table)
		}
	}
}
