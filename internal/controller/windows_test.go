package controller

import (
	"testing"
	"time"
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
