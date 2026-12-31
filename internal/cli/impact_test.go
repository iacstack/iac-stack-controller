package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"strings"
	"testing"
)

func TestImpactAndCheckThroughOperator(t *testing.T) {
	root := `{"apiVersion":"iacstack.io/v1alpha1","kind":"IaCStack","metadata":{"name":"root","uid":"u","namespace":"team","generation":2,"annotations":{"iacstack.io/revision":"pin"}},"spec":{"dependsOn":[{"name":"leaf"}]},"status":{"capabilities":{"version":"v1","alias":"selected","engine":"argo","generation":2,"intentHash":"ih","integrationHash":"it","resolutionHash":"rh","check":true,"serviceAccountName":"secret"}}}`
	list := `{"items":[` + root + `,{"metadata":{"name":"middle","namespace":"team","uid":"m"},"spec":{"dependsOn":[{"name":"root"}]}},{"metadata":{"name":"leaf","namespace":"team","uid":"l"},"spec":{"dependsOn":[{"name":"middle"}]}},{"metadata":{"name":"hidden","namespace":"other","uid":"h"}}]}`
	kube := func(_ context.Context, in io.Reader, out io.Writer, args ...string) error {
		if strings.Join(args[:2], " ") != "-n team" {
			t.Fatal(args)
		}
		switch args[2] {
		case "get":
			if args[4] == "root" {
				fmt.Fprint(out, root)
			} else {
				fmt.Fprint(out, list)
			}
		case "create":
			var q map[string]any
			if err := json.NewDecoder(in).Decode(&q); err != nil {
				t.Fatal(err)
			}
			spec := q["spec"].(map[string]any)
			if q["kind"] != "IaCStackCheckRequest" || spec["operation"] != "Check" || spec["resolutionHash"] != "rh" || spec["stackRef"].(map[string]any)["revisionAnnotation"] != "pin" {
				t.Fatal(q)
			}
			q["metadata"].(map[string]any)["uid"] = "event-uid"
			return json.NewEncoder(out).Encode(q)
		default:
			t.Fatal(args)
		}
		return nil
	}
	for _, cmd := range []string{"impact root -n team -o json", "check root --name a -n team -o json"} {
		opt, err := parseOperatorOptions(strings.Fields(cmd))
		if err != nil {
			t.Fatal(err)
		}
		var b bytes.Buffer
		if err = runOperator(context.Background(), opt, kube, nil, &b); err != nil {
			t.Fatal(err)
		}
		s := b.String()
		if strings.Contains(s, "secret") || strings.Contains(s, "hidden") {
			t.Fatal(s)
		}
		if opt.action == "impact" {
			if !strings.Contains(s, `"depth":2`) || !strings.Contains(s, `"cycle":true`) || !strings.Contains(s, `"partial":true`) {
				t.Fatal(s)
			}
			list = strings.Replace(list, `"uid":"u"`, `"uid":"replacement"`, 1)
			if runOperator(context.Background(), opt, kube, nil, &b) == nil {
				t.Fatal("replacement accepted")
			}
		} else if !strings.Contains(s, "event-uid") {
			t.Fatal(s)
		}
	}
	for _, cmd := range []string{"check root", "check root --name impact-forged", "impact root -A"} {
		if _, err := parseOperatorOptions(strings.Fields(cmd)); err == nil {
			t.Fatal(cmd)
		}
	}
}

func TestOperationalImpactEvidence(t *testing.T) {
	rev := strings.TrimPrefix(hashView("pin"), "sha256:")
	edge := doc{"assessment": "Affected", "eventDigest": "event", "sourceRevision": rev, "sourceSequence": 3}
	pub := doc{"freshness": "Fresh", "producerUID": "uid", "workflowUID": "wf", "intentHash": "attempt", "sequence": 3, "revision": rev, "eventDigest": "event"}
	run := doc{"workflowUID": "wf", "intentHash": "attempt", "sequence": 3, "closure": "Confirmed", "reason": "Verified", "intent": doc{"revisionAnnotation": "pin"}}
	source := doc{"metadata": doc{"uid": "uid", "generation": 2, "annotations": doc{"iacstack.io/revision": "pin"}}, "status": doc{"observedGeneration": 2, "outputContractV2": pub, "execution": run}}
	if !currentImpactSource(source, edge) {
		t.Fatal("current comparison lost")
	}
	for _, key := range []string{"eventDigest", "revision", "producerUID", "sequence", "workflowUID", "intentHash", "freshness"} {
		original := pub[key]
		pub[key] = "replaced"
		if currentImpactSource(source, edge) {
			t.Fatal("stale", key)
		}
		pub[key] = original
	}
	delete(edge, "sourceSequence")
	if currentImpactSource(source, edge) {
		t.Fatal("missing event sequence")
	}
	parent := doc{"metadata": doc{"uid": "p", "generation": 3}, "status": doc{"observedGeneration": 2, "phase": "Ready", "counts": doc{"Ready": 2}, "nextAction": doc{"actor": "Reviewer"}}}
	v := (platformRead{}).parentView(parent)
	if v["phase"] != "Partial" || v["nextAction"] != nil || v["counts"] != nil {
		t.Fatal(v)
	}
}
