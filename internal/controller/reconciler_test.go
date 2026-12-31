package controller

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	corev1 "k8s.io/api/core/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/apimachinery/pkg/util/validation"
	"k8s.io/client-go/rest"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

const name = "simulator-network"

var fixed = time.Date(2026, 1, 1, 0, 0, 0, 0, time.UTC)

func fixture(t *testing.T) (*Reconciler, *unstructured.Unstructured) {
	t.Helper()
	o := stackObject()
	o.SetName(name)
	o.SetNamespace("platform-system")
	o.SetUID(types.UID("test-uid"))
	o.SetGeneration(1)
	o.SetAnnotations(map[string]string{revision: strings.Repeat("a", 40)})
	o.Object["spec"] = M{"sourceRef": M{"repository": "https://example.org/stacks.git", "path": "foundation/stacks/simulator"}, "inputs": M{"arbitrary-key": "arbitrary-value"}}
	scheme := runtime.NewScheme()
	if err := corev1.AddToScheme(scheme); err != nil {
		t.Fatal(err)
	}
	cl := fake.NewClientBuilder().WithScheme(scheme).
		WithIndex(stackObject(), "metadata.name", func(o client.Object) []string { return []string{o.GetName()} }).
		WithStatusSubresource(checkObject(), retryObject(), stackObject(), argo.WorkflowObject(), RunRequestObject()).WithObjects(o).Build()
	config, e := LoadConfig("testdata/controller-config.yaml")
	if e != nil {
		t.Fatal(e)
	}
	defaultName, configs, e := config.Integrations()
	if e != nil {
		t.Fatal(e)
	}
	r := &Reconciler{Engines: map[string]execengine.Engine{defaultName: &argo.Adapter{Client: cl, Reader: cl, Config: configs[defaultName].WorkflowConfig}}, DefaultWorkflow: defaultName, Client: cl, Reader: cl, StackNamespace: "platform-system", Now: func() time.Time { return fixed }}
	return r, o
}
func getStack(t *testing.T, r *Reconciler) *unstructured.Unstructured {
	t.Helper()
	o := stackObject()
	if e := r.Get(context.Background(), client.ObjectKey{Namespace: r.StackNamespace, Name: name}, o); e != nil {
		t.Fatal(e)
	}
	return o
}
func getRun(t *testing.T, r *Reconciler) M {
	return obj(obj(getStack(t, r).Object["status"])["execution"])
}
func tick(t *testing.T, r *Reconciler, n int) ctrl.Result {
	t.Helper()
	var result ctrl.Result
	for i := 0; i < n; i++ {
		var e error
		result, e = r.Reconcile(context.Background(), ctrl.Request{NamespacedName: client.ObjectKey{Namespace: r.StackNamespace, Name: name}})
		if e != nil {
			t.Fatal(e)
		}
	}
	return result
}
func current(t *testing.T, r *Reconciler) *unstructured.Unstructured {
	t.Helper()
	w, e := r.Engines[r.DefaultWorkflow].(*argo.Adapter).Raw(context.Background(), str(getRun(t, r)["workflow"]))
	if e != nil || w == nil {
		t.Fatalf("workflow: %v", e)
	}
	return w
}
func workflowStatus(t *testing.T, r *Reconciler, phase, progress, outcome, token string) {
	t.Helper()
	var result M
	if outcome != "" {
		result = M{"outcome": outcome, "reason": "FixtureDiagnostic"}
	}
	workflowOutputs(t, r, phase, progress, result, token)
}

func workflowOutputs(t *testing.T, r *Reconciler, phase, progress string, result M, token string) {
	t.Helper()
	w := current(t, r)
	run := getRun(t, r)
	names := r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Output
	p := []any{}
	add := func(name string, fields M) {
		fields["workflow"], fields["intentHash"] = run["workflow"], run["intentHash"]
		data, err := json.Marshal(fields)
		if err != nil {
			t.Fatal(err)
		}
		p = append(p, M{"name": name, "value": string(data)})
	}
	add(names.ResolvedSource, M{"reference": "immutable-rev", "binding": "destination-01"})
	if progress != "" {
		add(names.State, M{"phase": progress})
	}
	if result != nil {
		add(names.Result, result)
	}
	if token != "" {
		add(names.Authorization, M{"token": token})
	}
	w.Object["status"] = M{"phase": phase, "outputs": M{"parameters": p}}
	if err := r.Status().Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
}

