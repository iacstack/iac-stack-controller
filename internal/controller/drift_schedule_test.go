package controller

import (
	"testing"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
)

func TestDriftCalendar(t *testing.T) {
	s, err := newDriftSchedule("", &api.DriftCheckSchedule{Cron: "0 8,18 * * 1-5", TimeZone: "America/Sao_Paulo"})
	if err != nil {
		t.Fatal(err)
	}
	// 08:00 in São Paulo, Friday. All times handed to the reconciler use UTC.
	slot := time.Date(2026, 12, 18, 11, 0, 0, 0, time.UTC)
	prior := slot.Add(-time.Hour)
	for _, tc := range []struct {
		name     string
		finished time.Time
		now      time.Time
		due      bool
		wait     time.Duration
	}{
		{"before slot", prior, slot.Add(-time.Second), false, time.Second},
		{"current slot", prior, slot.Add(15 * time.Second), true, 0},
		{"already finished", slot.Add(time.Second), slot.Add(15 * time.Second), false, 10*time.Hour - 15*time.Second},
		{"after downtime", prior, slot.Add(5 * time.Minute), false, 9*time.Hour + 55*time.Minute},
		{"weekend", prior, slot.Add(11 * time.Hour), false, 61 * time.Hour},
	} {
		t.Run(tc.name, func(t *testing.T) {
			due, wait := s.driftDue(tc.finished, tc.now)
			if due != tc.due || wait != tc.wait {
				t.Fatalf("due=%v wait=%s, want %v %s", due, wait, tc.due, tc.wait)
			}
		})
	}
}

func TestDriftScheduleRejectsInvalidInput(t *testing.T) {
	for _, tc := range []struct{ interval, expression, zone string }{
		{"10m", "*/5 * * * *", "UTC"},
		{"", "@hourly", "UTC"},
		{"", "0 0 8 * * *", "UTC"},
		{"", "CRON_TZ=UTC 0 8 * * *", "UTC"},
		{"", "0 8 * * *", ""},
		{"", "0 8 * * *", "Local"},
		{"", "0 8 * * *", "America/NotAZone"},
		{"", "70 8 * * *", "America/Sao_Paulo"},
	} {
		s := &api.DriftCheckSchedule{Cron: tc.expression, TimeZone: tc.zone}
		if _, err := newDriftSchedule(tc.interval, s); err == nil {
			t.Errorf("accepted invalid schedule %v", tc)
		}
	}
}

func TestCalendarUsesExistingDriftTransition(t *testing.T) {
	r, _ := fixture(t)
	currentTime := fixed.Add(30 * time.Second)
	r.Now = func() time.Time { return currentTime }
	change(t, r, "reconciliation", M{"driftCheckSchedule": M{"cron": "* * * * *", "timeZone": "UTC"}})
	tick(t, r, 3)
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 1)
	if result := tick(t, r, 1); result.RequeueAfter != 30*time.Second {
		t.Fatal(result)
	}
	currentTime = fixed.Add(3*time.Minute + 5*time.Second)
	tick(t, r, 1)
	if run := getRun(t, r); num(run["sequence"]) != 2 || run["trigger"] != "DriftCheck" || run["pinnedReference"] != "immutable-rev" ||
		run["triggerSchedule"] != "Cron" || run["scheduledFor"] != fixed.Add(3*time.Minute).Truncate(time.Minute).Format(time.RFC3339) {
		t.Fatal(run)
	}
	tick(t, r, 2)
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 3)
	if run := getRun(t, r); num(run["sequence"]) != 2 {
		t.Fatalf("current slot executed again: %v", run)
	}
}

func TestCalendarDoesNotBackfillAfterRestart(t *testing.T) {
	r, _ := fixture(t)
	// São Paulo is three hours behind UTC on this weekday.
	morning := time.Date(2026, 12, 18, 11, 0, 0, 0, time.UTC)
	evening := time.Date(2026, 12, 18, 21, 0, 0, 0, time.UTC)
	currentTime := morning.Add(-2 * time.Minute)
	r.Now = func() time.Time { return currentTime }
	change(t, r, "reconciliation", M{"driftCheckSchedule": M{
		"cron": "0 8,18 * * 1-5", "timeZone": "America/Sao_Paulo",
	}})
	tick(t, r, 3)
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 1)
	if got := tick(t, r, 1).RequeueAfter; got != 2*time.Minute {
		t.Fatalf("first local-time slot was scheduled in %s", got)
	}

	// Restart after the entire scheduled minute elapsed. The new reconciler
	// has the same persisted stack and workflow but no scheduled callback.
	currentTime = morning.Add(time.Minute + time.Second)
	restarted := *r
	if got := tick(t, &restarted, 1).RequeueAfter; got != evening.Sub(currentTime) {
		t.Fatalf("after restart requeued in %s; want next local-time slot in %s", got, evening.Sub(currentTime))
	}
	if run := getRun(t, &restarted); num(run["sequence"]) != 1 {
		t.Fatalf("backfilled a missed slot: %v", run)
	}

	currentTime = evening
	tick(t, &restarted, 1)
	if run := getRun(t, &restarted); num(run["sequence"]) != 2 || run["trigger"] != "DriftCheck" || run["scheduledFor"] != evening.Format(time.RFC3339) {
		t.Fatalf("next local-time slot did not schedule a drift check: %v", run)
	}
}

func TestPeriodicDiagnosticSeparatesDueTimeFromReservation(t *testing.T) {
	r, _ := fixture(t)
	now := fixed
	r.Now = func() time.Time { return now }
	change(t, r, "reconciliation", M{"driftCheckInterval": "45s"})
	tick(t, r, 3)
	if run := getRun(t, r); run["scheduledFor"] != nil || run["triggerSchedule"] != nil {
		t.Fatalf("GitOps attempt must not inherit periodic diagnostic fields: %v", run)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 1)
	now = fixed.Add(time.Minute)
	tick(t, r, 1)
	wantSlot := fixed.Add(45 * time.Second).Format(time.RFC3339)
	wantReserved := now.Format(time.RFC3339)
	if run := getRun(t, r); run["scheduledFor"] != wantSlot || run["scheduledAt"] != wantReserved || run["triggerSchedule"] != "Interval" {
		t.Fatalf("expected slot %s vs reservation %s: %v", wantSlot, wantReserved, run)
	}
	restarted := *r
	tick(t, &restarted, 2)
	if run := getRun(t, &restarted); run["scheduledFor"] != wantSlot || run["scheduledAt"] != wantReserved {
		t.Fatalf("lost persisted timing after restart: %v", run)
	}
}
