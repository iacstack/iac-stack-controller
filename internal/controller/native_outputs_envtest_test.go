package controller

import (
	"context"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"os"
	"path/filepath"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
	"testing"
)

// Entirely local API server/etcd. No kubeconfig or external cluster is used.
func TestEnvtestNativeCompositionSchema(t *testing.T) {
	if os.Getenv("KUBEBUILDER_ASSETS") == "" {
		t.Skip("configure isolated local envtest assets")
	}
	env := &envtest.Environment{CRDDirectoryPaths: []string{filepath.Join("..", "..", "config", "crd")}, ErrorIfCRDPathMissing: true}
	env.ControlPlane.GetAPIServer().Configure().Set("advertise-address", "127.0.0.1")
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
	ns := &unstructured.Unstructured{Object: M{"apiVersion": "v1", "kind": "Namespace", "metadata": M{"name": "composition-test"}}}
	if err := c.Create(ctx, ns); err != nil {
		t.Fatal(err)
	}
	_, o := fixture(t)
	o.SetUID("")
	o.SetResourceVersion("")
	o.SetGeneration(0)
	o.SetNamespace("composition-test")
	spec := obj(o.Object["spec"])
	spec["outputs"] = []any{"public_value"}
	spec["executionData"] = []any{"COUNT"}
	spec["dependsOn"] = []any{M{"name": "network"}}
	spec["inputRefs"] = M{"subnets": M{"stack": "network", "output": "subnet_ids"}}
	if err := c.Create(ctx, o); err != nil {
		t.Fatal(err)
	}
	if !equal(obj(o.Object["spec"])["inputRefs"], spec["inputRefs"]) || len(arr(obj(o.Object["spec"])["outputs"])) != 1 || len(arr(obj(o.Object["spec"])["executionData"])) != 1 {
		t.Fatal("composition schema pruned")
	}
	o.Object["status"] = M{"outputs": M{"public_value": []any{int64(7), false, "example"}}, "outputPublication": M{"state": "Fresh", "sequence": int64(1)}, "executionData": M{"COUNT": "007"}, "executionDataPublication": M{"state": "Collected", "sequence": int64(1)}, "lastEffectiveIntent": M{"inputs": M{"subnets": []any{"a", "b"}}}}
	if err := c.Status().Update(ctx, o); err != nil {
		t.Fatal(err)
	}
	fresh := stackObject()
	if err := c.Get(ctx, client.ObjectKeyFromObject(o), fresh); err != nil {
		t.Fatal(err)
	}
	status := obj(fresh.Object["status"])
	data := arr(obj(status["outputs"])["public_value"])
	if len(data) != 3 || data[0] != int64(7) || data[1] != false || obj(status["executionData"])["COUNT"] != "007" || obj(status["outputPublication"])["state"] != "Fresh" || obj(status["executionDataPublication"])["state"] != "Collected" || len(obj(status["lastEffectiveIntent"])) == 0 {
		t.Fatal("composition status values or JSON types pruned")
	}
}