func grantAndClaim(t *testing.T, r *Reconciler) {
	t.Helper()
	workflowStatus(t, r, "Running", "", "", "hash")
	tick(t, r, 1)
	o := getStack(t, r)
	status := obj(o.Object["status"])
	run := obj(status["execution"])
	if run["authorization"] != "hash" {
		t.Fatal(run)
	}
	status["claim"] = M{"workflow": run["workflow"], "intentHash": run["intentHash"], "authorization": "hash"}
	if err := r.Status().Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
}
func change(t *testing.T, r *Reconciler, k string, v any) {
	t.Helper()
	o := getStack(t, r)
	obj(o.Object["spec"])[k] = v
	o.SetGeneration(o.GetGeneration() + 1)
	if e := r.Update(context.Background(), o); e != nil {
		t.Fatal(e)
	}
}
func reason(t *testing.T, r *Reconciler) string {
	a := arr(obj(getStack(t, r).Object["status"])["conditions"])
	if len(a) == 0 {
		return ""
	}
	return str(obj(a[0])["reason"])
}
func TestIntent(t *testing.T) {
	_, o := fixture(t)
	d, err := Intent(o)
	if err != nil || obj(d["inputs"])["arbitrary-key"] != "arbitrary-value" ||
		obj(d["sourceRef"])["version"] != "latest" || d["revisionAnnotation"] != strings.Repeat("a", 40) {
		t.Fatalf("%v %v", d, err)
	}
	obj(o.Object["spec"])["inputs"] = M{"region-free": "updated"}
	updated, err := Intent(o)
	if err != nil || execution(d, nil, "GitOps", 0)["intentHash"] == execution(updated, nil, "GitOps", 0)["intentHash"] {
		t.Fatal("mudança de contexto não alterou a identidade")
	}
	for _, path := range []string{"../x", "a/../x", "a/./x", "a//x", "a/", "/a", "./a"} {
		obj(obj(o.Object["spec"])["sourceRef"])["path"] = path
		if _, err := Intent(o); err == nil {
			t.Fatalf("caminho inválido aceito: %s", path)
		}
	}
}

func TestIdempotency(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 2)
	run := getRun(t, r)
	if num(run["sequence"]) != 1 || !strings.HasPrefix(str(run["workflow"]), name+"-") {
		t.Fatal(run)
	}
	w, e := r.Engines[r.DefaultWorkflow].(*argo.Adapter).Raw(context.Background(), str(run["workflow"]))
	if e != nil || w != nil {
		t.Fatal("workflow antes de persistir intenção")
	}
	tick(t, r, 5)
	if getRun(t, r)["workflow"] != run["workflow"] || !yes(getRun(t, r)["created"]) {
		t.Fatal("duplicação")
	}
}

func TestWorkflowName(t *testing.T) {
	intent := M{"stack": "entity-a.network-" + strings.Repeat("network-", 9) + "uat", "uid": "first-uid"}
	first := execution(intent, nil, "GitOps", 0)
	firstName := str(first["workflow"])
	if errors := validation.IsDNS1123Label(firstName); len(errors) != 0 || !strings.HasPrefix(firstName, "entity-a-network-") {
		t.Fatalf("nome inválido %q: %v", firstName, errors)
	}
	if retry := str(execution(intent, first, "Retry", 1)["workflow"]); retry == firstName || !strings.HasSuffix(retry, "-2") {
		t.Fatalf("nova tentativa sem sequência distinta: %q", retry)
	}
	intent["uid"] = "second-uid"
	if recreated := str(execution(intent, nil, "GitOps", 0)["workflow"]); recreated == firstName {
		t.Fatalf("stack recriada reutilizou o nome %q", recreated)
	}
}

