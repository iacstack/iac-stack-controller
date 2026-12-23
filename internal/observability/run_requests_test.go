package observability

import (
	"context"
	"errors"
	"github.com/prometheus/client_golang/prometheus"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/client/fake"
	"testing"
)

type unavailableRequests struct{ client.Reader }

func (unavailableRequests) List(context.Context, client.ObjectList, ...client.ListOption) error {
	return errors.New("unavailable")
}
func TestRunRequestMetricsBoundedScopeAndMissingCache(t *testing.T) {
	makeRequest := func(ns, name, phase string) *unstructured.Unstructured {
		return &unstructured.Unstructured{Object: Data{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackRunRequest", "metadata": Data{"namespace": ns, "name": name, "creationTimestamp": "2026-01-01T00:00:00Z"}, "spec": Data{"runtimeOverrides": Data{"private": "NEVER-EXPORT"}}, "status": Data{"phase": phase}}}
	}
	reader := fake.NewClientBuilder().WithScheme(runtime.NewScheme()).WithObjects(makeRequest("ops", "private-request-a", "Pending"), makeRequest("ops", "private-request-b", "private-invalid-phase"), makeRequest("other", "private-other", "Running")).Build()
	reg := prometheus.NewRegistry()
	reg.MustRegister(NewRunRequestCollector(reader, "ops"))
	families, err := reg.Gather()
	if err != nil {
		t.Fatal(err)
	}
	gotPending, gotUnknown := false, false
	for _, f := range families {
		for _, v := range f.Metric {
			for _, label := range v.Label {
				if label.GetName() != "namespace" && label.GetName() != "phase" {
					t.Fatal(label)
				}
				if label.GetValue() == "other" || label.GetValue() == "private-invalid-phase" {
					t.Fatal("leaked scope/class", label)
				}
			}
			if f.GetName() == "iacstack_run_requests" {
				for _, l := range v.Label {
					if l.GetName() == "phase" && l.GetValue() == "Pending" {
						gotPending = v.GetGauge().GetValue() == 1
					}
					if l.GetName() == "phase" && l.GetValue() == "Unknown" {
						gotUnknown = v.GetGauge().GetValue() == 1
					}
				}
			}
		}
	}
	if !gotPending || !gotUnknown {
		t.Fatal("request classification missing")
	}
	failed := prometheus.NewRegistry()
	failed.MustRegister(NewRunRequestCollector(unavailableRequests{}, "ops"))
	families, err = failed.Gather()
	if err != nil || len(families) != 1 || families[0].GetName() != "iacstack_run_request_health_available" || families[0].Metric[0].GetGauge().GetValue() != 0 {
		t.Fatal("unavailable cache reported empty/healthy", families, err)
	}
}
