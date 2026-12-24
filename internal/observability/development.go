package observability

import (
	"context"
	"strings"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/prometheus/client_golang/prometheus"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type emitGauge func(string, float64, ...string)

// Only the observed binding can identify an engine. A default alias or
// capabilities entry can refer to a different, newer integration.
func observedEngine(binding Data) string {
	switch binding["engine"] {
	case "tekton":
		if binding["kind"] == "PipelineRun" && binding["apiVersion"] == "tekton.dev/v1" {
			return "tekton"
		}
	case "argo", nil, "":
		if binding["kind"] == "Workflow" && binding["apiVersion"] == "argoproj.io/v1alpha1" || binding["kind"] == nil && binding["apiVersion"] == nil && stringValue(binding["templateRef"]) != "" {
			return "argo"
		}
	}
	return "unknown"
}

func (c *HealthCollector) projections(o *unstructured.Unstructured, h Health, emit emitGauge) {
	if c.DriftConfigured != nil {
		if value, known := c.DriftConfigured(o); known {
			emit("drift_monitoring_configured", flag(value), h.Namespace, h.Stack)
		}
	}
	run := object(object(o.Object["status"])["execution"])
	intent := object(run["intent"])
	engine := "unknown"
	bound := o.GetUID() != "" && intent["uid"] == string(o.GetUID())
	if bound {
		engine = observedEngine(object(run["integration"]))
	}
	emit("execution_engine", 1, h.Namespace, h.Stack, engine)
	condition := selectedCondition(o)
	if condition == nil || condition.ObservedGeneration != o.GetGeneration() || boolean(intent["deleting"]) != !o.GetDeletionTimestamp().IsZero() || !bound || !h.Current || o.GetGeneration() < 1 || integer(intent["generation"]) != o.GetGeneration() || stringValue(intent["revisionAnnotation"]) != o.GetAnnotations()[api.RevisionAnnotation] {
		return
	}
	if eligible, ok := run["retryEligible"].(bool); ok && run["retryBlockedReason"] != "EvidenceUnavailable" {
		emit("retry_eligible", flag(eligible), h.Namespace, h.Stack)
	}
	raw := stringValue(run["nextAllowedWindow"])
	if h.Reason == "WaitingForDriftRemediationWindow" && h.Condition == "ExecutionWaiting" && strings.HasSuffix(raw, "Z") {
		if stamp, err := time.Parse(time.RFC3339Nano, raw); err == nil && stamp.Unix() > 0 {
			emit("next_remediation_window_timestamp_seconds", float64(stamp.Unix())+float64(stamp.Nanosecond())/1e9, h.Namespace, h.Stack)
		}
	}
}

// Reading the Check informer is independent of the stack cache. On a failed
// read omit the whole family. Only synthesize zeros for a known namespace
// after a successful read, using the same scoping as RunRequest.
type CheckRequestCollector struct {
	reader    client.Reader
	namespace string
	count     *prometheus.Desc
}

func NewCheckRequestCollector(reader client.Reader, namespace string) *CheckRequestCollector {
	return &CheckRequestCollector{reader: reader, namespace: namespace, count: prometheus.NewDesc("iacstack_check_requests", "Retained checks by phase. Missing if the request cache is unavailable.", []string{"namespace", "phase"}, nil)}
}
func (c *CheckRequestCollector) Describe(ch chan<- *prometheus.Desc) { ch <- c.count }
func (c *CheckRequestCollector) Collect(ch chan<- prometheus.Metric) {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	list := &unstructured.UnstructuredList{}
	list.SetGroupVersionKind(api.GroupVersion.WithKind("IaCStackCheckRequestList"))
	if err := c.reader.List(ctx, list, client.InNamespace(c.namespace)); err != nil {
		return
	}
	counts := map[string]map[string]float64{}
	ensure := func(ns string) {
		if ns != "" && counts[ns] == nil {
			counts[ns] = map[string]float64{"Pending": 0, "Waiting": 0, "Accepted": 0, "Running": 0, "Succeeded": 0, "Failed": 0, "Blocked": 0, "Rejected": 0, "Expired": 0, "Cancelled": 0, "Unknown": 0}
		}
	}
	ensure(c.namespace)
	for i := range list.Items {
		q := &list.Items[i]
		ns := q.GetNamespace()
		if ns == "" {
			continue
		}
		ensure(ns)
		phase := stringValue(object(q.Object["status"])["phase"])
		if phase == "" {
			phase = "Pending"
		}
		if _, ok := counts[ns][phase]; !ok {
			phase = "Unknown"
		}
		counts[ns][phase]++
	}
	for ns, phases := range counts {
		for phase, count := range phases {
			ch <- prometheus.MustNewConstMetric(c.count, prometheus.GaugeValue, count, ns, phase)
		}
	}
}
