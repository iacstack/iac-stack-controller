package controller

import (
	"context"
	"errors"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/observability"
	"github.com/prometheus/client_golang/prometheus"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type conflictStatusClient struct{ client.Client }

func (c conflictStatusClient) Status() client.SubResourceWriter {
	return conflictStatusWriter{c.Client.Status()}
}

type conflictStatusWriter struct{ client.SubResourceWriter }

func (conflictStatusWriter) Update(_ context.Context, o client.Object, _ ...client.SubResourceUpdateOption) error {
	return apierrors.NewConflict(schema.GroupResource{Group: "iacstack.io", Resource: "iacstacks"}, o.GetName(), errors.New("stale status write"))
}

func TestCronMetricOnlyAfterSuccessfulReservation(t *testing.T) {
	r, _ := fixture(t)
	ctx := context.Background()
	reg := prometheus.NewRegistry()
	r.Observer = &observability.Observer{Metrics: observability.NewMetrics(reg)}
	now := time.Date(2026, 12, 19, 11, 0, 2, 0, time.UTC)
	r.Now = func() time.Time { return now }
	stale := getStack(t, r)
	fresh := stale.DeepCopy()

	reserve := func() M {
		return M{"execution": M{"workflow": "accepted-calendar-attempt", "trigger": "DriftCheck",
			"triggerSchedule": "Cron", "scheduledFor": now.Add(-2 * time.Second).Format(time.RFC3339)}}
	}
	checkCount := func(want uint64) {
		t.Helper()
		families, err := reg.Gather()
		if err != nil {
			t.Fatal(err)
		}
		for _, family := range families {
			if family.GetName() == "iacstack_cron_reservation_delay_seconds" {
				if got := family.Metric[0].GetHistogram().GetSampleCount(); got != want {
					t.Fatalf("cron reservations counted: got %d, want %d", got, want)
				}
				return
			}
		}
		t.Fatal("missing cron histogram")
	}
	base := r.Client
	r.Client = conflictStatusClient{base}
	if err := r.report(ctx, stale, "Reconciling", "Scheduling", "", reserve()); !apierrors.IsConflict(err) {
		t.Fatalf("expected stale write to lose CAS, got %v", err)
	}
	checkCount(0)
	r.Client = base
	if err := r.report(ctx, fresh, "Reconciling", "Scheduling", "", reserve()); err != nil {
		t.Fatal(err)
	}
	checkCount(1)
	persisted := getStack(t, r)
	if err := r.report(ctx, persisted, "Reconciling", "Running", "", M{}); err != nil {
		t.Fatal(err)
	}
	checkCount(1)
}
