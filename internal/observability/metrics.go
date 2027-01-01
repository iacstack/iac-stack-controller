package observability

import (
	"context"
	"github.com/iacstack/iac-stack-controller/internal/summary"
	"time"

	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	"github.com/prometheus/client_golang/prometheus"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// HealthCollector reads the existing informer cache at scrape time. No new
// watches, external collector, API calls per stack, or mutable gauge cache.
type HealthCollector struct {
	DriftConfigured func(*unstructured.Unstructured) (bool, bool)
	reader          client.Reader
	namespace       string
	descriptors     map[string]*prometheus.Desc
}

func NewHealthCollector(reader client.Reader, namespace string) *HealthCollector {
	c := &HealthCollector{reader: reader, namespace: namespace, descriptors: map[string]*prometheus.Desc{}}
	add := func(name, help string, labels ...string) {
		c.descriptors[name] = prometheus.NewDesc("iacstack_"+name, help, labels, nil)
	}
	add("stack_state", "Current fleet classification; unknown for absent or stale conditions.", "namespace", "stack", "state")
	add("policy_decision", "Bound current-attempt policy diagnostic; Unknown is not an error or authorization.", "namespace", "stack", "decision")
	add("approval_wait_start_timestamp_seconds", "First persisted observation of the current managed approval wait; absent if unknown.", "namespace", "stack")
	add("resource_health_available", "Whether the resource health cache was readable.")
	add("condition", "Current persisted condition and bounded reason.", "namespace", "stack", "condition", "reason")
	add("execution_phase", "Current persisted execution phase.", "namespace", "stack", "phase")
	add("execution_active", "One if an unfinished execution is recorded.", "namespace", "stack")
	add("suspended", "One if the stack is suspended.", "namespace", "stack")
	add("observed_generation_current", "One if status observes the current generation.", "namespace", "stack")
	add("drift_window_waiting", "Whether periodic drift remediation is waiting for a window.", "namespace", "stack")
	add("drift_observation_state", "Latest bound drift evidence. Unknown includes interrupted coverage.", "namespace", "stack", "state")
	add("drift_observation_since_timestamp_seconds", "First confirmed detection in an uninterrupted episode.", "namespace", "stack")
	add("drift_observation_last_timestamp_seconds", "Last confirmed detection in an uninterrupted episode.", "namespace", "stack")
	add("drift_monitoring_configured", "Configured periodic drift monitoring, independent of suspension. Absent for invalid intent.", "namespace", "stack")
	add("retry_eligible", "Controller observation of delegated retry eligibility, absent if unknown or stale.", "namespace", "stack")
	add("next_remediation_window_timestamp_seconds", "Next observed UTC opening for deferred periodic remediation.", "namespace", "stack")
	add("execution_engine", "Observed execution binding, or unknown.", "namespace", "stack", "engine")
	add("drift_detected", "Current validated drift, absent for unknown evidence.", "namespace", "stack")
	add("drift_pending", "Raw remediation latch. See drift_observation_state for current evidence.", "namespace", "stack")
	add("last_check_timestamp_seconds", "Last completed execution timestamp.", "namespace", "stack")
	add("last_success_timestamp_seconds", "Last confirmed successful apply reconciliation.", "namespace", "stack")
	add("last_drift_timestamp_seconds", "Last reported drift timestamp.", "namespace", "stack")
	add("execution_scheduled_timestamp_seconds", "Time the current attempt was scheduled.", "namespace", "stack")
	add("retry_attempts", "Retry attempt number for the recorded execution.", "namespace", "stack")
	add("active_executions", "Number of stacks with unfinished executions.")
	add("blocked_executions", "Number of stacks with a current blocked condition.")
	add("waiting_executions", "Number of current executions observed waiting.", "kind")
	add("oldest_wait_timestamp_seconds", "Oldest recorded ExecutionWaiting condition transition timestamp; absent when unknown.", "kind")
	return c
}

func (c *HealthCollector) Describe(ch chan<- *prometheus.Desc) {
	for _, d := range c.descriptors {
		ch <- d
	}
}

func (c *HealthCollector) Collect(ch chan<- prometheus.Metric) {
	emit := func(name string, value float64, labels ...string) {
		ch <- prometheus.MustNewConstMetric(c.descriptors[name], prometheus.GaugeValue, value, labels...)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	list := &unstructured.UnstructuredList{}
	list.SetGroupVersionKind(beta.IaCStackListGVK)
	if err := c.reader.List(ctx, list, client.InNamespace(c.namespace)); err != nil {
		emit("resource_health_available", 0)
		return
	}
	emit("resource_health_available", 1)
	active, blocked := 0.0, 0.0
	waits := map[string]float64{"approval": 0, "workflow": 0}
	oldest := map[string]float64{}
	for i := range list.Items {
		h := ReadHealth(&list.Items[i])
		c.projections(&list.Items[i], h, emit)
		snapshot := readFleet(&list.Items[i], time.Now())
		emit("stack_state", 1, h.Namespace, h.Stack, snapshot.state)
		emit("policy_decision", 1, h.Namespace, h.Stack, snapshot.decision)
		if snapshot.approvalSince > 0 {
			emit("approval_wait_start_timestamp_seconds", snapshot.approvalSince, h.Namespace, h.Stack)
		}
		labels := []string{h.Namespace, h.Stack}
		emit("condition", 1, h.Namespace, h.Stack, h.Condition, h.Reason)
		emit("drift_window_waiting", flag(h.Reason == "WaitingForDriftRemediationWindow"), labels...)
		emit("execution_phase", 1, h.Namespace, h.Stack, h.Phase)
		emit("execution_active", flag(h.Active), labels...)
		emit("suspended", flag(h.Suspended), labels...)
		emit("observed_generation_current", flag(h.Current), labels...)
		if h.DriftKnown {
			emit("drift_pending", flag(h.DriftPending), labels...)
		}
		for name, value := range map[string]float64{
			"last_check_timestamp_seconds": h.LastCheck, "last_success_timestamp_seconds": h.LastSuccess,
			"last_drift_timestamp_seconds": h.LastDrift, "execution_scheduled_timestamp_seconds": h.Scheduled,
		} {
			if value > 0 {
				emit(name, value, labels...)
			}
		}
		emit("retry_attempts", h.Attempt, labels...)
		active += flag(h.Active)
		blocked += flag(h.Condition == "ReconcileBlocked" && h.Current)
		if kind, since := currentWait(&list.Items[i], h); kind != "" {
			waits[kind]++
			if since > 0 && (oldest[kind] == 0 || since < oldest[kind]) {
				oldest[kind] = since
			}
		}
	}
	emit("active_executions", active)
	emit("blocked_executions", blocked)
	for kind, count := range waits {
		emit("waiting_executions", count, kind)
		if since := oldest[kind]; since > 0 {
			emit("oldest_wait_timestamp_seconds", since, kind)
		}
	}
}

// currentWait is an observable snapshot, not a claim about an Argo-native
// approval the controller cannot see. Its timestamp comes from the current
// waiting condition, not the attempt's original scheduling time.
func currentWait(o *unstructured.Unstructured, h Health) (string, float64) {
	if !h.Current || !h.Active || h.Suspended || h.Condition != "ExecutionWaiting" || h.Phase != "Waiting" {
		return "", 0
	}
	status := object(o.Object["status"])
	run := object(status["execution"])
	kind := "workflow"
	if run["approvalState"] == "Pending" && boolean(object(run["approval"])["pending"]) && (status["summary"] == nil || summary.Read(o, time.Now())["nextAction"] == "Review plan") {
		kind = "approval"
	}
	if c := selectedCondition(o); c != nil && c.Type == "ExecutionWaiting" && !c.LastTransitionTime.IsZero() {
		return kind, float64(c.LastTransitionTime.Unix())
	}

	return kind, 0
}

func flag(v bool) float64 {
	if v {
		return 1
	}
	return 0
}

type Metrics struct {
	listDuration                                                *prometheus.HistogramVec
	listItems                                                   *prometheus.CounterVec
	executions                                                  *prometheus.CounterVec
	policy                                                      *prometheus.CounterVec
	duration                                                    *prometheus.HistogramVec
	scheduleDelay                                               prometheus.Histogram
	windowWaits, contractErrors, drift, retries, authorizations *prometheus.CounterVec
}

func NewMetrics(reg prometheus.Registerer) *Metrics {
	counter := func(name, help string, labels ...string) *prometheus.CounterVec {
		c := prometheus.NewCounterVec(prometheus.CounterOpts{Namespace: "iacstack", Name: name, Help: help}, labels)
		reg.MustRegister(c)
		return c
	}
	m := &Metrics{
		policy:         counter("policy_decisions_total", "Observed committed current-attempt policy decision transitions; not an audit trail.", "decision"),
		executions:     counter("executions_total", "Observed persisted terminal execution transitions.", "phase", "trigger"),
		contractErrors: counter("contract_errors_total", "Observed transitions to invalid contract or identity.", "reason"),
		drift:          counter("drift_detected_total", "Observed newly reported drift.", "trigger"),
		windowWaits:    counter("drift_window_waits_total", "Observed transitions into a drift window wait.", "trigger"),
		retries:        counter("retries_total", "Observed newly scheduled retry attempts.", "trigger"),
		authorizations: counter("authorization_requests_total", "Observed authorization grants.", "trigger"),
		duration:       prometheus.NewHistogramVec(prometheus.HistogramOpts{Namespace: "iacstack", Name: "execution_duration_seconds", Help: "Time from scheduling to terminal result, including waits.", Buckets: []float64{1, 5, 15, 30, 60, 300, 900, 3600, 14400, 86400}}, []string{"phase"}),
	}
	for _, decision := range []string{"AutoApply", "RequireApproval", "Deny"} {
		m.policy.WithLabelValues(decision).Add(0)
	}
	m.scheduleDelay = prometheus.NewHistogram(prometheus.HistogramOpts{
		Namespace: "iacstack", Name: "cron_reservation_delay_seconds",
		Help:    "Time from an eligible cron slot to its persisted attempt reservation (excludes skipped slots).",
		Buckets: []float64{.1, .25, .5, 1, 2, 5, 10, 20, 40, 60},
	})
	m.listItems = counter("reader_list_items_total", "Objects returned by successful authoritative namespace lists before filtering.", "operation", "resource")
	m.listDuration = prometheus.NewHistogramVec(prometheus.HistogramOpts{Namespace: "iacstack", Name: "reader_list_duration_seconds", Help: "Wall time of controller decision reads, including client throttling."}, []string{"operation", "resource", "result"})
	reg.MustRegister(m.duration, m.scheduleDelay, m.listDuration)
	return m
}

func (m *Metrics) Observe(old, next Data) {
	if m == nil {
		return
	}
	before, after := object(old["execution"]), object(next["execution"])
	newRun := after["workflow"] != before["workflow"] && stringValue(after["workflow"]) != ""
	trigger := boundedTrigger(stringValue(after["trigger"]))
	phase := boundedPhase(stringValue(after["phase"]))
	if newRun && trigger == "DriftCheck" && after["triggerSchedule"] == "Cron" {
		slot, slotErr := time.Parse(time.RFC3339Nano, stringValue(after["scheduledFor"]))
		reservation, reservationErr := time.Parse(time.RFC3339Nano, stringValue(after["scheduledAt"]))
		if slotErr == nil && reservationErr == nil && !reservation.Before(slot) {
			m.scheduleDelay.Observe(reservation.Sub(slot).Seconds())
		}
	}
	if newRun && (trigger == "Retry" || trigger == "ManualRetry") {
		m.retries.WithLabelValues(trigger).Inc()
	}
	if boolean(after["drift"]) && (newRun || !boolean(before["drift"])) {
		m.drift.WithLabelValues(trigger).Inc()
	}
	if stringValue(after["authorization"]) != "" && (newRun || before["authorization"] != after["authorization"]) {
		m.authorizations.WithLabelValues(trigger).Inc()
	}
	_, previousReason := currentCondition(old)
	_, reason := currentCondition(next)
	if reason == "WaitingForDriftRemediationWindow" && previousReason != reason {
		m.windowWaits.WithLabelValues(trigger).Inc()
	}
	if (reason == "InvalidExecutionContract" || reason == "InvalidExecution") && (newRun || previousReason != reason) {
		m.contractErrors.WithLabelValues(reason).Inc()
	}
	if stringValue(after["finishedAt"]) != "" && (newRun || stringValue(before["finishedAt"]) == "") {
		m.executions.WithLabelValues(phase, trigger).Inc()
		start, end := timestamp(after["scheduledAt"]), timestamp(after["finishedAt"])
		if start > 0 && end >= start {
			m.duration.WithLabelValues(phase).Observe(end - start)
		}
	}
}

func (m *Metrics) ObserveList(operation, resource string, items int, elapsed time.Duration, err error) {
	outcome := "success"
	if err != nil {
		outcome = "error"
	} else {
		m.listItems.WithLabelValues(operation, resource).Add(float64(items))
	}
	m.listDuration.WithLabelValues(operation, resource, outcome).Observe(elapsed.Seconds())
}
