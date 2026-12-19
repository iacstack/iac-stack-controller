package controller

import (
	"context"
	"errors"
	"testing"

	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type listRejectingReader struct {
	client.Reader
}

func (listRejectingReader) List(context.Context, client.ObjectList, ...client.ListOption) error {
	return errors.New("namespace listing is unavailable")
}

func TestRetainDoesNotRequireNamespaceListing(t *testing.T) {
	for _, tc := range []struct {
		name   string
		active bool
	}{
		{name: "no active workflow"},
		{name: "active independent workflow", active: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r, _ := fixture(t)
			if tc.active {
				disabled := false
				r.Engines[r.DefaultWorkflow].(*argo.Adapter).Config.Contract.Authorization = &disabled
				tick(t, r, 4)
			} else {
				tick(t, r, 1) // Persist the deletion finalizer.
			}

			ctx := context.Background()
			stack := getStack(t, r)
			if err := r.Delete(ctx, stack); err != nil {
				t.Fatal(err)
			}
			r.Reader = listRejectingReader{Reader: r.Reader}
			tick(t, r, 2)
			if tc.active {
				if workflow := current(t, r); obj(workflow.Object["spec"])["shutdown"] != nil {
					t.Fatal("Retain interrupted the active independent workflow")
				}
				workflowStatus(t, r, "Succeeded", "", "Verified", "")
				tick(t, r, 3)
			}
			if err := r.Get(ctx, client.ObjectKeyFromObject(stack), stackObject()); !apierrors.IsNotFound(err) {
				t.Fatalf("Retain did not remove the finalizer: %v", err)
			}
		})
	}
}