func TestAuthorization(t *testing.T) {
	for _, test := range []struct {
		name, phase, outcome, token string
		allow                       bool
	}{
		{"request", "Running", "", "hash", true},
		{"waiting", "Waiting", "", "", false},
		{"external gate completed", "Waiting", "", "hash", true},
		{"contradictory", "Running", "Blocked", "hash", false},
	} {
		t.Run(test.name, func(t *testing.T) {
			r, _ := fixture(t)
			tick(t, r, 4)
			workflowStatus(t, r, "Running", test.phase, test.outcome, test.token)
			tick(t, r, 1)
			if (getRun(t, r)["authorization"] == "hash") != test.allow {
				t.Fatal(getRun(t, r))
			}
		})
	}
}
func TestCancelBeforeApply(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	change(t, r, "inputs", M{"arbitrary-key": "changed-value"})
	tick(t, r, 2)
	if obj(current(t, r).Object["spec"])["shutdown"] != "Terminate" {
		t.Fatal("não cancelou")
	}
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 3)
	if num(getRun(t, r)["sequence"]) != 2 {
		t.Fatal(getRun(t, r))
	}
}
func TestActiveApplyPreserved(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	grantAndClaim(t, r)
	change(t, r, "inputs", M{"arbitrary-key": "changed-value"})
	tick(t, r, 1)
	if obj(current(t, r).Object["spec"])["shutdown"] != nil {
		t.Fatal("apply interrompido")
	}
	workflowStatus(t, r, "Succeeded", "Running", "Verified", "hash")
	tick(t, r, 2)
	if num(getRun(t, r)["sequence"]) != 2 {
		t.Fatal(getRun(t, r))
	}
}
func TestMissingWorkflow(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	if e := r.Delete(context.Background(), current(t, r)); e != nil {
		t.Fatal(e)
	}
	tick(t, r, 2)
	if reason(t, r) != "RetriesExhausted" || getRun(t, r)["reason"] != "ExecutionMissing" {
		t.Fatal(reason(t, r))
	}
}
func TestDriftTimer(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "reconciliation", M{"driftCheckInterval": "45s"})
	tick(t, r, 4)
	workflowStatus(t, r, "Succeeded", "Running", "NoChanges", "")
	tick(t, r, 1)
	result := tick(t, r, 1)
	if result.RequeueAfter != 45*time.Second {
		t.Fatal(result)
	}
	r.Now = func() time.Time { return fixed.Add(45 * time.Second) }
	tick(t, r, 2)
	if getRun(t, r)["trigger"] != "DriftCheck" || getRun(t, r)["pinnedReference"] != "immutable-rev" {
		t.Fatal(getRun(t, r))
	}
}
func TestRetry(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "reconciliation", M{"retryPolicy": M{"strategy": "Fixed", "interval": "10s", "maxRetries": int64(1)}})
	tick(t, r, 4)
	workflowStatus(t, r, "Failed", "Running", "", "")
	tick(t, r, 1)
	if tick(t, r, 1).RequeueAfter != 10*time.Second {
		t.Fatal("timer")
	}
	r.Now = func() time.Time { return fixed.Add(10 * time.Second) }
	tick(t, r, 2)
	if num(getRun(t, r)["attempt"]) != 1 || getRun(t, r)["pinnedReference"] != "immutable-rev" {
		t.Fatal(getRun(t, r))
	}
	workflowStatus(t, r, "Failed", "Running", "", "")
	tick(t, r, 1)
	r.Now = func() time.Time { return fixed.Add(time.Hour) }
	tick(t, r, 2)
	if num(getRun(t, r)["sequence"]) != 2 {
		t.Fatal("retry ilimitado")
	}
}
func TestSuspend(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "suspend", true)
	tick(t, r, 4)
	if reason(t, r) != "Suspended" || len(getRun(t, r)) != 0 {
		t.Fatal("suspensão")
	}
}
func TestDependencies(t *testing.T) {
	_, o := fixture(t)
	obj(o.Object["spec"])["dependsOn"] = []any{M{"name": "dependent"}}
	spec, err := specOf(o)
	if err != nil {
		t.Fatal(err)
	}
	if dependencyReason(nil, o, spec, "apply") != "DependencyBlocked" {
		t.Fatal("dependência ausente aceita")
	}
	other := o.DeepCopy()
	other.SetName("dependent")
	obj(other.Object["spec"])["dependsOn"] = []any{M{"name": o.GetName()}}
	if dependencyReason([]unstructured.Unstructured{*o, *other}, o, spec, "apply") != "DependencyCycle" {
		t.Fatal("ciclo aceito")
	}
	obj(other.Object["spec"])["dependsOn"] = []any{}
	obj(other.Object["spec"])["inputs"] = M{"another": "context"}
	desired, err := Intent(other)
	if err != nil {
		t.Fatal(err)
	}
	other.Object["status"] = M{"observedGeneration": int64(1), "execution": M{"intent": desired}, "conditions": []any{M{"type": "Ready", "status": "True", "observedGeneration": int64(1)}}}
	if dependencyReason([]unstructured.Unstructured{*o, *other}, o, spec, "apply") != "" {
		t.Fatal("dependência pronta de outro contexto deveria ser aceita")
	}
	other.SetGeneration(2)
	if dependencyReason([]unstructured.Unstructured{*o, *other}, o, spec, "apply") != "DependencyBlocked" {
		t.Fatal("geração obsoleta aceita")
	}
}
func TestRetainAndDestroy(t *testing.T) {
	for _, destroy := range []bool{false, true} {
		t.Run(map[bool]string{false: "retain", true: "destroy"}[destroy], func(t *testing.T) {
			r, _ := fixture(t)
			if destroy {
				change(t, r, "lifecycle", M{"deletionPolicy": "Destroy"})
			}
			tick(t, r, 1)
			o := getStack(t, r)
			if e := r.Delete(context.Background(), o); e != nil {
				t.Fatal(e)
			}
			tick(t, r, 4)
			if destroy {
				if obj(getRun(t, r)["intent"])["operation"] != "destroy" {
					t.Fatal("intenção destroy")
				}
				grantAndClaim(t, r)
				workflowStatus(t, r, "Succeeded", "Waiting", "Verified", "hash")
				tick(t, r, 2)
			}
			check := stackObject()
			e := r.Get(context.Background(), client.ObjectKey{Namespace: r.StackNamespace, Name: name}, check)
			if !apierrors.IsNotFound(e) {
				t.Fatalf("finalizer: %v", e)
			}
		})
	}
}
func TestBlockedResult(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	workflowStatus(t, r, "Succeeded", "Running", "Blocked", "")
	tick(t, r, 1)
	result := obj(obj(getStack(t, r).Object["status"])["result"])
	if reason(t, r) != "ExecutionBlocked" || result["reason"] != "FixtureDiagnostic" {
		t.Fatal(reason(t, r), result)
	}
}

