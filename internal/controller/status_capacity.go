package controller

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"strings"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/prometheus/client_golang/prometheus"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

const (
	statusLimit     = 512 << 10
	objectLimit     = 1 << 20
	closureReserve  = 128 << 10
	projectionLimit = 16 << 10
	parentLimit     = 32 << 10
)

var statusBytes = prometheus.NewHistogramVec(prometheus.HistogramOpts{
	Name: "iacstack_candidate_bytes", Help: "Compact JSON bytes of candidate writes.", Buckets: prometheus.ExponentialBuckets(1024, 2, 12),
}, []string{"scope"})
var statusRejections = prometheus.NewCounterVec(prometheus.CounterOpts{
	Name: "iacstack_rejections_total", Help: "Capacity and publication refusals by bounded scope and reason.",
}, []string{"scope", "reason"})

func (r *Reconciler) refusal(ctx context.Context, o *unstructured.Unstructured, scope, reason string) error {
	statusRejections.WithLabelValues(scope, reason).Inc()
	ctrl.LoggerFrom(ctx).Info("Controller refused candidate", "event", "controller.refused", "version", "v1", "observedAt", r.stamp(), "scope", scope, "reason", reason, "uid", string(o.GetUID()), "generation", o.GetGeneration(), "nextActor", "Operator")
	msg := "Reduce metadata or optional declarations and check the current attempt before resuming."
	if scope == "outputs" {
		msg = "Check the complete public selection, producer and execution contract before consuming outputs."
	}
	if r.Observer != nil && r.Observer.Recorder != nil {
		r.Observer.Recorder.Event(o, "Warning", reason, msg)
	}
	return fmt.Errorf("%s: %s", reason, msg)
}

// A disabled installation keeps the direct execution contract. Measure the
// full unstructured object, including server-managed fields, on every affected write.
func (r *Reconciler) budgeted(o *unstructured.Unstructured) bool {
	s := obj(o.Object["status"])
	return obj(obj(o.Object["spec"])["upstream"])["version"] == "v2" || o.GetKind() == "IaCStackComposition" || o.GetAnnotations()[ownerPrefix+"uid"] != "" || s["outputContractV2"] != nil || s["dependencyImpactV2"] != nil || r.Platform.OutputContracts.Enabled
}

func capacity(o *unstructured.Unstructured, reserve bool) string {
	status := obj(o.Object["status"])
	body, err := json.Marshal(o.Object)
	if err != nil {
		return "InvalidObject"
	}
	st, err := json.Marshal(status)
	if err != nil {
		return "InvalidStatus"
	}
	statusBytes.WithLabelValues("status").Observe(float64(len(st)))
	statusBytes.WithLabelValues("object").Observe(float64(len(body)))
	margin := 0
	if reserve {
		// A successful attempt may retain an effective intent and a validated
		// result plus controller-owned evidence, identities and delivery cursors.
		run := obj(status["execution"])
		growth := len(canonical(run["intent"])) + 2*projectionLimit + 16*1024
		margin = max(closureReserve, 2*ex.MaxRequestBytes, growth)
	}
	if o.GetKind() == "IaCStackComposition" && len(st) > parentLimit {
		return "CompositionStatusTooLarge"
	}
	if len(st)+margin > statusLimit {
		return "StatusBudgetExceeded"
	}
	if len(body)+margin > objectLimit {
		return "ObjectBudgetExceeded"
	}
	if v := obj(status["outputContractV2"]); len(arr(v["entries"])) > 32 || len(canonical(v)) > projectionLimit {
		return "OutputContractTooLarge"
	}
	if v := obj(status["dependencyImpactV2"]); len(arr(v["items"])) > 32 || len(canonical(v)) > projectionLimit {
		return "ImpactTooLarge"
	}
	return ""
}

func (r *Reconciler) beforeEffect(ctx context.Context, o *unstructured.Unstructured) error {
	if r.budgeted(o) {
		if reason := capacity(o, true); reason != "" {
			return r.refusal(ctx, o, "reserve", reason)
		}
	}
	return nil
}

func dropImpact(status M) bool {
	if status["dependencyImpactV2"] == nil {
		return false
	}
	delete(status, "dependencyImpactV2")
	return true
}

