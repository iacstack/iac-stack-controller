package cli

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"os"
	"testing"
	"time"
)

func TestScheduleReviewContract(t *testing.T) {
	raw, err := os.ReadFile("../../tests/contract/conformance/review-v1.json")
	if err != nil || fmt.Sprintf("%x", sha256.Sum256(raw)) != "b211d9e14b9d32c79ca15562edbbe121dc76de691d7ef3302e8266ff5bf2678a" {
		t.Fatal("review fixture changed", err)
	}
	var f struct {
		Clock    time.Time
		Resource unstructured.Unstructured
		Expected map[string]bool
	}
	if err = json.Unmarshal(raw, &f); err != nil || len(f.Expected) != 6 {
		t.Fatal(err)
	}
	for key, want := range f.Expected {
		o := f.Resource.DeepCopy()
		now := f.Clock
		switch key {
		case "expired":
			now = now.Add(time.Hour)
		case "revision":
			o.SetAnnotations(map[string]string{"iacstack.io/revision": "new"})
		case "stale":
			o.SetGeneration(3)
		case "uid":
			o.SetUID("other")
		case "terminal":
			if err := unstructured.SetNestedField(o.Object, "2026-12-25T11:59:59Z", "status", "execution", "finishedAt"); err != nil {
				t.Fatal(err)
			}
		case "schedule":
		default:
			t.Fatal(key)
		}
		var s fleetStack
		b, err := o.MarshalJSON()
		if err != nil || json.Unmarshal(b, &s) != nil {
			t.Fatal(key, err)
		}
		state := summarizeFleetStack(s, now).ReviewState
		if (state == "Current") != want {
			t.Errorf("%s: %s", key, state)
		}
	}
}