func TestEnvtestStatusCAS(t *testing.T) {
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("configure KUBEBUILDER_ASSETS")
	}
	env := &envtest.Environment{CRDDirectoryPaths: []string{filepath.Join("..", "..", "config", "crd")}, ErrorIfCRDPathMissing: true}
	// Keep the API server on loopback in isolated test containers.
	env.ControlPlane.GetAPIServer().Configure().Set("advertise-address", "127.0.0.1")
	cfg, e := env.Start()
	if e != nil {
		t.Fatal(e)
	}
	defer func() {
		if e := env.Stop(); e != nil {
			t.Error(e)
		}
	}()
	c, e := client.New(cfg, client.Options{})
	if e != nil {
		t.Fatal(e)
	}
	ns := &unstructured.Unstructured{Object: M{"apiVersion": "v1", "kind": "Namespace", "metadata": M{"name": "platform-system"}}}
	if e = c.Create(context.Background(), ns); e != nil {
		t.Fatal(e)
	}
	_, o := fixture(t)
	o.SetUID("")
	o.SetResourceVersion("")
	o.SetGeneration(0)
	obj(o.Object["spec"])["workflowRef"] = M{"name": "custom-workflow"}
	if e = c.Create(context.Background(), o); e != nil {
		t.Fatal(e)
	}
	if obj(obj(o.Object["spec"])["workflowRef"])["name"] != "custom-workflow" {
		t.Fatal("workflowRef pruned by CRD")
	}
	stale := o.DeepCopy()
	o.Object["status"] = M{"claim": M{"workflow": "test-wf", "intentHash": strings.Repeat("a", 64), "authorization": "test-token"}}
	if e = c.Status().Update(context.Background(), o); e != nil {
		t.Fatal(e)
	}
	stale.Object["status"] = M{"execution": M{"cancelling": true}}
	if e = c.Status().Update(context.Background(), stale); !apierrors.IsConflict(e) {
		t.Fatalf("esperava conflito, obtido %v", e)
	}

	// A partir da mesma versão, claim e revogação disputam o status.
	ctx := context.Background()
	o.Object["status"] = M{"execution": M{"authorization": "token"}}
	if err := c.Status().Update(ctx, o); err != nil {
		t.Fatal(err)
	}
	cancel, applying := o.DeepCopy(), o.DeepCopy()
	cancel.Object["status"] = M{"execution": M{"cancelling": true}}
	patch, err := json.Marshal([]M{
		{"op": "test", "path": "/metadata/resourceVersion", "value": o.GetResourceVersion()},
		{"op": "add", "path": "/status/claim", "value": M{
			"workflow": "test-wf", "intentHash": strings.Repeat("a", 64), "authorization": "token",
		}},
	})
	if err != nil {
		t.Fatal(err)
	}
	start, results := make(chan struct{}), make(chan error, 2)
	go func() {
		<-start
		results <- c.Status().Update(ctx, cancel)
	}()
	go func() {
		<-start
		results <- c.Status().Patch(ctx, applying, client.RawPatch(types.JSONPatchType, patch))
	}()
	close(start)
	first, second := <-results, <-results
	if (first == nil) == (second == nil) {
		t.Fatalf("esperava apenas um vencedor, obtidos %v e %v", first, second)
	}
	if err := c.Get(ctx, client.ObjectKeyFromObject(o), o); err != nil {
		t.Fatal(err)
	}
	status := obj(o.Object["status"])
	cancelled, claimed := yes(obj(status["execution"])["cancelling"]), len(obj(status["claim"])) != 0
	if cancelled == claimed {
		t.Fatalf("estado concorrente incompatível: %v", status)
	}

	// Check the API's Table response used by kubectl, not just the CRD YAML.
	o.Object["status"] = M{
		"summary": M{"status": "Awaiting approval", "approval": "Pending", "drift": "Unknown", "nextAction": "Review plan"},
		"execution": M{"phase": "Waiting", "workflow": "custom-42", "workflowUID": "workflow-42-uid",
			"integration": M{"namespace": "argo-workflows"}, "intent": M{"generation": int64(1)}},
		"conditions": []any{
			M{"type": "Reconciling", "status": "False", "reason": "Running", "message": "", "lastTransitionTime": fixed.Format(time.RFC3339)},
			M{"type": "ExecutionWaiting", "status": "True", "reason": "Waiting", "message": "", "lastTransitionTime": fixed.Format(time.RFC3339)},
		},
	}
	if err := c.Status().Update(ctx, o); err != nil {
		t.Fatal(err)
	}
	if obj(obj(o.Object["status"])["execution"])["workflowUID"] != "workflow-42-uid" {
		t.Fatal("workflow UID was pruned")
	}
	h, err := rest.HTTPClientFor(cfg)
	if err != nil {
		t.Fatal(err)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, strings.TrimRight(cfg.Host, "/")+"/apis/iacstack.io/v1alpha1/iacstacks", nil)
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Accept", "application/json;as=Table;g=meta.k8s.io;v=v1")
	resp, err := h.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		body, _ := io.ReadAll(resp.Body)
		t.Fatalf("unexpected table status %d: %s", resp.StatusCode, body)
	}
	var table struct{ Rows []struct{ Cells []any } }
	if err := json.NewDecoder(resp.Body).Decode(&table); err != nil || len(table.Rows) != 1 {
		t.Fatalf("unexpected table %d: %+v (%v)", resp.StatusCode, table, err)
	}
	cells := table.Rows[0].Cells
	if len(cells) != 11 || cells[1] != "Awaiting approval" || cells[2] != "Pending" || cells[3] != "Unknown" || cells[4] != "Review plan" ||
		cells[6] != "Waiting" || cells[7] != "Waiting" || cells[8] != "custom-42" || cells[9] != "argo-workflows" || cells[10] != float64(1) {
		t.Fatalf("unexpected operational columns: %v", cells)
	}
}

