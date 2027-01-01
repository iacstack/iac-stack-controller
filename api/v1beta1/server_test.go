package v1beta1_test

import (
	"context"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/client-go/discovery"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

// TestServedAPI starts a disposable API server and etcd, never an existing cluster.
func TestServedAPI(t *testing.T) {
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("requires local envtest assets")
	}
	local := false
	env := &envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{filepath.Join("..", "..", "config", "crd"), filepath.Join("..", "..", "config", "optional")}, ErrorIfCRDPathMissing: true}
	cfg, err := env.Start()
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := env.Stop(); err != nil {
			t.Error(err)
		}
	}()
	c, err := client.New(cfg, client.Options{})
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	d, err := discovery.NewDiscoveryClientForConfig(cfg)
	if err != nil {
		t.Fatal(err)
	}
	groups, err := d.ServerGroups()
	if err != nil {
		t.Fatal(err)
	}
	preferred := ""
	for _, g := range groups.Groups {
		if g.Name == "iacstack.io" {
			preferred = g.PreferredVersion.Version
		}
	}
	if preferred != "v1beta1" {
		t.Fatalf("preferred version = %q", preferred)
	}
	h := strings.Repeat("a", 64)
	ref := map[string]any{"name": "stack", "uid": "uid", "generation": int64(1), "revisionAnnotation": ""}
	specs := map[string]map[string]any{
		"IaCStackComposition":      {"templateRef": map[string]any{"name": "web", "version": "1.0.0", "digest": "sha256:" + h}, "parameters": map[string]any{"replicas": int64(2), "enabled": true}},
		"IaCStack":                 {"workflowRef": map[string]any{"name": "workflow"}, "sourceRef": map[string]any{"repository": "repo", "path": "."}, "inputs": map[string]any{"x": []any{true, int64(3)}}},
		"IaCStackReconcileRequest": {"stackUID": "uid", "sequence": int64(1)},
		"IaCStackRunRequest":       {"stackRef": ref},
		"IaCStackCheckRequest":     {"stackRef": ref, "operation": "Check", "intentHash": h, "alias": "native", "integrationHash": h},
		"IaCStackClaim":            {"stackRef": ref, "workflow": "work", "workflowUID": "wf", "intentHash": h, "authorization": "allowed", "grantID": h},
		"IaCStackApproval":         {"stack": "stack", "stackUID": "uid", "workflowUID": "wf", "nodeID": "node", "planID": h, "decision": "Reject"},
		"IaCStackRetryRequest":     {"stackRef": ref, "workflow": "work", "workflowUID": "wf", "intentHash": h, "sequence": int64(1), "attempt": int64(1), "origin": "Manual", "snapshotHash": h, "runRequestUID": ""},
	}
	versions := []string{"v1alpha1", "v1beta1"}
	for _, crd := range env.CRDs {
		kind := crd.Spec.Names.Kind
		liveCRD := new(unstructured.Unstructured)
		liveCRD.SetAPIVersion("apiextensions.k8s.io/v1")
		liveCRD.SetKind("CustomResourceDefinition")
		if err := c.Get(ctx, client.ObjectKey{Name: crd.Name}, liveCRD); err != nil {
			t.Fatal(err)
		}
		stored, _, _ := unstructured.NestedStringSlice(liveCRD.Object, "status", "storedVersions")
		if !reflect.DeepEqual(stored, []string{"v1beta1"}) {
			t.Fatalf("%s stored versions: %v", kind, stored)
		}
		if len(crd.Spec.Versions) != 2 || crd.Spec.Versions[0].Storage || !crd.Spec.Versions[1].Storage || !reflect.DeepEqual(crd.Spec.Versions[0].Schema, crd.Spec.Versions[1].Schema) {
			t.Fatal(kind, "storage or schema mismatch")
		}
		for _, version := range versions {
			created := &unstructured.Unstructured{Object: map[string]any{"apiVersion": "iacstack.io/" + version, "kind": kind, "metadata": map[string]any{"name": "case-" + version, "namespace": "default"}, "spec": specs[kind]}}
			if e := c.Create(ctx, created); e != nil {
				t.Fatal(kind, e)
			}
			if kind == "IaCStackComposition" {
				created.Object["status"] = map[string]any{"phase": "Pending", "children": []any{map[string]any{"name": "web", "uid": "child-uid"}}}
				if err := c.Status().Update(ctx, created); err != nil {
					t.Fatal(err)
				}
			}
			for _, readVersion := range versions {
				t.Run(kind+"/"+version+"/"+readVersion, func(t *testing.T) {
					live := new(unstructured.Unstructured)
					live.SetGroupVersionKind(schema.GroupVersionKind{Group: "iacstack.io", Kind: kind, Version: readVersion})
					if err := c.Get(ctx, client.ObjectKeyFromObject(created), live); err != nil {
						t.Fatal(err)
					}
					if err := c.Update(ctx, live); err != nil {
						t.Fatal(err)
					}
					if live.GetAPIVersion() != "iacstack.io/"+readVersion || !reflect.DeepEqual(live.Object["status"], created.Object["status"]) {
						t.Fatal("version or status mismatch")
					}
					if live.GetUID() != created.GetUID() || live.GetGeneration() != created.GetGeneration() || !reflect.DeepEqual(live.Object["spec"], created.Object["spec"]) {
						t.Fatal("lossy conversion")
					}
				})
			}
			o := new(unstructured.UnstructuredList)
			o.SetGroupVersionKind(schema.GroupVersionKind{Group: "iacstack.io", Version: version, Kind: crd.Spec.Names.Kind + "List"})
			if err := c.List(ctx, o); err != nil {
				t.Fatal(err)
			}
		}
	}
	if len(env.CRDs) != 8 {
		t.Fatalf("installed %d CRDs", len(env.CRDs))
	}
	for i, version := range []string{"v1alpha1", "v1beta1"} {
		for _, ref := range []string{"workflowRef", "pipelineRef"} {
			for _, tc := range []struct {
				name    string
				version any
				valid   bool
			}{
				{"a.b-c", nil, true}, {"a..b", "v1", false}, {"a.-b", "v1", false}, {"a-.b", "v1", false},
				{"demo", "", false}, {"demo", "latest", true}, {"demo", strings.Repeat("é", 256), true}, {"demo", strings.Repeat("é", 257), false},
			} {
				src := map[string]any{"repository": "fixture"}
				if tc.version != nil {
					src["version"] = tc.version
				}
				item := &unstructured.Unstructured{Object: map[string]any{
					"apiVersion": "iacstack.io/" + version, "kind": "IaCStack",
					"metadata": map[string]any{"name": "validate", "namespace": "default"},
					"spec":     map[string]any{ref: map[string]any{"name": tc.name}, "sourceRef": src},
				}}
				err := c.Create(ctx, item, client.DryRunAll)
				if tc.valid && err != nil || !tc.valid && !apierrors.IsInvalid(err) {
					t.Fatalf("%s/%s name=%q version=%v valid=%t: %v", version, ref, tc.name, tc.version, tc.valid, err)
				}
				if tc.version == nil {
					if v, _, _ := unstructured.NestedString(item.Object, "spec", "sourceRef", "version"); v != "latest" {
						t.Fatal("missing default version")
					}
				}
			}
		}
		other := []string{"v1beta1", "v1alpha1"}[i]
		spec := map[string]any{"pipelineRef": map[string]any{"name": "demo"}, "sourceRef": map[string]any{"repository": "fixture"}}
		o := &unstructured.Unstructured{Object: map[string]any{"apiVersion": "iacstack.io/" + version, "kind": "IaCStack", "metadata": map[string]any{"name": "demo-" + version, "namespace": "default"}, "spec": spec}}
		if err := c.Create(ctx, o); err != nil {
			t.Fatal(err)
		}
		read := o.DeepCopy()
		read.SetAPIVersion("iacstack.io/" + other)
		if err := c.Get(ctx, client.ObjectKeyFromObject(o), read); err != nil {
			t.Fatal(err)
		}
		if err := c.Update(ctx, read); err != nil {
			t.Fatal(err)
		}
		if read.GetUID() != o.GetUID() || read.GetGeneration() != o.GetGeneration() {
			t.Fatal("identity changed")
		}
		name, _, _ := unstructured.NestedString(read.Object, "spec", "pipelineRef", "name")
		if name != "demo" {
			t.Fatal("alias lost")
		}
		if err := unstructured.SetNestedField(read.Object, "demo", "spec", "workflowRef", "name"); err != nil {
			t.Fatal(err)
		}
		if err := c.Update(ctx, read); err == nil {
			t.Fatal("ambiguous references admitted")
		}
	}
}
