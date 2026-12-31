package controller

import (
	"bytes"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"

	core "k8s.io/api/core/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	meta "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/client-go/rest"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
	"sigs.k8s.io/yaml"
)

// Exercise admission and readback against an isolated local API, including
// the exact Helm policy. No engine or existing cluster is contacted.
func TestCompositionAPI(t *testing.T) {
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("requires envtest binaries")
	}
	if _, err := exec.LookPath("helm"); err != nil {
		t.Skip("requires helm")
	}
	ctx := t.Context()
	const chart = "../../charts/iacstack-controller"
	const vectors = "../../tests/contract/conformance/platform-v1/"
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	read := func(file string) []byte { b, err := os.ReadFile(vectors + file); must(err); return b }
	local := false
	test := &envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{"../../config/crd", chart + "/optional"}, ErrorIfCRDPathMissing: true}
	cfg, err := test.Start()
	must(err)
	defer func() {
		if err := test.Stop(); err != nil {
			t.Error(err)
		}
	}()
	admin, err := client.New(cfg, client.Options{})
	must(err)
	for _, name := range []string{"platform", "payments", "argo"} {
		must(admin.Create(ctx, &core.Namespace{ObjectMeta: meta.ObjectMeta{Name: name}}))
	}
	values, err := exec.CommandContext(ctx, "helm", "template", "dev", chart, "-n", "platform", "--kube-version", "1.33.0", "-f", vectors+"install.yaml").Output()
	must(err)
	var conf Config
	for _, raw := range bytes.Split(values, []byte("---\n")) {
		var doc unstructured.Unstructured
		if len(bytes.TrimSpace(raw)) == 0 {
			continue
		}
		must(yaml.Unmarshal(raw, &doc))
		switch doc.GetKind() {
		case "ConfigMap":
			if config := str(obj(doc.Object["data"])["controller-config.yaml"]); config != "" {
				must(yaml.UnmarshalStrict([]byte(config), &conf))
				must(conf.Platform.validate())
			}
		case "ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding", "Role", "RoleBinding", "ClusterRole", "ClusterRoleBinding":
		default:
			continue
		}
		must(admin.Create(ctx, &doc))
	}
	policy := liveResource(ctx, admin, "admissionregistration.k8s.io/v1", "ValidatingAdmissionPolicy", conf.Platform.Composition.Policy)
	if policy == nil {
		t.Fatal("no admission policy")
	}
	if intentDigest(policy.Object["spec"]) != conf.Platform.Composition.PolicyDigest {
		t.Fatalf("policy mismatch %s vs %s %s", intentDigest(policy.Object["spec"]), conf.Platform.Composition.PolicyDigest, canonical(policy.Object["spec"]))
	}
	// envtest has no kube-controller-manager to report observedGeneration.
	policy.Object["status"] = M{"observedGeneration": policy.GetGeneration()}
	must(admin.Status().Update(ctx, policy))
	impersonate := func(name, group string) client.Client {
		clone := rest.CopyConfig(cfg)
		clone.Impersonate = rest.ImpersonationConfig{UserName: name, Groups: []string{"system:authenticated", group}}
		cl, err := client.New(clone, client.Options{})
		must(err)
		return cl
	}
	manager := impersonate("system:serviceaccount:platform:dev", "system:serviceaccounts")
	// Isolate admission from RBAC denial: test submitters have the same API access.
	user := impersonate("author", "payments-team")
	denied := impersonate("stranger", "other")
	operator := impersonate("operator", "payments-operators")
	for _, name := range []string{"author", "stranger", "operator", "destroyer"} {
		b := &unstructured.Unstructured{Object: M{"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding", "metadata": M{"name": name, "namespace": "payments"}, "roleRef": M{"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "cluster-admin"}, "subjects": []any{M{"kind": "User", "name": name, "apiGroup": "rbac.authorization.k8s.io"}}}}
		must(admin.Create(ctx, b))
	}
	r, _ := fixture(t)
	r.WatchAllNamespaces = true
	r.Client = manager
	r.Reader = manager
	r.Platform = conf.Platform
	r.Engines["governed"] = r.Engines[r.DefaultWorkflow]
	root := t.TempDir()
	source := &r.Platform.Composition.Sources[0]
	source.Root = root
	path := filepath.Join(root, source.Entries[0].Path)
	must(os.MkdirAll(filepath.Dir(path), 0700))
	cm := &core.ConfigMap{ObjectMeta: meta.ObjectMeta{Namespace: "platform", Name: "payments-public"}, Data: map[string]string{"catalog.json": string(read("catalog.json"))}}
	must(admin.Create(ctx, cm))
	time.Sleep(2 * time.Second)
	if !r.protected(ctx, nil) {
		t.Fatal("protection unavailable", liveResource(ctx, manager, "admissionregistration.k8s.io/v1", "ValidatingAdmissionPolicyBinding", conf.Platform.Composition.Policy))
	}
	must(r.publishCapabilities(ctx))
	capsCM := &core.ConfigMap{}
	capsKey := client.ObjectKey{Namespace: "platform", Name: "iacstack-capabilities"}
	must(admin.Get(ctx, capsKey, capsCM))
	var discovered M
	must(json.Unmarshal([]byte(capsCM.Data["capabilities.json"]), &discovered))
	if discovered["composition"] != "v1alpha1" || discovered["catalog"] != "v1" || discovered["outputContracts"] != "v2" || discovered["history"] != "disabled" || string(read("capabilities.json")) != capsCM.Data["capabilities.json"] {
		t.Fatal(discovered)
	}
	parent := CompositionObject()
	must(json.Unmarshal(read("request.json"), parent))
	if err := denied.Create(ctx, parent.DeepCopy()); !apierrors.IsForbidden(err) {
		t.Fatal("ungranted create", err)
	}
	mismatch := parent.DeepCopy()
	obj(obj(mismatch.Object["spec"])["templateRef"])["digest"] = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	if err := user.Create(ctx, mismatch); !apierrors.IsForbidden(err) {
		t.Fatal("pin mismatch", err)
	}
	must(user.Create(ctx, parent))
	req := ctrl.Request{NamespacedName: client.ObjectKeyFromObject(parent)}
	step := func(count int) {
		t.Helper()
		for i := 0; i < count; i++ {
			_, err := (compositionController{r}).Reconcile(ctx, req)
			must(err)
		}
	}
	lookup := func() M { must(admin.Get(ctx, req.NamespacedName, parent)); return obj(parent.Object["status"]) }
	child := stackObject()
	key := client.ObjectKey{Namespace: "payments", Name: childName(parent, "database")}
	for _, bad := range [][]byte{nil, []byte("untrusted bytes")} {
		if bad != nil {
			must(os.WriteFile(path, bad, 0600))
		}
		step(3)
		if st := lookup(); st["reason"] != "PinUnavailable" || st["phase"] == "Ready" || !apierrors.IsNotFound(admin.Get(ctx, key, child)) {
			t.Fatal(st)
		}
	}
	must(os.WriteFile(path, read("template.json"), 0600))
	reviewed := r.Platform.Composition.PolicyDigest
	r.Platform.Composition.PolicyDigest = "unexpected"
	step(2)
	if lookup()["reason"] != "AdmissionUnavailable" || !apierrors.IsNotFound(admin.Get(ctx, key, child)) {
		t.Fatal("policy drift accepted")
	}
	r.Platform.Composition.PolicyDigest = reviewed
	cm.Data["catalog.json"] = string(bytes.Replace(read("catalog.json"), []byte("demo"), []byte("other"), 1))
	must(admin.Update(ctx, cm))
	step(2)
	if lookup()["reason"] != "CatalogMismatch" || !apierrors.IsNotFound(admin.Get(ctx, key, child)) {
		t.Fatal("projection mismatch accepted")
	}
	cm.Data["catalog.json"] = string(read("catalog.json"))
	must(admin.Update(ctx, cm))
	step(9)
	st := lookup()
	if err := admin.Get(ctx, key, child); err != nil {
		t.Fatal(err, st)
	}
	if yes(obj(child.Object["spec"])["suspend"]) || !marked(parent, child, rowsByID(st)["database"]) || st["phase"] == "Ready" {
		t.Fatal(st)
	}
	if err := denied.Update(ctx, child.DeepCopy()); !apierrors.IsForbidden(err) {
		t.Fatal("child edit", err)
	}
	if err := user.Delete(ctx, parent); !apierrors.IsForbidden(err) {
		t.Fatal("unauthorized delete", err)
	}
	must(operator.Delete(ctx, parent))
	step(6)
	must(admin.Get(ctx, key, child))
	if !yes(obj(child.Object["spec"])["suspend"]) || yes(obj(obj(child.Object["spec"])["lifecycle"])["destroy"]) || child.GetAnnotations()[ownerPrefix+"retained"] != "true" {
		t.Fatal("child not retained")
	}
	if err := admin.Get(ctx, req.NamespacedName, CompositionObject()); !apierrors.IsNotFound(err) {
		t.Fatal(err)
	}

	// A new UID with the same name cannot reuse retained children. This second
	// offering explicitly allows destroy. Feed synthetic, UID-bound observations
	// through the real status subresource without submitting native operations.
	retainedUID := parent.GetUID()
	parent = CompositionObject()
	must(json.Unmarshal(read("request.json"), parent))
	entry := source.Entries[1]
	path = filepath.Join(root, entry.Path)
	must(os.MkdirAll(filepath.Dir(path), 0700))
	must(os.WriteFile(path, read("teardown-template.json"), 0600))
	ref := obj(obj(parent.Object["spec"])["templateRef"])
	ref["version"] = entry.Version
	ref["digest"] = entry.Digest
	must(user.Create(ctx, parent))
	if parent.GetUID() == retainedUID {
		t.Fatal("reused identity")
	}
	step(12)
	if st := lookup(); st["phase"] == "Ready" || len(arr(st["children"])) != 2 {
		t.Fatal(st)
	}
	getChild := func(id string) *unstructured.Unstructured {
		x := stackObject()
		must(manager.Get(ctx, client.ObjectKey{Namespace: "payments", Name: childName(parent, id)}, x))
		if x.GetUID() == child.GetUID() {
			t.Fatal("adopted retained child")
		}
		return x
	}
	observe := func(id, kind string) {
		x := getChild(id)
		d, err := Intent(x)
		must(err)
		run := execution(d, obj(obj(x.Object["status"])["execution"]), "GitOps", 0)
		run["workflowUID"] = "native-" + id + "-" + kind
		run["integration"] = r.Engines["governed"].Snapshot()
		run["workflowRef"] = "governed"
		run["finishedAt"] = r.stamp()
		run["closure"] = "Confirmed"
		run["result"], run["phase"] = kind, "Succeeded"
		run["reason"] = "Verified"
		run["resolvedSource"] = M{"reference": obj(d["sourceRef"])["version"], "binding": "opaque"}
		status := M{"execution": run, "observedGeneration": x.GetGeneration(), "conditions": []any{M{"type": kind, "status": "True", "reason": "Verified", "observedGeneration": x.GetGeneration(), "lastTransitionTime": r.stamp(), "message": "synthetic"}}}
		x.Object["status"] = status
		must(manager.Status().Update(ctx, x))
	}
	observe("network", "Ready")
	step(2)
	if lookup()["phase"] == "Ready" {
		t.Fatal("ready on partial set")
	}
	observe("database", "Ready")
	step(2)
	st = lookup()
	if st["phase"] != "Ready" {
		t.Fatal(st)
	}
	// Stored API fixtures exercise aggregation and status readback only.
	// The separate Kind test must cause drift in a real target.
	mark := func(id, condition, reason string, stale bool) {
		x := getChild(id)
		st := obj(x.Object["status"])
		run := obj(st["execution"])
		gen := x.GetGeneration()
		if stale {
			gen--
		}
		st["conditions"] = []any{M{"type": condition, "status": "True", "reason": reason, "observedGeneration": gen, "lastTransitionTime": r.stamp(), "message": "fixture"}}
		st["observedGeneration"] = gen
		if condition == "DriftDetected" {
			run["phase"], run["closure"], run["drift"] = "Running", "Active", true
			delete(run, "finishedAt")
		}
		must(r.saveStatus(ctx, x))
		step(2)
	}
	mark("database", "DriftDetected", "ExternalChange", true)
	if lookup()["phase"] != "Partial" {
		t.Fatal("stale child promoted")
	}
	mark("database", "DriftDetected", "ExternalChange", false)
	drift := lookup()
	if drift["phase"] != "DriftDetected" || obj(drift["nextAction"])["actor"] != "Operator" || obj(drift["nextAction"])["childID"] != "database" || num(obj(drift["counts"])["Ready"]) != 1 || num(obj(drift["counts"])["DriftDetected"]) != 1 || obj(obj(getChild("database").Object["status"])["summary"])["drift"] != "Detected" {
		t.Fatal(drift)
	}
	mark("network", "ReconcileBlocked", "ClaimRejected", false)
	if block := lookup(); block["phase"] != "Blocked" || num(obj(block["counts"])["DriftDetected"]) != 1 {
		t.Fatal(block)
	}
	observe("network", "Ready")
	observe("database", "Ready")
	step(2)
	st = lookup()
	if st["phase"] != "Ready" || num(obj(st["counts"])["Ready"]) != 2 || obj(st["counts"])["DriftDetected"] != nil {
		t.Fatal(st)
	}
	td := M{"mode": "Destroy", "parentUID": string(parent.GetUID()), "renderDigest": st["renderDigest"]}
	obj(parent.Object["spec"])["teardown"] = td
	if err := user.Update(ctx, parent.DeepCopy()); !apierrors.IsForbidden(err) {
		t.Fatal("missing destroy grant", err)
	}
	destroyer := impersonate("destroyer", "destroy-operators")
	must(destroyer.Update(ctx, parent))
	if err := operator.Delete(ctx, parent); !apierrors.IsForbidden(err) {
		t.Fatal("delete during teardown", err)
	}
	destroyFlag := func(id string) bool { return yes(obj(obj(getChild(id).Object["spec"])["lifecycle"])["destroy"]) }
	step(3)
	if !destroyFlag("database") || destroyFlag("network") {
		t.Fatal("wrong reverse order", lookup())
	}
	observe("database", "Destroyed")
	step(3)
	if !destroyFlag("network") {
		t.Fatal(lookup())
	}
	observe("network", "Destroyed")
	step(2)
	if lookup()["phase"] != "Destroyed" {
		t.Fatal(lookup())
	}
	must(operator.Delete(ctx, parent))
	step(6)
	if !destroyed(getChild("network")) || !destroyed(getChild("database")) {
		t.Fatal("lost terminal proof")
	}
}
