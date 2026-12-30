package controller

import (
	"context"
	"fmt"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"regexp"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"strings"
	"time"
)

const ownerPrefix = "iacstack.io/composition-"
const maxHistoryBytes = 48 << 10

var safeIdentifier = regexp.MustCompile("^[a-zA-Z0-9_.:-]{1,253}$")

func fields(m M, keys ...string) M {
	out := M{}
	for _, k := range keys {
		if v, ok := m[k]; ok && v != nil {
			out[k] = v
		}
	}
	return out
}

func freezeParent(o *unstructured.Unstructured, run M) {
	a := o.GetAnnotations()
	if !strings.HasPrefix(o.GetName(), "iacsc-") || a[ownerPrefix+"uid"] == "" {
		return
	}
	parent := M{"namespace": o.GetNamespace()}
	for _, key := range []string{"uid", "name", "childID", "templateVersion", "templateCommit", "templateDigest", "renderDigest"} {
		v := a[ownerPrefix+key]
		if !safeIdentifier.MatchString(v) {
			return
		}
		parent[key] = v
	}
	run["composition"] = parent
}

func (h HistoryConfig) limits() (int, time.Duration) {
	n, hrs := h.MaxEntries, h.MaxAgeHours
	if n == 0 {
		n = 16
	}
	if hrs == 0 {
		hrs = 168
	}
	return n, time.Duration(hrs) * time.Hour
}

// Receipts are projections, never a source of retry or claim authority.
func makeReceipt(run M, check bool) M {
	item := fields(run, "sequence", "attempt", "trigger", "origin", "intentHash", "scheduledAt", "startedAt", "finishedAt", "observationEndedAt", "reason", "closure", "composition", "nativePhase")
	intent, profile := obj(run["intent"]), obj(run["integration"])
	item["generation"] = intent["generation"]
	item["operation"] = intent["operation"]
	item["id"] = fmt.Sprintf("run-%d", num(run["sequence"]))
	item["outcome"] = run["result"]
	if run["requestResultReason"] != nil {
		item["reason"] = run["requestResultReason"]
	}
	if v := str(intent["revisionAnnotation"]); v != "" {
		item["revision"] = intentDigest(v)
	}
	if v := str(obj(run["resolvedSource"])["reference"]); v != "" {
		if commitPattern.MatchString(v) {
			item["resolvedRevision"] = v
		} else {
			item["resolvedRevision"] = "sha256:" + intentDigest(v)
		}
	}
	for _, key := range []string{"runRequest", "retryRequest", "reconcileRequest"} {
		if q := obj(run[key]); q["uid"] != nil {
			item["requestRef"] = M{"kind": "IaCStack" + strings.ToUpper(key[:1]) + key[1:], "uid": q["uid"], "name": q["name"]}
		}
	}
	if check {
		item["operation"] = "Check"
		item["id"] = "check-" + str(run["uid"])
		item["outcome"] = run["phase"]
		item["requestRef"] = M{"kind": "IaCStackCheckRequest", "name": run["name"], "uid": run["uid"]}
		item["generation"] = run["generation"]
		item["baseSequence"] = run["baseSequence"]
		item["scheduledAt"] = run["acceptedAt"]
	}
	engine := fallback(str(profile["engine"]), "argo")
	kind, version := "Workflow", "argoproj.io/v1alpha1"
	if engine == "tekton" {
		kind, version = "PipelineRun", "tekton.dev/v1"
	}
	item["engine"] = engine
	item["integrationDigest"] = intentDigest(profile)
	if uid := str(run["workflowUID"]); uid != "" {
		item["nativeRef"] = M{"kind": kind, "apiVersion": version, "namespace": profile["namespace"], "name": run["workflow"], "uid": uid}
	}
	if approval := obj(run["acceptedApproval"]); approval["recordUID"] != nil && approval["workflowUID"] == run["workflowUID"] {
		item["approvalRef"] = M{"uid": approval["recordUID"], "decision": approval["decision"]}
		if digest := str(approval["reviewDigest"]); digest != "" {
			item["evidenceRefs"] = []any{M{"type": "Review", "id": approval["recordUID"], "digest": digest}}
		}
	}
	if item["closure"] != "Confirmed" {
		delete(item, "finishedAt")
	}
	for k, v := range item {
		if v == nil {
			delete(item, k)
		}
	}
	return item
}

