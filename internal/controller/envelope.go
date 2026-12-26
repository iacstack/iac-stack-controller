package controller

import (
	"context"
	"errors"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

const tooLarge = "RequestTooLarge"

var errRequestTooLarge = errors.New("execution request exceeds 64 KiB")

func envelopeReason(err error) string {
	if errors.Is(err, errRequestTooLarge) {
		return tooLarge
	}
	return "InvalidIntent"
}

func envelopeMessage(err error) string {
	if errors.Is(err, errRequestTooLarge) {
		return "The complete execution request exceeds 64 KiB. Reduce inputs or source metadata, including any overrides, before submission."
	}
	return "Check the intent, execution identity and source binding before submission."
}

// Validate exactly what the next reconcile will restore. Never estimate
// metadata overhead from the input map or change the frozen representation.
func reservationRequest(o *unstructured.Unstructured, run M) (ex.Request, error) {
	req, err := requestFor(run)
	if err != nil {
		return ex.Request{}, err
	}
	if req.Intent.Stack != o.GetName() || req.Intent.Namespace != o.GetNamespace() || req.Intent.UID != string(o.GetUID()) {
		return ex.Request{}, errors.New("execution target mismatch")
	}
	return req, nil
}

// A pre-fix Pending reservation could exceed the decoder's wire budget.
// The decoder ran before every submission. Restrict recovery to that exact
// failure, an intact identity and a managed claim profile. Missing native
// objects alone never prove that a submitted operation had no effect.
func (r *Reconciler) unsubmittedOversize(ctx context.Context, o *unstructured.Unstructured, run M) (bool, error) {
	status := obj(o.Object["status"])
	integration := obj(run["integration"])
	if status["claim"] != nil || (status["result"] != nil && !equal(status["result"], M{})) ||
		run["phase"] != string(ex.Pending) || (run["closure"] != "Unknown" && run["closure"] != "Active") ||
		(run["retryEligible"] != nil && run["retryEligible"] != false) ||
		!yes(integration["controllerClaim"]) || !authorizationRequired(integration) ||
		!grantDigest.MatchString(str(run["definitionDigest"])) {
		return false, nil
	}
	if at, err := time.Parse(time.RFC3339Nano, str(run["scheduledAt"])); err != nil || at.IsZero() {
		return false, nil
	}
	// An unrecognized status field could be launch or effect evidence from
	// another version. In particular, never discard a grant, claim or UID.
	for key := range run {
		switch key {
		case "intent", "intentHash", "sequence", "attempt", "workflow", "workflowRef", "trigger", "phase", "scheduledAt", "definitionDigest", "integration", "closure", "retryBlockedReason", "retryEligible", "binding", "pinnedReference",
			"triggerSchedule", "scheduledFor", "origin", "runRequest", "baseIntent", "requestAcceptedAt", "verifiedBase", "retryRequest", "delegated":
		default:
			return false, nil
		}
	}
	intent := obj(run["intent"])
	id := ex.AttemptIdentity(intent, num(run["sequence"]))
	if id.Workflow != run["workflow"] || id.IntentHash != run["intentHash"] || intent["uid"] != string(o.GetUID()) || intent["namespace"] != o.GetNamespace() || intent["stack"] != o.GetName() || num(intent["generation"]) <= 0 || num(intent["generation"]) > o.GetGeneration() {
		return false, nil
	}
	for _, k := range []string{"binding", "pinnedReference"} {
		if v, ok := run[k]; ok && !ex.ValidOpaque(str(v)) {
			return false, nil
		}
	}
	if !equal(intent["runRequest"], run["runRequest"]) || (run["runRequest"] != nil && obj(run["runRequest"])["baseIntentHash"] != intentDigest(run["baseIntent"])) {
		return false, nil
	}
	native := argo.WorkflowObject()
	switch integration["engine"] {
	case "tekton":
		native = tekton.Native("PipelineRun")
	case nil, "argo":
	default:
		return false, nil
	}
	ns := str(integration["namespace"])
	if ns == "" {
		return false, nil
	}
	for _, probe := range []struct {
		key client.ObjectKey
		obj client.Object
	}{
		{client.ObjectKey{Namespace: ns, Name: id.Workflow}, native},
		{client.ObjectKey{Namespace: o.GetNamespace(), Name: "claim-" + id.Workflow}, ex.Object("IaCStackClaim")},
	} {
		if err := r.Reader.Get(ctx, probe.key, probe.obj); !apierrors.IsNotFound(err) {
			return false, err
		}
	}
	return true, nil
}
