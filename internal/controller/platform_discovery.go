package controller

import (
	"context"
	"slices"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	core "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/metrics"
)

var compositionTransitions = prometheus.NewCounterVec(prometheus.CounterOpts{Name: "iacstack_composition_status_writes_total", Help: "Committed parent status writes by bounded phase and reason."}, []string{"phase", "reason"})
var historyGaps = prometheus.NewCounter(prometheus.CounterOpts{Name: "iacstack_history_gaps_total", Help: "Reduced status writes after a confirmed size rejection."})

func (r *Reconciler) registerPlatformMetrics() {
	if r.Platform.Composition.Enabled {
		metrics.Registry.MustRegister(compositionTransitions)
	}
	if r.Platform.History.Enabled {
		metrics.Registry.MustRegister(historyGaps)
	}
}

func liveResource(ctx context.Context, r client.Reader, version, kind, name string) *unstructured.Unstructured {
	o := &unstructured.Unstructured{}
	o.SetAPIVersion(version)
	o.SetKind(kind)
	if err := r.Get(ctx, client.ObjectKey{Name: name}, o); err != nil || !o.GetDeletionTimestamp().IsZero() {
		return nil
	}
	return o
}

// Bind the entire live policy (rules, scope, actor checks and failure mode)
// to the reviewed install. An unscoped Deny binding must cover it.
func (r *Reconciler) protected(ctx context.Context, parent *unstructured.Unstructured) bool {
	cfg := r.Platform.Composition
	const group = "admissionregistration.k8s.io/v1"
	policy := liveResource(ctx, r.Reader, group, "ValidatingAdmissionPolicy", cfg.Policy)
	binding := liveResource(ctx, r.Reader, group, "ValidatingAdmissionPolicyBinding", cfg.Policy)
	if policy == nil || binding == nil || !equal(binding.Object["spec"], M{"policyName": cfg.Policy, "validationActions": []any{"Deny"}}) {
		return false
	}
	spec := obj(policy.Object["spec"])
	if spec["failurePolicy"] != "Fail" || intentDigest(spec) != cfg.PolicyDigest {
		return false
	}
	status := obj(policy.Object["status"])
	if num(status["observedGeneration"]) != policy.GetGeneration() {
		return false
	}
	if parent != nil {
		born := parent.GetCreationTimestamp().Time
		if born.Before(policy.GetCreationTimestamp().Time) || born.Before(binding.GetCreationTimestamp().Time) {
			return false
		}
	}
	return true
}

type platformPublisher struct {
	r *Reconciler
	m ctrl.Manager
}

func (*platformPublisher) NeedLeaderElection() bool { return true }
func (p *platformPublisher) Start(ctx context.Context) error {
	if !p.m.GetCache().WaitForCacheSync(ctx) {
		return nil
	}
	timer := time.NewTicker(time.Minute)
	defer timer.Stop()
	for {
		if err := p.r.publishCapabilities(ctx); err != nil {
			ctrl.LoggerFrom(ctx).Error(err, "capability projection unavailable")
		}
		select {
		case <-ctx.Done():
			return nil
		case <-timer.C:
		}
	}
}

func (r *Reconciler) installed(ctx context.Context, name string, fields ...string) bool {
	crd := liveResource(ctx, r.Reader, "apiextensions.k8s.io/v1", "CustomResourceDefinition", name+".iacstack.io")
	if crd == nil {
		return false
	}
	established := false
	for _, v := range arr(obj(crd.Object["status"])["conditions"]) {
		if obj(v)["type"] == "Established" && obj(v)["status"] == "True" {
			established = true
		}
	}
	if !established {
		return false
	}
	seen := map[string]bool{}
	for _, raw := range arr(obj(crd.Object["spec"])["versions"]) {
		v := obj(raw)
		if !yes(v["served"]) {
			continue
		}
		schema := obj(obj(v["schema"])["openAPIV3Schema"])
		props := obj(obj(obj(schema["properties"])["status"])["properties"])
		for _, key := range fields {
			if props[key] == nil {
				return false
			}
		}
		spec := obj(obj(obj(schema["properties"])["spec"])["properties"])
		if name == "iacstackcheckrequests" {
			versions := arr(obj(obj(obj(spec["upstream"])["properties"])["version"])["enum"])
			if !slices.Contains(versions, any("v2")) {
				return false
			}
		}
		if props["outputContractV2"] != nil && slices.Contains(fields, "outputContractV2") {
			if obj(obj(obj(spec["dependsOn"])["items"])["properties"])["checkOutputKeys"] == nil {
				return false
			}
		}
		seen[str(v["name"])] = true
	}
	return seen["v1alpha1"] && (name == "iacstackcompositions" || seen["v1beta1"])
}
func (r *Reconciler) publishCapabilities(ctx context.Context) error {
	p := r.Platform
	cm := &core.ConfigMap{}
	if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: p.Namespace, Name: "iacstack-capabilities"}, cm); err != nil {
		return err
	}
	caps := M{"schema": "iacstack.io/capabilities/v1", "controllerVersion": "v0.9.0", "configRevision": p.Revision, "history": "disabled", "outputContracts": "disabled", "composition": "disabled", "catalog": "disabled", "readyUntil": r.clock().Add(180 * time.Second).Format(time.RFC3339)}
	if p.History.Enabled && r.installed(ctx, "iacstacks", "executionHistory") {
		caps["history"] = "v1"
	}
	if p.OutputContracts.Enabled && r.installed(ctx, "iacstacks", "outputContractV2", "dependencyImpactV2") && r.installed(ctx, "iacstackcheckrequests") {
		caps["outputContracts"] = "v2"
	}
	if p.Composition.Enabled && r.installed(ctx, "iacstackcompositions", "children") && r.installed(ctx, "iacstacks") && r.protected(ctx, nil) {
		caps["composition"] = "v1alpha1"
		caps["catalog"] = "v1"
	}
	cm.Data = map[string]string{"capabilities.json": canonical(caps)}
	return r.Update(ctx, cm)
}
