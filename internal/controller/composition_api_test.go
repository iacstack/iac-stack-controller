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
	for _, name := range []string{"author", "stranger", "operator"} {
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
}
