package controller

import (
	"context"
	"strings"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	corev1 "k8s.io/api/core/v1"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/types"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// The fake client does not assign API UIDs.
type checkUIDClient struct{ client.Client }

func (c checkUIDClient) Create(ctx context.Context, o client.Object, opts ...client.CreateOption) error {
	if o.GetUID() == "" {
		o.SetUID(types.UID("uid-" + o.GetName()))
	}
	return c.Client.Create(ctx, o, opts...)
}

func readOnlyFixture(t *testing.T) (*Reconciler, *time.Time) {
	t.Helper()
	r, _ := fixture(t)
	now := fixed
	r.Now = func() time.Time { return now }
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("base-workflow")
	if err := r.Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 2)
	r.Client = checkUIDClient{r.Client}
	r.Checks = map[string]CheckProfile{r.DefaultWorkflow: {Account: "checker", AccountUID: "checker-uid", Image: "check@sha256:" + strings.Repeat("a", 64), Executor: "isolated"}}
	off := false
	if err := r.Create(context.Background(), &corev1.ServiceAccount{ObjectMeta: metav1.ObjectMeta{Name: "checker", UID: "checker-uid", Namespace: "argo-workflows"}, AutomountServiceAccountToken: &off}); err != nil {
		t.Fatal(err)
	}
	return r, &now
}

func scheduledReceipt(t *testing.T, r *Reconciler) M {
	t.Helper()
	return obj(obj(getStack(t, r).Object["status"])["check"])
}

func TestScheduledReadOnly(t *testing.T) {
	for _, kind := range []string{"Interval", "Cron"} {
		t.Run(kind, func(t *testing.T) {
			r, now := readOnlyFixture(t)
			ctx := context.Background()
			var err error
			r.Windows, err = CompileWindows([]Window{{Name: "maintenance", Kind: "deny", Cron: "* * * * *", Duration: "2m", TimeZone: "UTC"}})
			if err != nil {
				t.Fatal(err)
			}
			before := getRun(t, r)
			rec := M{"driftCheckMode": "ReadOnly", "driftCheckInterval": "1m"}
			if kind == "Cron" {
				delete(rec, "driftCheckInterval")
				rec["driftCheckSchedule"] = M{"cron": "* * * * *", "timeZone": "UTC"}
			}
			change(t, r, "reconciliation", rec)
			if got := tick(t, r, 4); got.RequeueAfter != time.Minute || !equal(before, getRun(t, r)) || len(scheduledReceipt(t, r)) != 0 {
				t.Fatalf("mode edit started a pipeline: %+v, %v", got, getRun(t, r))
			}
			for _, outcome := range []string{"ChangesDetected", "NoChanges"} {
				*now = now.Add(time.Minute)
				tick(t, r, 3)
				receipt := scheduledReceipt(t, r)
				if receipt["triggerSchedule"] != kind || receipt["phase"] != "Reserved" || receipt["trigger"] != "DriftCheck" || receipt["scheduledFor"] != now.Format(time.RFC3339) {
					t.Fatal(receipt)
				}
				key := client.ObjectKey{Namespace: r.StackNamespace, Name: str(receipt["name"])}
				q := checkObject()
				if err := r.Get(ctx, key, q); err != nil {
					t.Fatal(err)
				}
				if string(q.GetUID()) != receipt["uid"] || obj(q.Object["spec"])["operation"] != "Check" || obj(obj(q.Object["spec"])["stackRef"])["generation"] != int64(2) {
					t.Fatal(q)
				}
				checker := checkReconciler{r}
				step := func() {
					if _, err := checker.Reconcile(ctx, ctrl.Request{NamespacedName: key}); err != nil {
						t.Fatal(err)
					}
					if err := r.Get(ctx, key, q); err != nil {
						t.Fatal(err)
					}
				}
				step()
				qstatus := obj(q.Object["status"])
				if qstatus["phase"] != "Running" {
					t.Fatal(qstatus)
				}
				native := argo.WorkflowObject()
				if err := r.Get(ctx, client.ObjectKey{Namespace: "argo-workflows", Name: str(qstatus["workflow"])}, native); err != nil {
					t.Fatal(err)
				}
				spec := obj(native.Object["spec"])
				if spec["entrypoint"] != "check" || spec["serviceAccountName"] != "checker" || spec["automountServiceAccountToken"] != false || spec["workflowTemplateRef"] != nil {
					t.Fatal(spec)
				}
				result := M{"requestUID": string(q.GetUID()), "workflowUID": string(native.GetUID()), "eventID": receipt["eventID"], "outcome": outcome}
				native.Object["status"] = M{"phase": "Succeeded", "outputs": M{"parameters": []any{M{"name": "check", "value": canonical(result)}}}}
				if err := r.Status().Update(ctx, native); err != nil {
					t.Fatal(err)
				}
				step()
				restarted := *r
				if got := tick(t, &restarted, 4); got.RequeueAfter != time.Minute {
					t.Fatal(got)
				}
				status := obj(getStack(t, r).Object["status"])
				if obj(status["check"])["reason"] != outcome || status["driftPending"] != (outcome == "ChangesDetected") || status["claim"] != nil || !equal(before, status["execution"]) {
					t.Fatal(status)
				}
			}
		})
	}
}

