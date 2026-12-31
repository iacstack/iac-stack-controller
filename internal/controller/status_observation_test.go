package controller

import (
	"fmt"
	"strings"
	"testing"

	"github.com/go-logr/zapr"
	"github.com/iacstack/iac-stack-controller/internal/observability"
	"github.com/prometheus/client_golang/prometheus"
	"go.uber.org/zap"
	"go.uber.org/zap/zaptest/observer"
	"k8s.io/client-go/tools/record"
	"sigs.k8s.io/controller-runtime/pkg/log"
)

func TestBoundedPlatformObservation(t *testing.T) {
	r, o := fixture(t)
	const canary = "never-export-controller-payload"
	o.Object["status"] = M{"execution": M{"authorization": canary, "plan": canary}, "outputs": M{"public": canary}}
	obj(o.Object["spec"])["inputs"] = M{"key": canary}
	sink, entries := observer.New(zap.InfoLevel)
	ctx := log.IntoContext(t.Context(), zapr.NewLogger(zap.New(sink)))
	events := record.NewFakeRecorder(256)
	r.Observer = &observability.Observer{Recorder: events}
	registry := prometheus.NewRegistry()
	registry.MustRegister(statusRejections, statusBytes)
	snapshot := func() int {
		families, err := registry.Gather()
		requireVariant(t, err)
		total := 0
		for _, family := range families {
			for _, series := range family.Metric {
				total++
				for _, label := range series.Label {
					if label.GetName() != "scope" && label.GetName() != "reason" || strings.Contains(label.GetValue(), canary) || strings.Contains(label.GetValue(), "fleet-") {
						t.Fatal("unbounded label")
					}
				}
			}
		}
		return total
	}
	first := 0
	for i := 1; i <= 100; i++ {
		o.SetName(fmt.Sprintf("fleet-%d", i))
		o.SetGeneration(int64(i))
		if capacity(o, true) != "" {
			t.Fatal("small object refused")
		}
		r.refusal(ctx, o, "outputs", "Unavailable")
		r.checkCommitted(ctx, o, M{"phase": "Blocked", "reason": canary, "closure": "Unknown", "workflow": canary})
		if strings.Contains(<-events.Events, canary) {
			t.Fatal("payload in Event")
		}
		if i == 1 {
			first = snapshot()
		}
	}
	if first == 0 || first != snapshot() || entries.Len() != 200 {
		t.Fatal(first, snapshot(), entries.Len())
	}
	for _, entry := range entries.All() {
		if strings.Contains(fmt.Sprint(entry.ContextMap()), canary) || entry.ContextMap()["observedAt"] == nil || entry.ContextMap()["version"] != "v1" {
			t.Fatal("unsafe observation")
		}
	}
	t.Log("same metric series for 1 and 100 identities", first, "observations", entries.Len())
}

func TestPublicationPriorityAndActiveDelivery(t *testing.T) {
	r, _ := fixture(t)
	r.Platform.OutputContracts.Enabled = true
	o := getStack(t, r)
	s := M{"execution": M{"closure": "Confirmed", "workflowUID": "attempt"}, "outputPublication": M{"state": "Fresh", "sequence": int64(2)}, "outputs": M{"a": false, "b": int64(0)}}
	o.Object["status"] = s
	v := M{"freshness": "Fresh", "producerUID": string(o.GetUID()), "eventDigest": "new", "dispatchPending": true}
	fillJSON(t, v, v, 16<<10)
	s["outputContractV2"] = v
	fillJSON(t, s, obj(s["execution"]), (512<<10)+128)
	requireVariant(t, r.writeStatus(t.Context(), o, false, M{}))
	live := getStack(t, r)
	st := obj(live.Object["status"])
	if !equal(st["outputs"], M{"a": false, "b": int64(0)}) || obj(st["outputPublication"])["state"] != "Fresh" || !yes(obj(st["outputContractV2"])["gap"]) {
		t.Fatal("independent V1 evidence lost")
	}
	if contract, event := currentContract(live); contract != nil || event != nil {
		t.Fatal("gap interpreted as event")
	}
	st["outputContractV2"] = M{"delivery": M{"started": true}, "dispatchPending": true}
	fillJSON(t, st, obj(st["execution"]), (512<<10)+1)
	before := intentDigest(st)
	if err := r.writeStatus(t.Context(), live, false, M{}); err == nil || intentDigest(st) != before {
		t.Fatal("lost delivery state")
	}
}
