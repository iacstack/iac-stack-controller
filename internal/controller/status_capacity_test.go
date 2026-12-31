package controller

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"strings"
	"testing"

	apierrors "k8s.io/apimachinery/pkg/api/errors"
	meta "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func fillJSON(t *testing.T, root, container M, target int) {
	t.Helper()
	container["padding"] = "á<&"
	container["padding"] = str(container["padding"]) + strings.Repeat("x", target-len(canonical(root)))
	if len(canonical(root)) != target {
		t.Fatal("bad test size")
	}
}

func TestCapacityBoundaries(t *testing.T) {
	for _, reserve := range []bool{false, true} {
		margin := 0
		if reserve {
			margin = 128 << 10
		}
		for _, which := range []string{"status", "object", "composition", "contract", "impact"} {
			for _, offset := range []int{-1, 0, 1} {
				o := stackObject()
				s := M{"execution": M{"sequence": int64(2), "closure": "Unknown"}}
				o.Object["status"] = s
				var expect string
				switch which {
				case "status":
					fillJSON(t, s, obj(s["execution"]), (512<<10)-margin+offset)
					expect = "StatusBudgetExceeded"
				case "object":
					o.SetManagedFields([]meta.ManagedFieldsEntry{{Manager: "operator", Operation: "Apply", APIVersion: "iacstack.io/v1alpha1"}})
					o.SetAnnotations(map[string]string{"example.com/note": "β<&"})
					o.Object["spec"] = M{}
					fillJSON(t, o.Object, obj(o.Object["spec"]), (1<<20)-margin+offset)
					expect = "ObjectBudgetExceeded"
				case "composition":
					o = CompositionObject()
					o.Object["status"] = s
					fillJSON(t, s, s, (32<<10)+offset)
					expect = "CompositionStatusTooLarge"
				case "contract":
					v := M{"delivery": M{"started": true, "target": "consumer"}}
					s["outputContractV2"] = v
					fillJSON(t, v, v, (16<<10)+offset)
					expect = "OutputContractTooLarge"
				case "impact":
					v := M{"partial": true}
					s["dependencyImpactV2"] = v
					fillJSON(t, v, v, (16<<10)+offset)
					expect = "ImpactTooLarge"
				}
				if offset <= 0 {
					expect = ""
				}
				if got := capacity(o, reserve); got != expect {
					t.Fatal(which, reserve, offset, got, expect)
				}
				t.Log(which, "margin", margin, "offset", offset, "status", len(canonical(s)), "object", len(canonical(o.Object)), expect)
			}
		}
	}
}