func TestRenamedIntegration(t *testing.T) {
	r, _ := fixture(t)
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.TemplateRef.Name = "custom-workflow"
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Input.Intent = "request-json"
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Output.State = "policy-output"
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Output.Authorization = "authorized-hash"
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Output.Result = "verification"
	tick(t, r, 4)
	w := current(t, r)
	spec := obj(w.Object["spec"])
	if obj(spec["workflowTemplateRef"])["name"] != "custom-workflow" {
		t.Fatal(spec)
	}
	inputs := arr(obj(spec["arguments"])["parameters"])
	if len(inputs) != 1 || obj(inputs[0])["name"] != "request-json" {
		t.Fatal(inputs)
	}
	workflowStatus(t, r, "Running", "Running", "", "hash")
	tick(t, r, 1)
	if getRun(t, r)["authorization"] != "hash" {
		t.Fatal("contrato renomeado não reconhecido")
	}
}
func TestIntegrationChangeBlocksActiveRun(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	old := getRun(t, r)["workflow"]
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Parameters.Output.State = "different-decision"
	tick(t, r, 1)
	if reason(t, r) != "IntegrationChanged" || getRun(t, r)["workflow"] != old {
		t.Fatal("execução não preservada")
	}
}
func TestWorkflowOperationalFailure(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	w := current(t, r)
	w.Object["status"] = M{"phase": "Failed", "nodes": M{"arbitrary": M{"templateName": "arbitrary-step", "phase": "Error"}}}
	if err := r.Status().Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	if reason(t, r) != "ExecutionFailed" {
		t.Fatal(reason(t, r))
	}
}

func TestUnclaimedVerifiedResult(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	workflowStatus(t, r, "Succeeded", "Running", "Verified", "hash")
	tick(t, r, 1)
	if reason(t, r) != "InvalidExecutionContract" {
		t.Fatal(reason(t, r))
	}
}

func TestAuthorizationCannotChangeAfterGrant(t *testing.T) {
	for _, changed := range []string{"", "changed-token"} {
		t.Run(changed, func(t *testing.T) {
			r, _ := fixture(t)
			tick(t, r, 4)
			workflowStatus(t, r, "Running", "Running", "", "hash")
			tick(t, r, 1)
			if getRun(t, r)["authorization"] != "hash" {
				t.Fatal(getRun(t, r))
			}
			workflowStatus(t, r, "Running", "Running", "", changed)
			tick(t, r, 2)
			if getRun(t, r)["authorization"] != nil ||
				obj(current(t, r).Object["spec"])["shutdown"] != "Terminate" {
				t.Fatal(getRun(t, r))
			}
		})
	}
}

