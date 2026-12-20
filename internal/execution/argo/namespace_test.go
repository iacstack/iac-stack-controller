package argo

import (
	"context"
	"testing"

	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

func TestStackNamespaceSeparatesWorkflowIdentity(t *testing.T) {
	ctx := context.Background()
	cl := fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithStatusSubresource(WorkflowObject()).Build()
	config := testConfig()
	config.Namespace, config.NamespaceMode = "", "stack"
	base := &Adapter{Client: cl, Reader: cl, Config: config}

	a, err := base.ForStackNamespace("faturas")
	if err != nil {
		t.Fatal(err)
	}
	b, err := base.ForStackNamespace("cartoes")
	if err != nil {
		t.Fatal(err)
	}
	if a.Snapshot()["namespace"] != "faturas" || b.Snapshot()["namespace"] != "cartoes" || base.Config.Namespace != "" {
		t.Fatal("execution placement is not pinned independently")
	}

	reqA, reqB := testRequest(), testRequest()
	reqA.Intent.Namespace, reqA.Intent.UID = "faturas", "uid-faturas"
	reqB.Intent.Namespace, reqB.Intent.UID = "cartoes", "uid-cartoes"
	if err := a.Create(ctx, reqA); err != nil {
		t.Fatal(err)
	}
	if err := b.Create(ctx, reqB); err != nil {
		t.Fatal(err)
	}

	for _, tc := range []struct {
		namespace string
		wantUID   string
		adapter   *Adapter
	}{
		{"faturas", "uid-faturas", a.(*Adapter)},
		{"cartoes", "uid-cartoes", b.(*Adapter)},
	} {
		wf, err := tc.adapter.Raw(ctx, reqA.Workflow)
		if err != nil || wf == nil {
			t.Fatalf("workflow in %s: %v", tc.namespace, err)
		}
		if wf.GetNamespace() != tc.namespace || wf.GetLabels()[uidLabel] != tc.wantUID ||
			obj(wf.Object["spec"])["serviceAccountName"] != "executor" {
			t.Fatalf("incorrect identity or namespace-local executor in %s", tc.namespace)
		}
	}
	if err := a.Cancel(ctx, reqB); err == nil {
		t.Fatal("other stack's request must not cancel this workflow")
	}
}

func TestFixedWorkflowNamespaceKeepsItsExecutionBinding(t *testing.T) {
	fixed := testConfig()
	got, err := fixed.ForStackNamespace("faturas")
	if err != nil || got != fixed {
		t.Fatalf("fixed integration changed: %#v, %v", got, err)
	}
	fixed.NamespaceMode = "stack"
	if _, err := fixed.ForStackNamespace("faturas"); err == nil {
		t.Fatal("conflicting fixed and stack namespaces must be rejected")
	}
	fixed.Namespace = ""
	if _, err := fixed.ForStackNamespace(""); err == nil {
		t.Fatal("empty stack namespace must be rejected")
	}
}
