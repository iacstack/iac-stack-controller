package controller

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	core "k8s.io/api/core/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	meta "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/client-go/rest"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
	"sigs.k8s.io/yaml"
)

func requireVariant(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func variantAPI(t *testing.T) (client.Client, *rest.Config) {
	t.Helper()
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("set KUBEBUILDER_ASSETS to isolated envtest tools")
	}
	local := false
	env := &envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{filepath.Join("..", "..", "config", "crd"), filepath.Join("..", "..", "charts", "iacstack-controller", "optional", "iacstackcomposition.yaml")}, ErrorIfCRDPathMissing: true}
	env.ControlPlane.GetAPIServer().Configure().Set("advertise-address", "127.0.0.1")
	cfg, err := env.Start()
	requireVariant(t, err)
	t.Cleanup(func() {
		if err := env.Stop(); err != nil {
			t.Error(err)
		}
	})
	cfg.QPS = 200
	cfg.Burst = 250
	c, err := client.New(cfg, client.Options{})
	requireVariant(t, err)
	return c, cfg
}

var errBoundary = errors.New("stop at CREATE boundary")

type cutAtCreate struct {
	client.Client
	t        *testing.T
	producer client.ObjectKey
	cut      string
	seen     int
}

func (c *cutAtCreate) Create(ctx context.Context, q client.Object, opts ...client.CreateOption) error {
	p := stackObject()
	requireVariant(c.t, c.Get(ctx, c.producer, p))
	ev := obj(obj(p.Object["status"])["outputContractV2"])
	d := obj(ev["delivery"])
	if !yes(d["started"]) || d["name"] != q.GetName() {
		c.t.Fatal("missing persisted reservation")
	}
	c.seen++
	c.t.Log("before CREATE", d["target"], d["uid"], d["generation"], ev["eventDigest"], d["name"], p.GetResourceVersion())
	if c.seen == 4 && c.cut == "before" {
		return errBoundary
	}
	if err := c.Client.Create(ctx, q, opts...); err != nil {
		return err
	}
	c.t.Log("after CREATE", d["target"], q.GetName(), q.GetUID())
	if c.seen == 4 && c.cut == "after" {
		return errBoundary
	}
	return nil
}