func TestWorkflowSelection(t *testing.T) {
	r, _ := fixture(t)
	first := r.Engines[r.DefaultWorkflow].(*argo.Adapter)
	second := *first
	second.Config.TemplateRef.Name = "other-template"
	second.Config.ServiceAccountName = "other-executor"
	second.Config.Namespace = "other-workflows"
	r.Engines = map[string]execengine.Engine{"first": first, "second": &second}
	r.DefaultWorkflow = "first"
	change(t, r, "workflowRef", M{"name": "second"})
	tick(t, r, 4)
	run := getRun(t, r)
	w, err := second.Raw(context.Background(), str(run["workflow"]))
	if err != nil || w == nil {
		t.Fatalf("selected workflow: %v", err)
	}
	if run["workflowRef"] != "second" || obj(obj(run["intent"])["workflowRef"])["name"] != "second" ||
		obj(obj(w.Object["spec"])["workflowTemplateRef"])["name"] != "other-template" ||
		obj(w.Object["spec"])["serviceAccountName"] != "other-executor" {
		t.Fatal(run)
	}
	change(t, r, "workflowRef", M{"name": "first"})
	tick(t, r, 2)
	w, err = second.Raw(context.Background(), str(run["workflow"]))
	if err != nil || w == nil || obj(w.Object["spec"])["shutdown"] != "Terminate" {
		t.Fatalf("old integration was not used for cancellation: %v", err)
	}
	w.Object["status"] = M{"phase": "Failed"}
	if err := r.Status().Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 4)
	if getRun(t, r)["workflowRef"] != "first" || num(getRun(t, r)["sequence"]) != 2 {
		t.Fatal(getRun(t, r))
	}
	if obj(obj(current(t, r).Object["spec"])["workflowTemplateRef"])["name"] != first.Config.TemplateRef.Name {
		t.Fatal("wrong template after switching")
	}
}

func TestUnknownWorkflowBlocked(t *testing.T) {
	r, _ := fixture(t)
	r.Engines = map[string]execengine.Engine{"default": r.Engines[r.DefaultWorkflow]}
	r.DefaultWorkflow = "default"
	change(t, r, "workflowRef", M{"name": "unregistered"})
	tick(t, r, 3)
	if reason(t, r) != "UnknownWorkflow" || len(getRun(t, r)) != 0 {
		t.Fatal(getRun(t, r), reason(t, r))
	}
}

func TestWithoutAuthorizationPreservesActiveExecution(t *testing.T) {
	r, _ := fixture(t)
	a := r.Engines[r.DefaultWorkflow].(*argo.Adapter)
	disabled := false
	a.Config.Contract.Authorization = &disabled
	r.Engines = map[string]execengine.Engine{"default": a}
	r.DefaultWorkflow = "default"
	tick(t, r, 4)
	old := getRun(t, r)["workflow"]
	workflowStatus(t, r, "Running", "Running", "", "")
	tick(t, r, 1)
	change(t, r, "inputs", M{"updated": "value"})
	tick(t, r, 2)
	if getRun(t, r)["workflow"] != old || obj(current(t, r).Object["spec"])["shutdown"] != nil {
		t.Fatal("execution interrupted")
	}
	if getRun(t, r)["authorization"] != nil || getRun(t, r)["phase"] == "Applying" {
		t.Fatal("authorization or apply-start was inferred")
	}
	workflowStatus(t, r, "Succeeded", "", "Verified", "")
	tick(t, r, 1)
	if getRun(t, r)["result"] != "Ready" || getRun(t, r)["finishedAt"] == nil {
		t.Fatal(getRun(t, r))
	}
	tick(t, r, 1)
	if num(getRun(t, r)["sequence"]) != 2 || getRun(t, r)["binding"] != "destination-01" {
		t.Fatal(getRun(t, r))
	}
}

func TestWithoutAuthorizationMissingWorkflowFailsClosed(t *testing.T) {
	r, _ := fixture(t)
	disabled := false
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.Authorization = &disabled
	tick(t, r, 3)
	run := getRun(t, r)
	if !yes(run["launchAttempted"]) || yes(run["created"]) {
		t.Fatal(run)
	}
	if err := r.Delete(context.Background(), current(t, r)); err != nil {
		t.Fatal(err)
	}
	change(t, r, "inputs", M{"updated": "value"})
	tick(t, r, 3)
	if reason(t, r) != "ExecutionMissing" || getRun(t, r)["workflow"] != run["workflow"] || getRun(t, r)["finishedAt"] != nil {
		t.Fatal(getRun(t, r))
	}
}

func TestWithoutAuthorizationDestroy(t *testing.T) {
	r, _ := fixture(t)
	disabled := false
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.Authorization = &disabled
	change(t, r, "lifecycle", M{"destroy": true})
	tick(t, r, 4)
	workflowStatus(t, r, "Succeeded", "", "Verified", "")
	tick(t, r, 1)
	if reason(t, r) != "Verified" || getRun(t, r)["result"] != "Destroyed" {
		t.Fatal(getRun(t, r))
	}
}

func TestAuthorizationConfigurationChangeDuringExecution(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	old := getRun(t, r)["workflow"]
	disabled := false
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.Authorization = &disabled
	tick(t, r, 1)
	if reason(t, r) != "IntegrationChanged" || getRun(t, r)["workflow"] != old ||
		obj(current(t, r).Object["spec"])["shutdown"] != nil {
		t.Fatal("active execution configuration changed")
	}
}