func TestReadOnlyUnsupportedAndSuspended(t *testing.T) {
	r, now := readOnlyFixture(t)
	r.Checks = nil
	change(t, r, "reconciliation", M{"driftCheckMode": "ReadOnly", "driftCheckInterval": "1m"})
	*now = now.Add(time.Minute)
	tick(t, r, 4)
	if q := scheduledReceipt(t, r); q["reason"] != "UnsupportedIntegration" || q["closure"] != "NotStarted" || num(getRun(t, r)["sequence"]) != 1 {
		t.Fatal(q)
	}
	change(t, r, "suspend", true)
	*now = now.Add(time.Hour)
	tick(t, r, 2)
	if reason(t, r) != "Suspended" || num(getRun(t, r)["sequence"]) != 1 {
		t.Fatal("suspension bypassed")
	}
}

func TestReadOnlyInvalidOrStale(t *testing.T) {
	r, now := readOnlyFixture(t)
	change(t, r, "reconciliation", M{"driftCheckMode": "ReadOnly", "driftCheckInterval": "1m"})
	*now = now.Add(time.Minute)
	tick(t, r, 4)
	key := client.ObjectKey{Namespace: r.StackNamespace, Name: str(scheduledReceipt(t, r)["name"])}
	change(t, r, "reconciliation", M{"driftCheckMode": "ReadOnly"})
	if _, err := (checkReconciler{r}).Reconcile(context.Background(), ctrl.Request{NamespacedName: key}); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 4)
	if q := scheduledReceipt(t, r); q["reason"] != "StaleTarget" || q["workflowUID"] != nil || num(getRun(t, r)["sequence"]) != 1 {
		t.Fatal(q)
	}
	for _, invalid := range []M{{"mode": "OnDemand", "driftCheckMode": "ReadOnly"}, {"driftCheckMode": "invalid"}} {
		change(t, r, "reconciliation", invalid)
		tick(t, r, 3)
		if reason(t, r) != "InvalidIntent" || num(getRun(t, r)["sequence"]) != 1 {
			t.Fatal(invalid)
		}
	}
}

func TestReadOnlyNoMutableRetryOrLegacyClaim(t *testing.T) {
	r, now := readOnlyFixture(t)
	change(t, r, "reconciliation", M{"driftCheckInterval": "1m"})
	*now = now.Add(time.Minute)
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("drift")
	if err := r.Update(context.Background(), w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Failed", "", "", "")
	tick(t, r, 1)
	run := getRun(t, r)
	if !periodic(run) || run["reason"] != "ExecutionFailed" {
		t.Fatal(run)
	}
	change(t, r, "reconciliation", M{"driftCheckMode": "ReadOnly", "driftCheckInterval": "1m", "retryPolicy": M{"maxRetries": int64(2)}})
	s := getStack(t, r)
	active := copyMap(run)
	delete(active, "finishedAt")
	if ex.MatchesGeneration(s, num(obj(run["intent"])["generation"]), active) {
		t.Fatal("unclaimed periodic grant survived ReadOnly")
	}
	s.SetAnnotations(map[string]string{revision: s.GetAnnotations()[revision], retryAnnotation: str(run["workflow"])})
	if err := r.Update(context.Background(), s); err != nil {
		t.Fatal(err)
	}
	*now = now.Add(time.Hour)
	tick(t, r, 5)
	if got := getRun(t, r); got["sequence"] != run["sequence"] || got["retryEligible"] != false || got["retryBlockedReason"] != "ReadOnlyDrift" {
		t.Fatal(got)
	}
	slot := ReconcileRequestObject()
	slot.SetNamespace(r.StackNamespace)
	slot.SetName(name)
	slot.Object["spec"] = M{"stackUID": string(s.GetUID()), "sequence": int64(1)}
	if err := r.Create(context.Background(), slot); err != nil {
		t.Fatal(err)
	}
	tick(t, r, 1)
	if got := getRun(t, r); got["trigger"] != "OnDemand" {
		t.Fatal(got)
	}
}

func TestReadOnlyRefusesPrecreatedCheck(t *testing.T) {
	r, now := readOnlyFixture(t)
	ctx := context.Background()
	change(t, r, "reconciliation", M{"driftCheckMode": "ReadOnly", "driftCheckInterval": "1m"})
	tick(t, r, 3)
	s := getStack(t, r)
	q := checkObject()
	q.SetName(scheduledCheckPrefix + strings.Repeat("a", 48))
	q.SetNamespace(r.StackNamespace)
	q.Object["spec"] = checkSpec(s, obj(obj(s.Object["status"])["capabilities"]), nil)
	if err := r.Create(ctx, q); err != nil {
		t.Fatal(err)
	}
	*now = now.Add(time.Minute)
	tick(t, r, 2)
	if got := scheduledReceipt(t, r); got["reason"] != "QueueBusy" || got["uid"] != nil {
		t.Fatal(got)
	}
	key := client.ObjectKeyFromObject(q)
	if _, err := (checkReconciler{r}).Reconcile(ctx, ctrl.Request{NamespacedName: key}); err != nil {
		t.Fatal(err)
	}
	if err := r.Get(ctx, key, q); err != nil {
		t.Fatal(err)
	}
	if got := obj(q.Object["status"]); got["phase"] != "Rejected" || got["reason"] != "LostReservation" {
		t.Fatal(got)
	}
	change(t, r, "reconciliation", M{"driftCheckMode": "Reconcile", "driftCheckInterval": "1m"})
	if got := tick(t, r, 4); got.RequeueAfter != time.Minute || num(getRun(t, r)["sequence"]) != 1 {
		t.Fatal("replayed skipped slot", got)
	}
}