func TestVariantStatusCapacity(t *testing.T) {
	c, _ := variantAPI(t)
	ctx := t.Context()
	r, o := fixture(t)
	r.Client, r.Reader = c, c
	r.Platform.OutputContracts.Enabled = true
	o.SetUID("")
	o.SetResourceVersion("")
	o.SetNamespace("default")
	o.SetGeneration(0)
	requireVariant(t, c.Create(ctx, o))
	key := client.ObjectKeyFromObject(o)
	live := func() *unstructured.Unstructured { v := stackObject(); requireVariant(t, c.Get(ctx, key, v)); return v }
	first, other := live(), live()
	for i, x := range []*unstructured.Unstructured{first, other} {
		s := M{"execution": M{"sequence": int64(1), "workflowUID": []string{"native-a", "native-b"}[i], "closure": "Active"}}
		x.Object["status"] = s
		fillJSON(t, s, obj(s["execution"]), 384<<10)
	}
	results := make(chan error, 2)
	for _, x := range []*unstructured.Unstructured{first, other} {
		go func() { results <- r.writeStatus(ctx, x, true, nil) }()
	}
	a, b := <-results, <-results
	if !(a == nil && apierrors.IsConflict(b) || b == nil && apierrors.IsConflict(a)) {
		t.Fatal("expected one CAS winner", a, b)
	}
	current := live()
	rev := current.GetResourceVersion()
	s := obj(current.Object["status"])
	run := obj(s["execution"])
	t.Log("single CAS winner 409", current.GetUID(), rev, run["workflowUID"], len(canonical(s)))
	run["additional"] = "x"
	if err := r.writeStatus(ctx, current, true, nil); err == nil || live().GetResourceVersion() != rev {
		t.Fatal("reservation spent closure headroom")
	}
	run["closure"], run["reason"], run["observationEndedAt"] = "Unknown", "OutcomeUncertain", r.stamp()
	s["check"] = M{"phase": "Reserved", "uid": "pinned"}
	s["outputEvidence"] = M{"delivery": M{"started": true, "target": "consumer"}}
	s["outputContractV2"] = M{"delivery": M{"started": true, "target": "consumer"}}
	names := []string{}
	values := M{}
	collection := M{}
	for i := 0; i < 8; i++ {
		key := fmt.Sprintf("k%d", i)
		names = append(names, key)
		values[key] = strings.Repeat("x", 248)
		if i == 7 {
			values[key] = strings.Repeat("x", 247)
		}
		collection[key] = M{"sensitive": false, "value": values[key]}
	}
	raw, err := json.Marshal(collection)
	requireVariant(t, err)
	receipt, err := ex.DecodeTerraformOutputSelection(names, raw)
	requireVariant(t, err)
	requireVariant(t, api.ValidateOutputValues(names, receipt.Values))
	if len(canonical(receipt.Values)) != 2048 || !equal(values, receipt.Values) {
		t.Fatal("truncated output")
	}
	s["outputs"] = receipt.Values
	s["outputPublication"] = M{"state": "Stale", "uid": string(current.GetUID()), "sha256": intentDigest(receipt.Values)}
	t.Log("unavailable for consumption while Unknown", "public", len(canonical(receipt.Values)), "envelope", len(canonical(receipt)), "raw", len(raw))
	s["claim"] = M{"workflow": "attempt", "workflowUID": run["workflowUID"], "uid": "claim", "intentHash": strings.Repeat("a", 64), "authorization": "synthetic"}
	fillJSON(t, s, run, 512<<10)
	t.Log("synthetic padding", len(str(run["padding"])), "control without padding", len(canonical(s))-len(str(run["padding"])), "margin used", len(canonical(s))-(384<<10))
	before := intentDigest(s)
	s["dependencyImpactV2"] = M{"partial": true}
	requireVariant(t, r.saveStatus(ctx, current))
	after := live()
	read := obj(after.Object["status"])
	if after.GetUID() != o.GetUID() || after.GetResourceVersion() == rev || before != intentDigest(read) || read["executionHistory"] != nil || obj(read["execution"])["finishedAt"] != nil {
		t.Fatal("lost or fabricated closure/control", len(canonical(read)))
	}
	t.Log("closure after dropping optional impact", after.GetUID(), after.GetResourceVersion(), len(canonical(read)), len(canonical(after.Object)), before)
	obj(read["execution"])["extra"] = "x"
	if err := r.saveStatus(ctx, after); err == nil || live().GetResourceVersion() != after.GetResourceVersion() {
		t.Fatal("unbounded closure")
	}
	// Characterize the real server's rejection independently. The guarded
	// controller refuses this candidate before the transport reaches etcd.
	fillJSON(t, read, obj(read["execution"]), 1586000)
	err = c.Status().Update(ctx, after)
	if !storageLimit(err) || live().GetResourceVersion() != after.GetResourceVersion() {
		t.Fatal("unexpected storage response", err)
	}
	var status apierrors.APIStatus
	if !errors.As(err, &status) {
		t.Fatal(err)
	}
	t.Log("server rejection", status.Status().Code, len(canonical(read)), after.GetResourceVersion())
	if err := r.saveStatus(ctx, after); err == nil || live().GetResourceVersion() != after.GetResourceVersion() {
		t.Fatal("guard bypassed")
	}
}

type writeProbe struct {
	client.Reader
	client.SubResourceWriter
	failure            error
	committed, replace bool
	writes, reads      int
}

func (p *writeProbe) Update(ctx context.Context, o client.Object, opts ...client.SubResourceUpdateOption) error {
	p.writes++
	if p.writes == 1 {
		if p.committed {
			if err := p.SubResourceWriter.Update(ctx, o, opts...); err != nil {
				return err
			}
		}
		return p.failure
	}
	return p.SubResourceWriter.Update(ctx, o, opts...)
}
func (p *writeProbe) Get(ctx context.Context, k client.ObjectKey, o client.Object, opts ...client.GetOption) error {
	p.reads++
	err := p.Reader.Get(ctx, k, o, opts...)
	if p.replace {
		o.SetUID("other")
	}
	return err
}

type probedClient struct {
	client.Client
	probe *writeProbe
}

func (p probedClient) Status() client.SubResourceWriter { return p.probe }

func TestStatusReadback(t *testing.T) {
	tooBig := apierrors.NewRequestEntityTooLargeError("too large")
	for _, tc := range []struct {
		name                        string
		err                         error
		committed, replace, reduced bool
	}{
		{"413", tooBig, false, false, true},
		{"500-etcd", apierrors.NewInternalError(errors.New("etcdserver: request is too large")), false, false, true},
		{"500-generic", apierrors.NewInternalError(errors.New("unavailable")), false, false, false},
		{"409", apierrors.NewConflict(schema.GroupResource{Resource: "iacstacks"}, name, errors.New("changed")), false, false, false},
		{"timeout", context.DeadlineExceeded, false, false, false},
		{"response-lost", context.DeadlineExceeded, true, false, false},
		{"new-owner", tooBig, false, true, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r, _ := fixture(t)
			r.Platform.OutputContracts.Enabled = true
			o := getStack(t, r)
			p := &writeProbe{Reader: r.Client, SubResourceWriter: r.Client.Status(), failure: tc.err, committed: tc.committed, replace: tc.replace}
			r.Client = probedClient{r.Client, p}
			r.Reader = p
			s := M{"execution": M{"sequence": int64(2), "closure": "Unknown"}, "check": M{"uid": "request"}, "dependencyImpactV2": M{"items": []any{"optional"}}, "outputEvidence": M{"delivery": M{"started": true}}}
			o.Object["status"] = s
			err := r.saveStatus(t.Context(), o)
			if p.reads != 1 || (err == nil) != tc.reduced || (p.writes == 2) != tc.reduced || errors.Is(err, errObserve) != tc.committed {
				t.Fatal(err, p.reads, p.writes)
			}
			live := obj(getStack(t, r).Object["status"])
			if tc.reduced {
				delete(s, "dependencyImpactV2")
			}
			if (tc.reduced || tc.committed) && !equal(live, s) || !tc.reduced && !tc.committed && len(live) > 0 {
				t.Fatal("incorrect readback")
			}
			t.Log("status writes", p.writes, "reads", p.reads, "committed before response", tc.committed)
		})
	}
}

