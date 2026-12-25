package controller

import (
	"testing"
	"time"
)

func TestDriftObservationCadence(t *testing.T) {
	s := stackObject()
	s.SetUID("uid")
	s.SetGeneration(1)
	s.Object["spec"] = M{"reconciliation": M{"driftCheckInterval": "1h"}}
	step := func(id string, h int) M {
		now := fixed.Add(time.Duration(h) * time.Hour)
		v := reduceDrift(s, "Check", id, "Detected", now.Format(time.RFC3339), now.Format(time.RFC3339), now)
		s.Object["status"] = M{"driftObservation": v}
		return v
	}
	first := step("a", 0)
	next := step("b", 1)
	if !yes(next["continuity"]) || first["firstDetectedAt"] != next["firstDetectedAt"] {
		t.Fatal(next)
	}
	if !equal(step("b", 2), next) || !equal(step("old", 0), next) {
		t.Fatal("duplicate or late receipt")
	}
	if yes(step("c", 3)["continuity"]) {
		t.Fatal("missed tick")
	}
	s.SetGeneration(2)
	if yes(step("d", 4)["continuity"]) {
		t.Fatal("generation change")
	}
}