func TestVariantDeliveryAPI(t *testing.T) {
	c, _ := variantAPI(t)
	for _, cut := range []string{"normal", "before", "after"} {
		t.Run(cut, func(t *testing.T) {
			ctx := t.Context()
			r, _ := readOnlyFixture(t)
			p := getStack(t, r)
			ns := "delivery-" + cut
			requireVariant(t, c.Create(ctx, &unstructured.Unstructured{Object: M{"apiVersion": "v1", "kind": "Namespace", "metadata": M{"name": ns}}}))
			st := copyMap(obj(p.Object["status"]))
			p.Object["metadata"] = M{"namespace": ns, "name": p.GetName(), "annotations": M{revision: p.GetAnnotations()[revision]}}
			delete(p.Object, "status")
			requireVariant(t, c.Create(ctx, p))
			run := obj(st["execution"])
			run["reason"] = "Verified"
			base, err := Intent(p)
			requireVariant(t, err)
			run["intent"] = base
			run["intentHash"] = intentDigest(base)
			digest := intentDigest([]any{cut, string(p.GetUID())})
			ev := M{"schema": "iacstack.io/outputs/v2", "producerUID": string(p.GetUID()), "freshness": "Fresh", "comparison": "Changed", "sequence": run["sequence"], "intentHash": run["intentHash"], "workflowUID": run["workflowUID"], "revision": intentDigest(p.GetAnnotations()[revision]), "eventDigest": digest, "entries": []any{M{"key": "a", "change": "Changed"}}, "dispatchPending": true}
			st["outputContractV2"] = ev
			st["outputEvidence"] = M{"version": "v1", "sha256": strings.Repeat("a", 64), "changed": true, "sequence": run["sequence"], "workflowUID": run["workflowUID"]}
			p.Object["status"] = st
			requireVariant(t, c.Status().Update(ctx, p))
			boundary := &cutAtCreate{Client: c, t: t, producer: client.ObjectKeyFromObject(p), cut: cut}
			attach := func(r *Reconciler) {
				r.StackNamespace = ns
				r.Client = boundary
				r.Reader = c
				r.Platform.OutputContracts.Enabled = true
				r.Platform.OutputContracts.CheckerImages = []string{r.Checks[r.DefaultWorkflow].Image}
			}
			attach(r)
			targets := map[string]string{}
			for i := 0; i < 9; i++ {
				o := stackObject()
				o.SetNamespace(ns)
				o.SetName(fmt.Sprintf("consumer-%d", i))
				spec := copyMap(obj(p.Object["spec"]))
				spec["dependsOn"] = []any{M{"name": p.GetName(), "checkOnOutputChange": true, "checkOutputKeys": []any{"a"}}}
				o.Object["spec"] = spec
				requireVariant(t, c.Create(ctx, o))
				targets[o.GetName()] = string(o.GetUID())
			}
			stopped := false
			for i := 0; i < 32; i++ {
				p = getStack(t, r)
				ev = obj(obj(p.Object["status"])["outputContractV2"])
				if !yes(ev["dispatchPending"]) {
					break
				}
				err := r.distribute(ctx, p, ev)
				if errors.Is(err, errBoundary) {
					if stopped {
						t.Fatal("repeated boundary")
					}
					stopped = true
					r, _ = readOnlyFixture(t)
					attach(r)
					p = getStack(t, r)
					d := obj(obj(obj(p.Object["status"])["outputContractV2"])["delivery"])
					q := checkObject()
					e := c.Get(ctx, client.ObjectKey{Namespace: ns, Name: str(d["name"])}, q)
					t.Log("new reconciler", cut, d["target"], d["uid"], d["generation"], digest, d["started"], q.GetUID(), apierrors.IsNotFound(e))
					if !yes(d["started"]) || d["target"] != "consumer-3" || cut == "before" && !apierrors.IsNotFound(e) || cut == "after" && (e != nil || q.GetUID() == "" || obj(q.Object["status"])["deliveryUID"] != nil) {
						t.Fatal("wrong cut")
					}
					continue
				}
				requireVariant(t, err)
				requireVariant(t, c.Status().Update(ctx, p))
			}
			if yes(ev["dispatchPending"]) || boundary.seen != 9 || stopped != (cut != "normal") {
				t.Fatal("dispatch did not settle", boundary.seen, ev)
			}
			if cut == "before" {
				if ev["dispatchReason"] != "DeliveryUnknown" {
					t.Fatal(ev)
				}
				delete(targets, "consumer-3")
			} else if ev["dispatchReason"] != nil {
				t.Fatal(ev)
			}
			// Duplicate notifications must traverse the real dispatchPending guard.
			for i := 0; i < 12; i++ {
				current := getStack(t, r)
				st := obj(current.Object["status"])
				alias := r.DefaultWorkflow
				_, _, err := r.reconcileCheckState(ctx, current, st, obj(st["execution"]), base, alias, r.Engines[alias], nil, nil)
				requireVariant(t, err)
				if got := obj(st["outputContractV2"]); got["eventDigest"] != digest || yes(got["dispatchPending"]) || got["dispatchReason"] != ev["dispatchReason"] {
					t.Fatal("event changed")
				}
			}
			checks := &unstructured.UnstructuredList{}
			checks.SetGroupVersionKind(checkObject().GroupVersionKind().GroupVersion().WithKind("IaCStackCheckRequestList"))
			requireVariant(t, c.List(ctx, checks, client.InNamespace(ns)))
			t.Log("verified", cut, len(checks.Items), "of 9", ev["dispatchReason"])
			if boundary.seen != 9 || len(checks.Items) != len(targets) {
				t.Fatal("duplicate or missing CREATE")
			}
			for _, q := range checks.Items {
				spec := obj(q.Object["spec"])
				ref := obj(spec["stackRef"])
				up := obj(spec["upstream"])
				if targets[str(ref["name"])] != ref["uid"] || ref["generation"] != int64(1) || up["sha256"] != digest || up["version"] != "v2" || obj(q.Object["status"])["deliveryUID"] != string(q.GetUID()) {
					t.Fatal("invalid delivery", q.GetName())
				}
				delete(targets, str(ref["name"]))
			}
			if len(targets) > 0 {
				t.Fatal("missing target")
			}
		})
	}
}