func TestPublicOutputEnvelopeAndProjection(t *testing.T) {
	names := []string{}
	values := M{}
	raw := M{}
	for i := 0; i < 8; i++ {
		key := fmt.Sprintf("k%d", i)
		names = append(names, key)
		values[key] = strings.Repeat("a", 248)
		if i == 7 {
			values[key] = strings.Repeat("a", 247)
		}
		raw[key] = M{"sensitive": false, "value": values[key]}
	}
	receipt, err := ex.DecodeTerraformOutputSelection(names, []byte(canonical(raw)))
	requireVariant(t, err)
	requireVariant(t, api.ValidateOutputValues(names, receipt.Values))
	if len(canonical(receipt.Values)) != 2048 || !equal(receipt.Values, values) {
		t.Fatal("integrity")
	}
	result := ex.Result{Identity: ex.Identity{Workflow: "wf-1", IntentHash: strings.Repeat("a", 64)}, Outcome: ex.Verified, OutputValues: receipt}
	wire, err := json.Marshal(result)
	requireVariant(t, err)
	for _, size := range []int{4095, 4096, 4097} {
		var decoded ex.Result
		message := string(wire) + strings.Repeat(" ", size-len(wire))
		ok := ex.DecodeOutput(message, &decoded)
		if ok != (size <= 4096) {
			t.Fatal(size, ok)
		}
		if ok && (decoded.Identity != result.Identity || decoded.Outcome != ex.Verified || ex.ValidateOutputValuesReceipt(names, decoded.OutputValues) != nil || !equal(decoded.OutputValues.Values, values)) {
			t.Fatal("lost values")
		}
		t.Log("execution result with public map", len(canonical(values)), "compact", len(wire), "transport", size, "accepted", ok)
	}
	for _, depth := range []int{8, 9} {
		var v any = true
		for i := 1; i < depth; i++ {
			v = []any{v}
		}
		err := api.ValidateOutputValues([]string{"k"}, M{"k": v})
		if (err == nil) != (depth == 8) {
			t.Fatal(depth, err)
		}
		t.Log("depth", depth, "accepted", err == nil)
	}
	for _, size := range []int{256, 257} {
		err := api.ValidateOutputValues([]string{"k"}, M{"k": strings.Repeat("á", size)})
		if (err == nil) != (size == 256) {
			t.Fatal(size, err)
		}
		t.Log("runes", size, "accepted", err == nil)
	}
	if api.ValidateOutputNames(nil) != nil || api.ValidateOutputNames([]string{"key", "key"}) == nil {
		t.Fatal("declaration")
	}
	r, o := fixture(t)
	r.Platform.OutputContracts.Enabled = true
	entries := []any{}
	values = M{}
	names = nil
	for i := 0; i < 32; i++ {
		key := fmt.Sprintf("k%02d%s", i, strings.Repeat("a", 53))
		names = append(names, key)
		entries = append(entries, key)
		values[key] = int64(0)
	}
	requireVariant(t, api.ValidateOutputValues(names, values))
	obj(o.Object["spec"])["outputs"] = entries
	d, err := Intent(o)
	requireVariant(t, err)
	run := execution(d, M{}, "GitOps", 0)
	run["workflowUID"], run["workflowRef"], run["reason"], run["closure"] = "native", r.DefaultWorkflow, "Verified", "Confirmed"
	w := &ex.Run{UID: "native", Resolution: &ex.Resolution{Binding: "stable", Reference: "rev"}}
	pub := M{"state": "Fresh", "uid": string(o.GetUID()), "generation": int64(1), "sequence": run["sequence"], "workflowUID": w.UID, "intentHash": run["intentHash"], "revision": o.GetAnnotations()[revision]}
	s := M{"execution": run, "outputPublication": pub, "outputs": values}
	r.recordContract(o, run, s, w, "Ready", "Verified")
	o.Object["status"] = s
	contract := obj(s["outputContractV2"])
	if len(arr(contract["entries"])) != 32 || contract["freshness"] != "Fresh" || capacity(o, true) != "" {
		t.Fatal("legal 32-key case did not fit")
	}
	t.Log("32 legal names", "selected bytes", len(canonical(values)), "producer", len(canonical(contract)), "status", len(canonical(s)), "object", len(canonical(o.Object)))
}