func TestWithoutAuthorizationSuspensionPreservesExecution(t *testing.T) {
	r, _ := fixture(t)
	disabled := false
	r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.Authorization = &disabled
	tick(t, r, 4)
	old := getRun(t, r)["workflow"]
	change(t, r, "suspend", true)
	tick(t, r, 2)
	if getRun(t, r)["workflow"] != old || obj(current(t, r).Object["spec"])["shutdown"] != nil {
		t.Fatal("execution interrupted on suspend")
	}
	workflowStatus(t, r, "Succeeded", "", "Verified", "")
	tick(t, r, 3)
	if reason(t, r) != "Suspended" || getRun(t, r)["workflow"] != old {
		t.Fatal(getRun(t, r))
	}
}

func requestRetry(t *testing.T, r *Reconciler) {
	t.Helper()
	o := getStack(t, r)
	annotations := o.GetAnnotations()
	annotations[retryAnnotation] = str(obj(obj(o.Object["status"])["execution"])["workflow"])
	o.SetAnnotations(annotations)
	if err := r.Update(context.Background(), o); err != nil {
		t.Fatal(err)
	}
}

func TestRetryBudgetStopsDriftAcrossRestart(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "reconciliation", M{"driftCheckInterval": "1h", "retryPolicy": M{"strategy": "Fixed", "interval": "24h", "maxRetries": int64(3)}})
	now := fixed
	r.Now = func() time.Time { return now }
	tick(t, r, 4)
	for attempt := int64(0); attempt <= 3; attempt++ {
		if num(getRun(t, r)["attempt"]) != attempt {
			t.Fatal(getRun(t, r))
		}
		workflowStatus(t, r, "Failed", "", "", "")
		tick(t, r, 2)
		if attempt < 3 {
			if getRun(t, r)["nextRetryAt"] != now.Add(24*time.Hour).Format(time.RFC3339) {
				t.Fatal(getRun(t, r))
			}
			now = now.Add(24 * time.Hour)
			tick(t, r, 3)
		}
	}
	restarted, _ := fixture(t)
	restarted.Client, restarted.Reader, restarted.Engines = r.Client, r.Reader, r.Engines
	now = now.Add(7 * 24 * time.Hour)
	restarted.Now = func() time.Time { return now }
	if result := tick(t, restarted, 3); result.RequeueAfter != 0 || reason(t, restarted) != "RetriesExhausted" || num(getRun(t, restarted)["sequence"]) != 4 {
		t.Fatal(result, getRun(t, restarted))
	}
	requestRetry(t, restarted)
	tick(t, restarted, 5)
	run := getRun(t, restarted)
	if run["trigger"] != "ManualRetry" || num(run["attempt"]) != 0 || num(run["sequence"]) != 5 {
		t.Fatal(run)
	}
}

func TestClaimedFailureCannotReplayThroughLegacyAnnotation(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	grantAndClaim(t, r)
	previous := getRun(t, r)
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 2)
	requestRetry(t, r)
	tick(t, r, 5)
	run := getRun(t, r)
	if reason(t, r) != "OutcomeUncertain" || run["closure"] != "Unknown" ||
		run["finishedAt"] != nil || run["retryEligible"] != false || run["retryBlockedReason"] != "OutcomeUncertain" ||
		run["workflow"] != previous["workflow"] || run["sequence"] != previous["sequence"] {
		t.Fatal(run)
	}
}

func TestMissingClaimedExecutionRequiresAcknowledgement(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 4)
	grantAndClaim(t, r)
	if err := r.Delete(context.Background(), current(t, r)); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 3)
	if reason(t, r) != "ExecutionMissing" || getRun(t, r)["finishedAt"] != nil {
		t.Fatal(getRun(t, r))
	}
	requestRetry(t, r)
	tick(t, r, 5)
	if run := getRun(t, r); run["trigger"] != "ManualRetry" || num(run["sequence"]) != 2 {
		t.Fatal(run)
	}
}

func TestBlockedDeletionCanRetryFrozenIntent(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "lifecycle", M{"deletionPolicy": "Destroy"})
	tick(t, r, 1)
	if err := r.Delete(context.Background(), getStack(t, r)); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 5)
	first := getRun(t, r)
	workflowStatus(t, r, "Succeeded", "", "Blocked", "")
	tick(t, r, 3)
	requestRetry(t, r)
	tick(t, r, 5)
	run := getRun(t, r)
	if run["trigger"] != "ManualRetry" || run["workflow"] == first["workflow"] || !equal(run["intent"], first["intent"]) {
		t.Fatal(run)
	}
}