func TestVariantExpiryAndQueue(t *testing.T) {
	r, now := readOnlyFixture(t)
	ctx := t.Context()
	r.Platform.History.Enabled = true
	tick(t, r, 2)
	stack := getStack(t, r)
	caps := obj(obj(stack.Object["status"])["capabilities"])
	spec := checkSpec(stack, caps, nil)
	var qs []*unstructured.Unstructured
	for i := 0; i < 17; i++ {
		q := checkObject()
		q.SetName(fmt.Sprintf("inspect-%02d", i))
		q.SetNamespace(r.StackNamespace)
		ts := q.GetCreationTimestamp()
		ts.Time = *now
		q.SetCreationTimestamp(ts)
		q.Object["spec"] = copyMap(spec)
		requireVariant(t, r.Create(ctx, q))
		qs = append(qs, q)
	}
	for i, q := range qs {
		pos, err := r.checkQueue(ctx, stack, q)
		requireVariant(t, err)
		if pos != i {
			t.Fatal(i, pos)
		}
	}
	observe := func(i int, want string) {
		q := qs[i]
		key := client.ObjectKeyFromObject(q)
		_, err := (checkReconciler{r}).Reconcile(ctx, ctrl.Request{NamespacedName: key})
		requireVariant(t, err)
		requireVariant(t, r.Get(ctx, key, q))
		st := obj(q.Object["status"])
		t.Log(i, st["phase"], st["reason"], r.stamp())
		if st["reason"] != want || st["workflowUID"] != nil || st["acceptedAt"] != nil {
			t.Fatal(st)
		}
	}
	observe(16, "QueueFull")
	*now = now.Add(24*time.Hour - time.Second)
	observe(15, "Queued")
	*now = now.Add(time.Second)
	observe(15, "Expired")
	if !equal(getRun(t, r), obj(obj(stack.Object["status"])["execution"])) {
		t.Fatal("changed execution")
	}
}

func TestVariantHistoryClock(t *testing.T) {
	r, _ := fixture(t)
	now := fixed
	r.Now = func() time.Time { return now }
	r.Platform.History.Enabled = true
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("original")
	requireVariant(t, r.Update(t.Context(), w))
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 4)
	window := func() M { return obj(obj(getStack(t, r).Object["status"])["executionHistory"]) }
	items := arr(window()["items"])
	if len(items) != 1 {
		t.Fatal("expected one receipt")
	}
	expires, e := time.Parse(time.RFC3339Nano, str(obj(items[0])["expiresAt"]))
	requireVariant(t, e)
	now = expires.Add(-time.Second)
	res := tick(t, r, 1)
	if res.RequeueAfter <= 0 || res.RequeueAfter > time.Second || len(arr(window()["items"])) != 1 {
		t.Fatal("missed earliest deadline", res)
	}
	now = now.Add(res.RequeueAfter)
	tick(t, r, 1)
	if len(arr(window()["items"])) != 0 || num(window()["evictedThrough"]) != 1 {
		t.Fatal("receipt retained")
	}
	t.Log("expires", expires, "removed from persisted status", now)
	now = expires.Add(5 * time.Minute)
	tick(t, r, 3)
	if len(arr(window()["items"])) != 0 || getRun(t, r)["workflowUID"] != "original" {
		t.Fatal("expired receipt or execution replayed")
	}
}

