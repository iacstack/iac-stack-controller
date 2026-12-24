package controller

import (
	"fmt"
	"slices"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
)

type Window struct {
	Name       string   `json:"name"`
	Namespaces []string `json:"namespaces,omitempty"`
	Kind       string   `json:"kind"`
	Cron       string   `json:"cron"`
	Duration   string   `json:"duration"`
	TimeZone   string   `json:"timeZone"`
}

type rule struct {
	Window
	schedule driftSchedule
	length   time.Duration
}

type Calendar []rule

func CompileWindows(windows []Window) (Calendar, error) {
	var rules Calendar
	names := map[string]bool{}
	if len(windows) > 32 {
		return nil, fmt.Errorf("maximum of 32 drift windows")
	}
	for _, w := range windows {
		s, err := newDriftSchedule("", &api.DriftCheckSchedule{Cron: w.Cron, TimeZone: w.TimeZone})
		d, de := time.ParseDuration(w.Duration)
		if err != nil || de != nil || d < time.Minute || d > 7*24*time.Hour || validName("window", w.Name, false) != nil || names[w.Name] || (w.Kind != "allow" && w.Kind != "deny") || s.calendar.Next(time.Now()).IsZero() {
			return nil, fmt.Errorf("invalid drift window %q", w.Name)
		}
		for _, ns := range w.Namespaces {
			if err := validName("window namespace", ns, true); err != nil {
				return nil, err
			}
		}
		names[w.Name] = true
		rules = append(rules, rule{w, s, d})
	}
	return rules, nil
}

func (c Calendar) scoped(ns string) Calendar {
	var out Calendar
	for _, w := range c {
		if len(w.Namespaces) == 0 || slices.Contains(w.Namespaces, ns) {
			out = append(out, w)
		}
	}
	return out
}

// Last opening in (now-duration, now]. Binary search bounds work even for
// minute schedules with long overlapping windows and during DST folds.
func (w rule) active(now time.Time) (bool, time.Time) {
	next := w.schedule.calendar.Next
	lo := now.Add(-w.length)
	first := next(lo)
	if first.IsZero() || first.After(now) {
		return false, first
	}
	hi := now
	for hi.Sub(first) >= minute {
		mid := first.Add(hi.Sub(first) / 2)
		t := next(mid)
		if t.IsZero() || t.After(now) {
			hi = mid
		} else {
			first = t
		}
	}
	return true, first.Add(w.length)
}

// Union within each allow scope, intersection across global/namespace.
// Return a conservative boundary. A grant never crosses an unchecked edge.
func (c Calendar) evaluate(now time.Time) (bool, time.Time) {
	var required, allowed [2]bool
	var denied bool
	var edge time.Time
	for _, w := range c {
		on, t := w.active(now)
		if !t.IsZero() && (edge.IsZero() || t.Before(edge)) {
			edge = t
		}
		if w.Kind == "deny" {
			denied = denied || on
			continue
		}
		scope := 0
		if len(w.Namespaces) > 0 {
			scope = 1
		}
		required[scope] = true
		allowed[scope] = allowed[scope] || on
	}
	return !denied && (!required[0] || allowed[0]) && (!required[1] || allowed[1]), edge
}

func (c Calendar) nextOpen(at time.Time) (time.Time, time.Time) {
	first := at
	for i := 0; i < 64 && !at.IsZero(); i++ {
		ok, edge := c.evaluate(at)
		if ok {
			return at, at
		}
		at = edge
	}
	return time.Time{}, first
}

func origin(run M) string {
	if s := str(run["origin"]); s != "" {
		return s
	}
	return str(run["trigger"])
}
func periodic(run M) bool {
	if obj(run["intent"])["operation"] != "apply" || len(obj(run["runRequest"])) > 0 {
		return false
	}
	switch origin(run) {
	case "DriftCheck", "Retry", "ManualRetry", "DependencyReady":
		return true // ambiguous pre-upgrade retry
	}
	return false
}

const windowWait = "WaitingForDriftRemediationWindow"