func (r *Reconciler) recordReceipt(o *unstructured.Unstructured, status M, run M, check bool) {
	if !r.Platform.History.Enabled || run["historyRecorded"] != nil || o.GetUID() == "" {
		return
	}
	if check && run["uid"] == nil || !check && (num(run["sequence"]) < 1 || attemptEnd(run) == "") {
		return
	}
	now := r.clock().UTC()
	n, ttl := r.Platform.History.limits()
	h := obj(status["executionHistory"])
	if h["stackUID"] != string(o.GetUID()) {
		h = M{"schema": "iacstack.io/history/v1", "stackUID": string(o.GetUID()), "coverageStartedAt": r.stamp(), "nextOrdinal": int64(1)}
	}
	item := makeReceipt(run, check)
	run["historyRecorded"] = item["id"]
	for _, prev := range arr(h["items"]) {
		if obj(prev)["id"] == item["id"] {
			prior := obj(prev)
			for _, key := range []string{"reason", "outcome", "closure", "intentHash", "operation"} {
				if prior[key] != nil && prior[key] != item[key] {
					h["partial"] = true
					h["reason"] = "HistoryGap"
					break
				}
			}
			return
		}
	}
	ord := num(h["nextOrdinal"])
	h["nextOrdinal"] = ord + 1
	item["ordinal"] = ord
	item["recordedAt"] = now.Format(time.RFC3339Nano)
	item["expiresAt"] = now.Add(ttl).Format(time.RFC3339Nano)
	if len(canonical(item)) > 3072 {
		item = fields(item, "id", "ordinal", "operation", "sequence", "closure", "reason", "engine", "recordedAt", "expiresAt")
		item["partial"] = true
		h["partial"] = true
	}
	h["items"] = append([]any{item}, arr(h["items"])...)
	for len(arr(h["items"])) > n || len(canonical(h)) > maxHistoryBytes {
		items := arr(h["items"])
		if len(items) == 0 {
			break
		}
		h["evictedThrough"] = obj(items[len(items)-1])["ordinal"]
		h["items"] = items[:len(items)-1]
	}
	status["executionHistory"] = h
}

func (r *Reconciler) historyTransition(o *unstructured.Unstructured, old, next M) {
	if !r.Platform.History.Enabled {
		return
	}
	run, prior := obj(next["execution"]), obj(old["execution"])
	if run["sequence"] != prior["sequence"] {
		if r.Platform.Composition.Enabled {
			freezeParent(o, run)
		}
		if request := obj(next["lastReconcileRequest"]); request["workflow"] != nil && request["workflow"] == run["workflow"] {
			run["reconcileRequest"] = fields(request, "name", "uid")
		}
	}
	if attemptEnd(run) != "" && (attemptEnd(prior) == "" || prior["sequence"] != run["sequence"]) {
		r.recordReceipt(o, next, run, false)
	}
}

// Trim independently of new attempts. The next deadline caps scheduler sleeps.
func (r *Reconciler) historyDeadline(o *unstructured.Unstructured) (time.Duration, bool) {
	h := obj(obj(o.Object["status"])["executionHistory"])
	if !r.Platform.History.Enabled || len(h) == 0 {
		return 0, false
	}
	if h["stackUID"] != string(o.GetUID()) {
		delete(obj(o.Object["status"]), "executionHistory")
		return 0, true
	}
	now := r.clock()
	var delay time.Duration
	var keep []any
	for _, v := range arr(h["items"]) {
		it := obj(v)
		until, err := time.Parse(time.RFC3339Nano, str(it["expiresAt"]))
		if err != nil || !until.After(now) {
			h["evictedThrough"] = max(num(h["evictedThrough"]), num(it["ordinal"]))
			continue
		}
		keep = append(keep, v)
		if delay == 0 || until.Sub(now) < delay {
			delay = until.Sub(now)
		}
	}
	if len(keep) == len(arr(h["items"])) {
		return delay, false
	}
	h["items"] = append([]any{}, keep...)
	return delay, true
}
func shorterWait(result *ctrl.Result, delay time.Duration) {
	if delay > 0 && !result.Requeue && (result.RequeueAfter <= 0 || delay < result.RequeueAfter) {
		result.RequeueAfter = delay
	}
}

func (r *Reconciler) saveStatus(ctx context.Context, o *unstructured.Unstructured) error {
	err := r.Status().Update(ctx, o)
	if apierrors.IsRequestEntityTooLargeError(err) {
		status := obj(o.Object["status"])
		if status["executionHistory"] != nil && r.Platform.History.Enabled {
			live := stackObject()
			if readErr := r.Reader.Get(ctx, client.ObjectKeyFromObject(o), live); readErr != nil {
				return readErr
			}
			if live.GetUID() != o.GetUID() || live.GetResourceVersion() != o.GetResourceVersion() {
				return err
			}
			// Only retry a definitive size refusal on the same resourceVersion.
			status["executionHistory"] = M{"schema": "iacstack.io/history/v1", "stackUID": string(o.GetUID()), "partial": true, "reason": "HistoryGap", "nextOrdinal": obj(status["executionHistory"])["nextOrdinal"]}
			err = r.Status().Update(ctx, o)
			if err == nil {
				historyGaps.Inc()
			}
			return err
		}
	}
	return err
}

func freezeCheck(s *unstructured.Unstructured, record, run, caps M) {
	freezeParent(s, record)
	record["integration"] = fields(obj(run["integration"]), "engine", "namespace")
	record["baseSequence"] = run["sequence"]
	record["intentHash"] = caps["intentHash"]
	record["generation"] = s.GetGeneration()
	record["resolvedSource"] = fields(obj(run["resolvedSource"]), "reference")
}
