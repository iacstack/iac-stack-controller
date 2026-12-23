package controller

import (
	"context"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"testing"
)

func TestOnDemandRetainStillRemovesFinalizerWithInvalidRuntimeRule(t *testing.T) {
	r, _ := demandFixture(t)
	change(t, r, "allowedOverrides", M{"instance_id": M{"pattern": "["}})
	tick(t, r, 2)
	if reason(t, r) != "InvalidIntent" {
		t.Fatal("fixture should be invalid before deletion")
	}
	stack := getStack(t, r)
	if err := r.Delete(context.Background(), stack); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 3)
	remaining := StackObject()
	err := r.Get(context.Background(), client.ObjectKey{Namespace: r.StackNamespace, Name: name}, remaining)
	if !apierrors.IsNotFound(err) {
		t.Fatalf("Retain deletion stuck on optional invalid rule: %v %+v", err, remaining)
	}
	noWorkflows(t, r)
}

func TestObviousGovernanceAndCredentialOverridesAreRejected(t *testing.T) {
	for _, key := range []string{"approval_mode", "authorization_required", "backend_address", "source_revision", "aws_access_key_id", "workflow_name", "serviceAccount", "destroy", "policy_profile"} {
		t.Run(key, func(t *testing.T) {
			r, _ := demandFixture(t)
			change(t, r, "inputs", M{key: "base"})
			change(t, r, "allowedOverrides", M{key: M{"enum": []any{"base", "other"}}})
			tick(t, r, 2)
			noWorkflows(t, r)
			if reason(t, r) != "InvalidIntent" {
				t.Fatal("protected override configuration admitted", key)
			}
		})
	}
}
