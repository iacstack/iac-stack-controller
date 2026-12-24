package controller

import (
	"context"
	"testing"
	"time"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
)

func TestWindowCalendar(t *testing.T) {
	w := []Window{{"night", nil, "allow", "0 22 * * *", "4h", "America/Sao_Paulo"}, {"freeze", []string{"prod"}, "deny", "0 0 * * *", "30m", "America/Sao_Paulo"}}
	c, err := CompileWindows(w)
	if err != nil {
		t.Fatal(err)
	}
	for _, v := range []struct {
		hour, min int
		open      bool
	}{{0, 59, false}, {1, 0, true}, {3, 0, false}, {3, 30, true}, {5, 0, false}} {
		now := fixed.Add(time.Duration(v.hour)*time.Hour + time.Duration(v.min)*minute)
		got, edge := c.scoped("prod").evaluate(now)
		if got != v.open || !edge.After(now) {
			t.Fatal(now, got, edge)
		}
	}
	if ok, _ := c.scoped("dev").evaluate(fixed.Add(3 * time.Hour)); !ok {
		t.Fatal("scope")
	}
	w[0].TimeZone = "Local"
	if _, err := CompileWindows(w); err == nil {
		t.Fatal("invalid timezone accepted")
	}
}
func TestWindowOrigins(t *testing.T) {
	for _, s := range []string{"OnDemand", "RunRequest", "GitOps", "DriftCheck"} {
		if periodic(M{"trigger": "ManualRetry", "origin": s, "intent": M{"operation": "apply"}}) != (s == "DriftCheck") {
			t.Fatal(s)
		}
	}
}

func TestNextAllowedWindow(t *testing.T) {
	for _, v := range []struct {
		name, when, expected string
		windows              []Window
	}{
		{"deny intersection", "2026-01-01T23:30:00Z", "2026-01-02T01:30:00Z", []Window{
			{"global", nil, "allow", "0 22 * * *", "5h", "UTC"},
			{"tenant", []string{"prod"}, "allow", "0 1 * * *", "1h", "UTC"},
			{"freeze", nil, "deny", "0 0 * * *", "90m", "UTC"}}},
		{"DST skipped hour", "2026-03-08T06:00:00Z", "2026-03-09T06:00:00Z", []Window{{"night", nil, "allow", "0 2 * * *", "1h", "America/New_York"}}},
		{"DST repeated hour", "2026-11-01T05:40:00Z", "2026-11-01T06:00:00Z", []Window{{"night", nil, "allow", "0 1 * * *", "30m", "America/New_York"}}},
		{"indefinite deny", "2026-01-01T23:30:00Z", "", []Window{{"deny", nil, "deny", "* * * * *", "2m", "UTC"}}},
	} {
		t.Run(v.name, func(t *testing.T) {
			c, err := CompileWindows(v.windows)
			if err != nil {
				t.Fatal(err)
			}
			now, _ := time.Parse(time.RFC3339, v.when)
			at, _ := c.nextOpen(now)
			if v.expected == "" && at.IsZero() {
				return
			}
			if at.UTC().Format(time.RFC3339) != v.expected {
				t.Fatal(at)
			}
		})
	}
}

func TestWindowClaimBoundary(t *testing.T) {
	for _, early := range []bool{false, true} {
		r, _ := fixture(t)
		a := r.Engines[r.DefaultWorkflow].(*argo.Adapter)
		a.Config.Contract.ControllerClaim = true
		r.Windows, _ = CompileWindows([]Window{{"short", nil, "allow", "0 0 * * *", "1m", "UTC"}})
		tick(t, r, 3)
		w := current(t, r)
		w.SetUID("exec")
		if err := r.Update(context.Background(), w); err != nil {
			t.Fatal(err)
		}
		o := getStack(t, r)
		run := obj(obj(o.Object["status"])["execution"])
		run["trigger"] = "ManualRetry"
		run["origin"] = "DriftCheck"
		if err := r.Status().Update(context.Background(), o); err != nil {
			t.Fatal(err)
		}
		workflowStatus(t, r, "Running", "Running", "", "plan")
		tick(t, r, 2)
		run = getRun(t, r)
		req, err := requestFor(run)
		if err != nil {
			t.Fatal(err)
		}
		grant := obj(run["grant"])
		if grant["expiresAt"] != fixed.Add(minute).Format(time.RFC3339) {
			t.Fatal(grant)
		}
		q := ex.Object("IaCStackClaim")
		q.SetNamespace(o.GetNamespace())
		q.SetName("claim-" + req.Workflow)
		q.SetUID("claim-uid")
		spec := ex.RequestSpec(req, "exec")
		spec["authorization"] = "plan"
		spec["grantID"] = grant["id"]
		q.Object["spec"] = spec
		if err := r.Create(context.Background(), q); err != nil {
			t.Fatal(err)
		}
		if early {
			tick(t, r, 1)
		}
		r.Now = func() time.Time { return fixed.Add(minute) }
		tick(t, r, 1)
		s := obj(getStack(t, r).Object["status"])
		run = obj(s["execution"])
		if early {
			if !claimed(s, run) || yes(run["cancelling"]) || run["phase"] != "Applying" {
				t.Fatal(run)
			}
		} else if s["claim"] != nil || !yes(run["cancelling"]) || reason(t, r) != windowWait || run["nextAllowedWindow"] != "2026-01-02T00:00:00Z" {
			t.Fatal(run)
		}
	}
}
