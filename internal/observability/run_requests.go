package observability

import (
	"context"
	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	"github.com/prometheus/client_golang/prometheus"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"time"
)

var requestPhases = []string{"Pending", "WaitingForDependencies", "WaitingForExecution", "Accepted", "Running", "Succeeded", "Failed", "Blocked", "Rejected", "Cancelled", "Expired", "Unknown"}

// RunRequestCollector reads the existing request informer. Only namespace and
// fixed phase classes become labels; request identities and inputs never do.
type RunRequestCollector struct {
	reader                   client.Reader
	namespace                string
	available, count, oldest *prometheus.Desc
}

func NewRunRequestCollector(reader client.Reader, namespace string) *RunRequestCollector {
	return &RunRequestCollector{reader: reader, namespace: namespace,
		available: prometheus.NewDesc("iacstack_run_request_health_available", "Whether the RunRequest cache could be read.", nil, nil),
		count:     prometheus.NewDesc("iacstack_run_requests", "Current retained requests by namespace and bounded phase; not an event count.", []string{"namespace", "phase"}, nil),
		oldest:    prometheus.NewDesc("iacstack_run_requests_oldest_pending_timestamp_seconds", "Oldest known creation time among currently queued Pending/WaitingForDependencies/WaitingForExecution requests.", []string{"namespace"}, nil),
	}
}
func (c *RunRequestCollector) Describe(ch chan<- *prometheus.Desc) {
	ch <- c.available
	ch <- c.count
	ch <- c.oldest
}
func (c *RunRequestCollector) Collect(ch chan<- prometheus.Metric) {
	emit := func(d *prometheus.Desc, v float64, labels ...string) {
		ch <- prometheus.MustNewConstMetric(d, prometheus.GaugeValue, v, labels...)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	list := &unstructured.UnstructuredList{}
	list.SetGroupVersionKind(beta.GroupVersion.WithKind("IaCStackRunRequestList"))
	if err := c.reader.List(ctx, list, client.InNamespace(c.namespace)); err != nil {
		emit(c.available, 0)
		return
	}
	emit(c.available, 1)
	counts := map[string]map[string]float64{}
	oldest := map[string]float64{}
	ensure := func(namespace string) {
		if counts[namespace] == nil {
			counts[namespace] = map[string]float64{}
			for _, phase := range requestPhases {
				counts[namespace][phase] = 0
			}
		}
	}
	if c.namespace != "" {
		ensure(c.namespace)
	}
	for i := range list.Items {
		request := &list.Items[i]
		ns := request.GetNamespace()
		ensure(ns)
		phase := stringValue(object(request.Object["status"])["phase"])
		if _, known := counts[ns][phase]; !known {
			phase = "Unknown"
		}
		counts[ns][phase]++
		if phase == "Pending" || phase == "WaitingForDependencies" || phase == "WaitingForExecution" {
			created := request.GetCreationTimestamp()
			if !created.IsZero() && !created.After(time.Now()) {
				stamp := float64(created.Unix())
				if stamp > 0 && (oldest[ns] == 0 || stamp < oldest[ns]) {
					oldest[ns] = stamp
				}
			}
		}
	}
	for ns, phases := range counts {
		for phase, count := range phases {
			emit(c.count, count, ns, phase)
		}
		if oldest[ns] > 0 {
			emit(c.oldest, oldest[ns], ns)
		}
	}
}