func TestVariantCommittedChild(t *testing.T) {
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
	admin, cfg := variantAPI(t)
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
	for _, name := range []string{"author"} {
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

	must(os.WriteFile(path, read("template.json"), 0600))
	time.Sleep(2 * time.Second)
	if !r.protected(ctx, nil) {
		t.Fatal("policy not active")
	}
	parent := CompositionObject()
	must(json.Unmarshal(read("request.json"), parent))
	obj(parent.Object["spec"])["suspend"] = true
	must(user.Create(ctx, parent))
	req := ctrl.Request{NamespacedName: client.ObjectKeyFromObject(parent)}
	lookup := func() M {
		must(admin.Get(ctx, req.NamespacedName, parent))
		return obj(parent.Object["status"])
	}
	probe := &childInterrupt{Client: manager}
	r.Client = probe
	step := func() error { _, err := (compositionController{r}).Reconcile(ctx, req); return err }
	for range 2 {
		must(step())
	}
	if lookup()["reason"] != "Reserved" || probe.writes != 0 {
		t.Fatal("missing reservation", lookup()["reason"], probe.writes)
	}
	if err := step(); !errors.Is(err, errBoundary) {
		t.Fatal("lost acknowledgement not reproduced", err)
	}
	key := client.ObjectKey{Namespace: "payments", Name: childName(parent, "database")}
	child := stackObject()
	must(admin.Get(ctx, key, child))
	if !yes(obj(child.Object["spec"])["suspend"]) || probe.writes != 1 || rowsByID(lookup())["database"]["uid"] != nil {
		t.Fatal("wrong boundary")
	}
	t.Log("after CREATE before readback", parent.GetUID(), child.GetUID(), child.GetGeneration(), probe.writes)
	for range 6 {
		must(step())
	}
	observed := lookup()
	if observed["phase"] != "Suspended" || rowsByID(observed)["database"]["uid"] != string(child.GetUID()) || probe.writes != 1 {
		t.Fatal("replayed child", probe.writes, observed["reason"])
	}
	// The real admission policy prevents deleting the owned child. Inject a mismatched
	// UID into the reader after a real GET and verify that no write is attempted.
	probe.replaced = key
	r.Reader = probe
	for range 3 {
		must(step())
	}
	if lookup()["reason"] != "OwnershipConflict" || probe.writes != 1 {
		t.Fatal("adopted another UID")
	}
	t.Log("replacement refused", lookup()["reason"], probe.writes)
	r.Reader = manager
	before := child.GetResourceVersion()
	must(admin.Get(ctx, key, child))
	if child.GetResourceVersion() != before {
		t.Fatal("unexpected child write")
	}
	for _, n := range []int{32, 33} {
		x := CompositionObject()
		must(json.Unmarshal(read("request.json"), x))
		x.SetName(fmt.Sprintf("params-%d", n))
		params := M{}
		for i := 0; i < n; i++ {
			params[fmt.Sprintf("p%d", i)] = int64(i)
		}
		obj(x.Object["spec"])["parameters"] = params
		err := user.Create(ctx, x)
		if n == 33 && !apierrors.IsInvalid(err) {
			t.Fatal("invalid parameter count not rejected", err)
		}
		if n == 32 {
			must(err)
			k := client.ObjectKeyFromObject(x)
			for range 3 {
				_, e := (compositionController{r}).Reconcile(ctx, ctrl.Request{NamespacedName: k})
				must(e)
			}
			must(admin.Get(ctx, k, x))
			if obj(x.Object["status"])["reason"] != "InvalidParameters" {
				t.Fatal("unknown keys admitted")
			}
		}
		t.Log(n, "parameters", "child CREATE count", probe.writes)
	}
	if probe.writes != 1 {
		t.Fatal("unexpected extra child")
	}
}

type childInterrupt struct {
	client.Client
	writes   int
	replaced client.ObjectKey
}

func (c *childInterrupt) Create(ctx context.Context, o client.Object, opts ...client.CreateOption) error {
	options := (&client.CreateOptions{}).ApplyOptions(opts)
	if o.GetObjectKind().GroupVersionKind().Kind != "IaCStack" || len(options.DryRun) > 0 {
		return c.Client.Create(ctx, o, opts...)
	}
	c.writes++
	if err := c.Client.Create(ctx, o.DeepCopyObject().(client.Object), opts...); err != nil {
		return err
	}
	return errBoundary
}
func (c *childInterrupt) Get(ctx context.Context, k client.ObjectKey, o client.Object, opts ...client.GetOption) error {
	err := c.Client.Get(ctx, k, o, opts...)
	if err == nil && k == c.replaced && o.GetObjectKind().GroupVersionKind().Kind == "IaCStack" {
		o.SetUID(types.UID("different-uid"))
	}
	return err
}

func TestVariantStatusCapacity(t *testing.T) {
	c, _ := variantAPI(t)
	ctx := t.Context()
	r, o := fixture(t)
	r.Client, r.Reader = c, c
	r.Platform.History.Enabled = true
	o.SetUID("")
	o.SetResourceVersion("")
	o.SetNamespace("default")
	o.SetGeneration(0)
	requireVariant(t, c.Create(ctx, o))
	key := client.ObjectKeyFromObject(o)
	live := func() *unstructured.Unstructured { v := stackObject(); requireVariant(t, c.Get(ctx, key, v)); return v }
	prepare := func(x *unstructured.Unstructured) {
		st := M{}
		x.Object["status"] = st
		run := M{"sequence": int64(1), "workflowUID": "native", "closure": "Unknown", "reason": "OutcomeUncertain", "observationEndedAt": r.stamp(), "intent": M{"inputs": M{"secret": "COVERAGE_CANARY"}}}
		r.recordReceipt(x, st, run, false)
	}
	x, y := live(), live()
	prepare(x)
	prepare(y)
	results := make(chan error, 2)
	for _, src := range []*unstructured.Unstructured{x, y} {
		go func(o *unstructured.Unstructured) { results <- r.saveStatus(ctx, o) }(src)
	}
	a, b := <-results, <-results
	if !(a == nil && apierrors.IsConflict(b) || b == nil && apierrors.IsConflict(a)) {
		t.Fatal("expected one CAS winner", a, b)
	}
	current := live()
	st := obj(current.Object["status"])
	h := obj(st["executionHistory"])
	if len(arr(h["items"])) != 1 || strings.Contains(canonical(h), "COVERAGE_CANARY") || obj(arr(h["items"])[0])["finishedAt"] != nil {
		t.Fatal("bad receipt")
	}
	t.Log("CAS single winner", intentDigest(h))
	// Persist an object just below the standard etcd limit, then add bounded
	// receipts generated by recordReceipt. Only the large opaque payload is synthetic.
	st["execution"] = M{"sequence": int64(1), "closure": "Unknown", "padding": strings.Repeat("x", 1540000)}
	requireVariant(t, r.saveStatus(ctx, current))
	current = live()
	t.Log("persisted base", len(canonical(current.Object)), current.GetResourceVersion())
	st = obj(current.Object["status"])
	r.Platform.History.MaxEntries = 32
	for i := int64(2); i <= 33; i++ {
		run := M{"sequence": i, "workflowUID": fmt.Sprintf("native-%d", i), "workflow": strings.Repeat("x", 63), "intentHash": strings.Repeat("a", 64), "trigger": "GitOps", "intent": M{"operation": "apply", "generation": i}, "closure": "Confirmed", "reason": "Verified", "result": "Ready", "startedAt": r.stamp(), "finishedAt": r.stamp(), "resolvedSource": M{"reference": strings.Repeat("b", 40)}, "composition": M{"uid": "fixture", "name": "payments", "childID": "database", "templateCommit": strings.Repeat("c", 40), "templateDigest": "sha256:" + strings.Repeat("a", 64), "renderDigest": strings.Repeat("a", 64)}}
		r.recordReceipt(current, st, run, false)
	}
	h = obj(st["executionHistory"])
	if len(canonical(h)) > maxHistoryBytes {
		t.Fatal("history exceeded limit")
	}
	t.Log("before status write", len(canonical(current.Object)), len(canonical(h)), len(arr(h["items"])))
	if err := r.saveStatus(ctx, current); err != nil {
		snapshot := live()
		t.Log("retained prior version", snapshot.GetResourceVersion() == current.GetResourceVersion(), "classified 413", apierrors.IsRequestEntityTooLargeError(err))
		if e, ok := err.(apierrors.APIStatus); ok {
			t.Log("API status", e.Status().Code, e.Status().Reason)
		}
		t.Fatal(err)
	}
	after := obj(live().Object["status"])
	reduced := obj(after["executionHistory"])
	if !yes(reduced["partial"]) || reduced["reason"] != "HistoryGap" || obj(after["execution"])["closure"] != "Unknown" {
		t.Fatal("no explicit coverage gap", reduced["reason"])
	}
	t.Log("after status write", len(canonical(after)), reduced["reason"])
}

func TestVariantOutputBoundaries(t *testing.T) {
	r, p := fixture(t)
	r.Platform.OutputContracts.Enabled = true
	spec := obj(p.Object["spec"])
	spec["outputs"] = []any{"db", "zones"}
	dep := p.DeepCopy()
	dep.SetName("dependent")
	dep.SetUID("different")
	obj(dep.Object["spec"])["dependsOn"] = []any{M{"name": p.GetName(), "checkOnOutputChange": true, "checkOutputKeys": []any{"zones"}}}
	definition, err := Intent(p)
	requireVariant(t, err)
	attempt := execution(definition, M{}, "GitOps", 0)
	attempt["workflowUID"], attempt["workflowRef"], attempt["reason"], attempt["closure"], attempt["finishedAt"] = "native", r.DefaultWorkflow, "Verified", "Confirmed", r.stamp()
	attempt["definitionDigest"] = ex.DefinitionDigest(p)
	st := M{"execution": attempt, "conditions": []any{M{"type": "Ready", "status": "True", "observedGeneration": int64(1)}}}
	p.Object["status"] = st
	w := &ex.Run{UID: "native", Resolution: &ex.Resolution{Binding: "local", Reference: "local"}, Result: &ex.Result{Outcome: ex.Verified}}
	emit := func(seq int64, body, reason string) {
		t.Helper()
		receipt, err := ex.DecodeSelectedOutputValues([]string{"db", "zones"}, []byte(body))
		requireVariant(t, err)
		w.Result.OutputValues = receipt
		attempt["sequence"], attempt["reason"] = seq, reason
		values := M{}
		recordPublicOutputs(p, attempt, w, values, "Ready", reason, true, r.stamp())
		r.recordContract(p, attempt, values, w, "Ready", reason)
		for k, v := range values {
			st[k] = v
		}
		projectContract(p, st)
	}
	for _, body := range []string{`{"db":null,"zones":[]}`, `{"db":1,"zones":[null]}`, `{"db":1}`} {
		if _, err := ex.DecodeSelectedOutputValues([]string{"db", "zones"}, []byte(body)); err == nil {
			t.Fatal("invalid collection accepted")
		}
	}
	emit(1, `{"db":{"a":1,"b":true},"zones":["a","b"]}`, "Verified")
	emit(2, `{"db":{"b":true,"a":1},"zones":["a","b"]}`, "Verified")
	if obj(st["outputContractV2"])["comparison"] != "Unchanged" {
		t.Fatal("map ordering")
	}
	emit(3, `{"db":{"b":true,"a":1},"zones":["b","a"]}`, "Verified")
	row, selected := evaluateEdge(p, dep, true)
	if row["assessment"] != "Affected" || selected["version"] != "v2" {
		t.Fatal(row)
	}
	t.Log("list order", row["assessment"], selected["version"], selected["sha256"])
	profile := CheckProfile{Image: "unlisted"}
	if r.selectedEvent(p, dep, profile) != nil {
		t.Fatal("fabricated fallback")
	}
	st["outputEvidence"] = M{"version": "v1", "changed": true, "sequence": int64(3), "workflowUID": "native", "sha256": strings.Repeat("f", 64)}
	if r.selectedEvent(p, dep, profile)["version"] != "v1" {
		t.Fatal("missing v1 fallback")
	}
	r.Platform.OutputContracts.Enabled = false
	if r.selectedEvent(p, dep, profile)["version"] != "v1" {
		t.Fatal("v1 isolation")
	}
	r.Platform.OutputContracts.Enabled = true
	obj(st["outputEvidence"])["sequence"] = int64(2)
	if r.selectedEvent(p, dep, profile) != nil {
		t.Fatal("stale v1 fallback")
	}
	emit(4, `{"db":1,"zones":["b","a"]}`, "NoChanges")
	row, selected = evaluateEdge(p, dep, true)
	if selected != nil || row["assessment"] != "Stale" {
		t.Fatal("NoChanges dispatched", row)
	}
	t.Log("NoChanges", row["assessment"])
	attempt["sequence"], attempt["reason"] = int64(5), "Verified"
	w.Result.OutputValues = &ex.OutputValues{Version: "v1", State: ex.OutputValuesUnavailable}
	values := M{}
	recordPublicOutputs(p, attempt, w, values, "Ready", "Verified", true, r.stamp())
	r.recordContract(p, attempt, values, w, "Ready", "Verified")
	if obj(values["outputContractV2"])["freshness"] != "Unavailable" || values["outputs"] != nil {
		t.Fatal("lost collection was treated as fresh")
	}
	spec["outputs"] = []any{"db"}
	projectPublicOutputs(p, st)
	projectContract(p, st)
	if _, exists := obj(st["outputs"])["zones"]; exists || st["outputContractV2"] != nil {
		t.Fatal("withdrawn value retained")
	}
	t.Log("missing, null, type isolation, stale fallback, collection gap, key withdrawal")
}

// This probe distinguishes validation of a declaration from validation of an
// executable request. The Kind web scenario separately requires full convergence.
func TestVariantDeclaredReference(t *testing.T) {
	r, child, _ := setupInputRefConsumer(t, true)
	declared, err := Intent(child)
	requireVariant(t, err)
	trial := func(intent M) (error, error) {
		attempt := execution(intent, M{}, "GitOps", 0)
		attempt["integration"], attempt["workflowRef"] = r.Engines[r.DefaultWorkflow].Snapshot(), r.DefaultWorkflow
		raw, e := json.Marshal(M{"workflow": attempt["workflow"], "intentHash": attempt["intentHash"], "intent": attempt["intent"]})
		requireVariant(t, e)
		_, decoderErr := ex.DecodeRequest(raw, "")
		_, reservationErr := reservationRequest(child, attempt)
		return decoderErr, reservationErr
	}
	control := copyMap(declared)
	delete(control, "inputRefs")
	decoder, reservation := trial(control)
	requireVariant(t, decoder)
	requireVariant(t, reservation)
	t.Log("literal control accepted")
	decoder, reservation = trial(declared)
	t.Log("declaration", decoder, reservation)
	if decoder == nil || decoder.Error() != "incomplete input reference snapshot" || reservation == nil || envelopeReason(reservation) != "InvalidIntent" {
		t.Fatal("unexpected declaration probe")
	}
	tick(t, r, 2)
	effective := obj(getRun(t, r)["intent"])
	if obj(effective["inputs"])["vpc"] != "vpc-example" || len(obj(effective["inputRefProvenance"])) != 1 {
		t.Fatal("expected a materialized dependency")
	}
	decoder, reservation = trial(effective)
	requireVariant(t, decoder)
	requireVariant(t, reservation)
	t.Log("materialized reference with provenance accepted")
}