func TestDependencyRecoveryWaitsForTerminatedExecution(t *testing.T) {
	r, _ := fixture(t)
	change(t, r, "dependsOn", []any{M{"name": "network"}})
	dep := getStack(t, r).DeepCopy()
	dep.SetResourceVersion("")
	dep.SetName("network")
	dep.SetUID("network-uid")
	delete(obj(dep.Object["spec"]), "dependsOn")
	ctx := context.Background()
	if err := r.Create(ctx, dep); err != nil {
		t.Fatal(err)
	}
	intent, err := Intent(dep)
	if err != nil {
		t.Fatal(err)
	}
	dep.Object["status"] = M{}
	setReady := func(value string) {
		t.Helper()
		status := obj(dep.Object["status"])
		status["execution"] = M{"intent": intent}
		status["observedGeneration"] = dep.GetGeneration()
		status["conditions"] = []any{M{"type": "Ready", "status": value, "observedGeneration": dep.GetGeneration()}}
		if err := r.Status().Update(ctx, dep); err != nil {
			t.Fatal(err)
		}
	}
	setReady("True")
	tick(t, r, 4)
	first := getRun(t, r)
	setReady("False")
	tick(t, r, 2)
	setReady("True")
	tick(t, r, 2)
	if getRun(t, r)["workflow"] != first["workflow"] {
		t.Fatal("tentativas concorrentes")
	}
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 5)
	run := getRun(t, r)
	if run["trigger"] != "DependencyReady" || num(run["sequence"]) != 2 || num(run["attempt"]) != 0 {
		t.Fatal(run)
	}
}

func TestExecutionLookupDoesNotFollowCurrentAlias(t *testing.T) {
	r, _ := fixture(t)
	a := r.Engines[r.DefaultWorkflow].(*argo.Adapter)
	disabled := false
	a.Config.Contract.Authorization = &disabled
	b := *a
	b.Config.Namespace = "another-argo"
	r.Engines = map[string]execengine.Engine{"first": a, "second": &b}
	r.DefaultWorkflow = "first"
	tick(t, r, 4)

	ctx := context.Background()
	w := current(t, r)
	if err := r.Delete(ctx, w); err != nil {
		t.Fatal(err)
	}
	w.SetUID("real-execution")
	w.SetResourceVersion("")
	if err := r.Create(ctx, w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Running", "Waiting", "", "")
	tick(t, r, 1)
	old := getRun(t, r)
	if old["phase"] != "Waiting" || old["workflowUID"] != "real-execution" ||
		old["workflowRef"] != "first" || obj(old["integration"])["namespace"] != a.Config.Namespace {
		t.Fatal(old)
	}

	change(t, r, "workflowRef", M{"name": "second"})
	tick(t, r, 1)
	run := getRun(t, r)
	if run["workflow"] != old["workflow"] || run["workflowUID"] != old["workflowUID"] ||
		run["workflowRef"] != old["workflowRef"] || obj(run["integration"])["namespace"] != a.Config.Namespace {
		t.Fatal(run)
	}

	workflowStatus(t, r, "Succeeded", "", "Verified", "")
	tick(t, r, 1)
	if finished := getRun(t, r); finished["result"] != "Ready" || finished["workflowUID"] != old["workflowUID"] {
		t.Fatal(finished)
	}
	tick(t, r, 1)
	if next := getRun(t, r); next["workflow"] == old["workflow"] || next["workflowUID"] != nil ||
		obj(next["integration"])["namespace"] != b.Config.Namespace {
		t.Fatal(next)
	}
}

func TestPolicyDiagnosticsStayWithDeniedAttempt(t *testing.T) {
	r, _ := fixture(t)
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("workflow-a")
	if err := r.Update(t.Context(), w); err != nil {
		t.Fatal(err)
	}
	workflowOutputs(t, r, "Succeeded", "", M{
		"outcome": "Blocked", "reason": "PolicyDenied",
		"details": M{"policyDecision": "Deny", "policyReportRef": "report", "policyWorkflowUID": string(w.GetUID())},
	}, "")
	tick(t, r, 1)
	status := obj(getStack(t, r).Object["status"])
	result := obj(status["result"])
	details := obj(result["details"])
	if reason(t, r) != "ExecutionBlocked" || result["reason"] != "PolicyDenied" ||
		details["policyDecision"] != "Deny" || details["policyReportRef"] != "report" || details["policyWorkflowUID"] != obj(status["execution"])["workflowUID"] {
		t.Fatal("policy diagnostic missing or misattributed")
	}
	requestRetry(t, r)
	tick(t, r, 1)
	status = obj(getStack(t, r).Object["status"])
	next := obj(status["execution"])
	if next["trigger"] != "ManualRetry" || len(obj(status["result"])) != 0 || next["authorization"] != nil || next["acceptedApproval"] != nil {
		t.Fatal("retry inherited policy, approval or authorization")
	}
}
