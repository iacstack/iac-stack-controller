package controller

import (
	"context"

	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

func ReconcileRequestObject() *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetGroupVersionKind(beta.GroupVersion.WithKind("IaCStackReconcileRequest"))
	return o
}

// An administrator provisions at most one slot with the stack's name and UID.
// Callers with permission to write only this named resource cannot redirect it
// to another stack or change the desired state or approval. Sequence is
// monotonic within a slot; repeated writes of the same sequence are no-ops.
func (r *Reconciler) pendingReconcileRequest(ctx context.Context, stack *unstructured.Unstructured, status M) (M, error) {
	req := ReconcileRequestObject()
	if err := r.Reader.Get(ctx, client.ObjectKeyFromObject(stack), req); err != nil {
		return nil, client.IgnoreNotFound(err)
	}
	spec := obj(req.Object["spec"])
	uid, sequence := string(req.GetUID()), num(spec["sequence"])
	if uid == "" || str(spec["stackUID"]) != string(stack.GetUID()) || sequence < 1 {
		return nil, nil
	}
	last := obj(status["lastReconcileRequest"])
	if last["uid"] == uid && num(last["sequence"]) >= sequence {
		return nil, nil
	}
	return M{"uid": uid, "sequence": sequence}, nil
}
