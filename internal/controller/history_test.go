package controller

import (
	"fmt"
	"k8s.io/apimachinery/pkg/types"
	"strings"
	"testing"
	"time"
)

func TestBoundedAttemptReceipts(t *testing.T) {
	now := time.Date(2026, 12, 30, 12, 0, 0, 0, time.UTC)
	r := &Reconciler{Now: func() time.Time { return now }}
	r.Platform.History.Enabled = true
	o := StackObject()
	o.SetUID("one")
	o.SetName("iacsc-database-abc")
	labels := map[string]string{}
	for _, k := range []string{"uid", "name", "childID", "templateVersion", "templateCommit", "templateDigest", "renderDigest"} {
		labels[ownerPrefix+k] = "pin"
	}
	o.SetAnnotations(labels)
	status := M{}
	o.Object["status"] = status
	for i := int64(1); i <= 17; i++ {
		run := M{"sequence": i, "intent": M{"inputs": M{"key": "SECRET_CANARY"}, "operation": "apply"}, "workflowUID": "native", "authorization": "SECRET_CANARY", "closure": "Confirmed", "finishedAt": r.stamp(), "reason": "Verified", "result": "Ready"}
		r.recordReceipt(o, status, run, false)
		// Recovering a repeated observation must not duplicate or renew a receipt.
		delete(run, "historyRecorded")
		r.recordReceipt(o, status, run, false)
		now = now.Add(time.Minute)
	}
	h := obj(status["executionHistory"])
	items := arr(h["items"])
	if len(items) != 16 || obj(items[0])["id"] != "run-17" || num(h["evictedThrough"]) != 1 || strings.Contains(canonical(h), "SECRET_CANARY") || len(canonical(h)) > maxHistoryBytes {
		t.Fatal(h)
	}
	q := M{"uid": "q", "phase": "Blocked", "closure": "Unknown", "finishedAt": r.stamp()}
	freezeParent(o, q)
	r.recordReceipt(o, status, q, true)
	item := obj(arr(h["items"])[0])
	if item["finishedAt"] != nil || item["id"] != "check-q" || obj(item["composition"])["uid"] != "pin" {
		t.Fatal(item)
	}
	now = now.Add(7 * 24 * time.Hour)
	if _, dirty := r.historyDeadline(o); !dirty || len(arr(h["items"])) != 0 {
		t.Fatal(h)
	}
	r.recordReceipt(o, status, q, true)
	if len(arr(h["items"])) != 0 {
		t.Fatal("resurrection")
	}
	o.SetUID(types.UID("two"))
	r.historyDeadline(o)
	if status["executionHistory"] != nil {
		t.Fatal("inherited old history")
	}
}
func TestHistoryBytes(t *testing.T) {
	r := &Reconciler{}
	r.Platform.History = HistoryConfig{Enabled: true, MaxEntries: 32}
	o := StackObject()
	o.SetUID("u")
	s := M{}
	for i := 1; i <= 33; i++ {
		r.recordReceipt(o, s, M{"uid": fmt.Sprint(i), "composition": M{"name": strings.Repeat("a", 1700)}}, true)
	}
	h := obj(s["executionHistory"])
	if len(canonical(h)) > maxHistoryBytes || len(arr(h["items"])) >= 32 {
		t.Fatal("byte limit")
	}
}

func TestHistoryThroughReconciler(t *testing.T) {
	r, _ := fixture(t)
	r.Platform.History.Enabled = true
	tick(t, r, 3)
	w := current(t, r)
	w.SetUID("native")
	if err := r.Update(t.Context(), w); err != nil {
		t.Fatal(err)
	}
	workflowStatus(t, r, "Succeeded", "", "NoChanges", "")
	tick(t, r, 4)
	h := obj(obj(getStack(t, r).Object["status"])["executionHistory"])
	if len(arr(h["items"])) != 1 || obj(arr(h["items"])[0])["closure"] != "Confirmed" || strings.Contains(canonical(h), "arbitrary-value") {
		t.Fatal(h)
	}
}