// Discard only a newly computed projection. Existing delivery state (even
// before started), claim, base snapshot and closing evidence are indivisible.
func reducePublication(status M, old M) bool {
	v := obj(status["outputContractV2"])
	prior := obj(old["outputContractV2"])
	if v["delivery"] != nil || prior["delivery"] != nil || yes(prior["dispatchPending"]) || obj(status["outputEvidence"])["delivery"] != nil {
		return false
	}
	if v["freshness"] == "Fresh" && v["eventDigest"] != prior["eventDigest"] {
		status["outputContractV2"] = M{"schema": "iacstack.io/outputs/v2", "producerUID": v["producerUID"], "freshness": "Unavailable", "gap": true, "reason": "OutputContractTooLarge"}
		return true
	}
	pub := obj(status["outputPublication"])
	if pub["state"] == "Fresh" && !equal(pub, old["outputPublication"]) && status["outputs"] != nil {
		delete(status, "outputs")
		status["outputPublication"] = M{"state": "Unavailable", "reason": "PublicationTooLarge"}
		return true
	}
	return false
}

func storageLimit(err error) bool {
	if apierrors.IsRequestEntityTooLargeError(err) {
		return true
	}
	var status apierrors.APIStatus
	if !errors.As(err, &status) || status.Status().Code != 500 {
		return false
	}
	msg := strings.TrimPrefix(status.Status().Message, "Internal error occurred: ")
	return msg == "etcdserver: request is too large" || msg == "rpc error: code = ResourceExhausted desc = etcdserver: request is too large"
}

var errObserve = errors.New("status visible after ambiguous response; observe before any further action")

func (r *Reconciler) saveStatus(ctx context.Context, o *unstructured.Unstructured) error {
	return r.writeStatus(ctx, o, false, nil)
}

func (r *Reconciler) writeStatus(ctx context.Context, o *unstructured.Unstructured, reserve bool, old M) error {
	// Check completions and reservations can also change the current evidence.
	if st := obj(o.Object["status"]); o.GetKind() == "IaCStack" && len(arr(st["conditions"])) > 0 {
		st["summary"] = summary.Project(o, r.clock())
	}
	if !r.budgeted(o) {
		return r.Status().Update(ctx, o)
	}
	status := obj(o.Object["status"])
	for reason := capacity(o, reserve); reason != ""; reason = capacity(o, reserve) {
		// The display view is expendable. Protect evidence and closure headroom.
		if status["summary"] != nil && (reason == "StatusBudgetExceeded" || reason == "ObjectBudgetExceeded") {
			delete(status, "summary")
			if equal(status, old) {
				return nil
			}
			continue
		}
		if dropImpact(status) {
			continue
		}
		if !reserve && old != nil && reducePublication(status, old) {
			r.refusal(ctx, o, "publication", reason)
			continue
		}
		scope := "status"
		if reserve {
			scope = "reserve"
		}
		return r.refusal(ctx, o, scope, reason)
	}
	for tries := 0; ; tries++ {
		desired := o.DeepCopy()
		err := r.Status().Update(ctx, o)
		if err == nil {
			return nil
		}
		// Controller-runtime backs errors off. Never expose server messages,
		// infer the winner from equality or turn an uncertain CAS into CREATE.
		live := &unstructured.Unstructured{}
		live.SetGroupVersionKind(desired.GroupVersionKind())
		if e := r.Reader.Get(ctx, client.ObjectKeyFromObject(desired), live); e != nil {
			return e
		}
		if live.GetUID() != desired.GetUID() {
			return errors.New("status owner changed")
		}
		if live.GetResourceVersion() != desired.GetResourceVersion() {
			if equal(live.Object["status"], desired.Object["status"]) {
				return errObserve
			}
			return err
		}
		if !storageLimit(err) {
			if apierrors.IsConflict(err) {
				return err
			}
			return r.refusal(ctx, desired, "storage", "WriteUnconfirmed")
		}
		if tries != 0 {
			return r.refusal(ctx, desired, "storage", "StorageLimit")
		}
		*o = *desired
		status = obj(o.Object["status"])
		before := len(canonical(status))
		if status["summary"] != nil {
			delete(status, "summary")
			continue
		}
		if !dropImpact(status) && (reserve || !reducePublication(status, obj(live.Object["status"]))) || len(canonical(status)) >= before || capacity(o, reserve) != "" {
			return r.refusal(ctx, o, "storage", "StorageLimit")
		}
		r.refusal(ctx, o, "storage", "ReducedStatus")
	}
}

func (r *Reconciler) checkCommitted(ctx context.Context, o *unstructured.Unstructured, check M) {
	closure := "Unknown"
	switch check["closure"] {
	case "Confirmed", "NotStarted", "Active":
		closure = str(check["closure"])
	}
	phase := "Unknown"
	switch check["phase"] {
	case "Succeeded", "Failed", "Blocked", "Expired", "Cancelled", "Completed":
		phase = str(check["phase"])
	}
	ctrl.LoggerFrom(ctx).Info("Check status committed", "event", "check.status.updated", "version", "v1", "observedAt", r.stamp(), "operation", "Check", "uid", string(o.GetUID()), "generation", o.GetGeneration(), "phase", phase, "closure", closure)
}
