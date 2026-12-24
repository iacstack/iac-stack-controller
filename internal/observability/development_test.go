package observability

import (
	"context"
	"errors"
	"testing"

	"github.com/prometheus/client_golang/prometheus"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
)

type checkCacheFailure struct{ client.Reader }

func (f checkCacheFailure) List(ctx context.Context, l client.ObjectList, opts ...client.ListOption) error {
	if l.GetObjectKind().GroupVersionKind().Kind == "IaCStackCheckRequestList" {
		return errors.New("unavailable")
	}
	return f.Reader.List(ctx, l, opts...)
}

func TestContractProjections(t *testing.T) {
	const opening = "2026-01-01T00:00:00Z"
	run := Data{"intent": Data{"uid": "s", "generation": int64(1)}, "integration": Data{"templateRef": "legacy"}, "retryEligible": false, "nextAllowedWindow": opening}
	s := &unstructured.Unstructured{Object: Data{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack", "metadata": Data{"namespace": "team", "name": "one", "uid": "s", "generation": int64(1)}, "status": Data{"execution": run, "conditions": []any{Data{"type": "ExecutionWaiting", "status": "True", "observedGeneration": int64(1)}}}}}
	h := Health{Stack: "one", Namespace: "team", Current: true, Condition: "ExecutionWaiting", Reason: "WaitingForDriftRemediationWindow"}
	health := NewHealthCollector(nil, "team")
	health.DriftConfigured = func(*unstructured.Unstructured) (bool, bool) { return true, true }
	samples := func() map[string]float64 {
		out := map[string]float64{}
		health.projections(s, h, func(n string, v float64, l ...string) {
			if l[0] != "team" || l[1] != "one" {
				t.Fatal(l)
			}
			if n == "execution_engine" {
				n += l[2]
			} else if len(l) != 2 {
				t.Fatal(l)
			}
			out[n] = v
		})
		return out
	}
	m := samples()
	if value, ok := m["retry_eligible"]; !ok || value != 0 || m["drift_monitoring_configured"] != 1 || m["execution_engineargo"] != 1 || m["next_remediation_window_timestamp_seconds"] != 1767225600 {
		t.Fatal(m)
	}
	run["integration"] = Data{"engine": "tekton", "kind": "PipelineRun", "apiVersion": "tekton.dev/v1"}
	run["retryEligible"] = true
	run["nextAllowedWindow"] = "bad"
	if m = samples(); len(m) != 3 || m["execution_enginetekton"] != 1 || m["retry_eligible"] != 1 {
		t.Fatal(m)
	}
	run["integration"] = Data{"engine": "unbounded"}
	delete(run, "retryEligible")
	if m = samples(); len(m) != 2 || m["execution_engineunknown"] != 1 {
		t.Fatal(m)
	}
	run["retryEligible"] = true
	run["nextAllowedWindow"] = opening
	h.Current = false
	if m = samples(); len(m) != 2 {
		t.Fatal(m)
	}
}

func TestCheckRequestCacheAvailability(t *testing.T) {
	q := &unstructured.Unstructured{Object: Data{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackCheckRequest", "metadata": Data{"namespace": "team", "name": "private"}, "status": Data{"phase": "not-a-phase"}}}
	reader := fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithObjects(q).Build()
	for i, r := range []client.Reader{reader, checkCacheFailure{reader}, unavailableRequests{}} {
		reg := prometheus.NewRegistry()
		health := NewCheckRequestCollector(r, "team")
		reg.MustRegister(health)
		families, err := reg.Gather()
		if err != nil {
			t.Fatal(err)
		}
		found := false
		for _, f := range families {
			if f.GetName() != "iacstack_check_requests" {
				continue
			}
			for _, sample := range f.Metric {
				if len(sample.Label) != 2 {
					t.Fatal(sample)
				}
				for _, l := range sample.Label {
					if l.GetName() == "phase" && l.GetValue() == "Unknown" && sample.GetGauge().GetValue() == 1 {
						found = true
					}
				}
			}
		}
		if found != (i == 0) {
			t.Fatal(i, families)
		}
	}
}
