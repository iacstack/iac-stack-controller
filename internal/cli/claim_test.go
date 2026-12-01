package cli

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"reflect"
	"sync"
	"testing"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/client-go/dynamic"
	"k8s.io/client-go/rest"
)

type roundTripFunc func(*http.Request) (*http.Response, error)

func (f roundTripFunc) RoundTrip(req *http.Request) (*http.Response, error) {
	return f(req)
}

func TestClaimAgainstKubernetesAPI(t *testing.T) {
	for _, test := range []struct {
		name       string
		deleting   bool
		initial    func(metadata, spec, status map[string]any)
		conflict   bool
		ambiguous  bool
		concurrent bool
		want       error
		patches    int
	}{
		{name: "confirmed", patches: 1},
		{name: "delete snapshot", deleting: true, patches: 1},
		{name: "version conflict", conflict: true, patches: 2},
		{name: "concurrent", concurrent: true, patches: -1},
		{name: "ambiguous", ambiguous: true, want: errClaimUnknown, patches: 1},
		{name: "suspended", initial: func(_, spec, _ map[string]any) { spec["suspend"] = true }, want: errClaimRejected},
		{name: "stale", initial: func(meta, _, _ map[string]any) { meta["generation"] = int64(3) }, want: errClaimRejected},
		{name: "cancelled", initial: func(_, _, status map[string]any) {
			status["execution"].(map[string]any)["cancelling"] = true
		}, want: errClaimRejected},
		{name: "timeout", initial: func(_, _, status map[string]any) {
			run := status["execution"].(map[string]any)
			delete(run, "authorization")
			run["phase"] = "Waiting"
		}, want: errClaimDeadline},
	} {
		t.Run(test.name, func(t *testing.T) {
			req := request()
			if test.deleting {
				req.Intent.Operation, req.Intent.Deleting = execution.Destroy, true
			}
			intent, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)
			if err != nil {
				t.Fatal(err)
			}
			token := "plan-token"
			expected := map[string]any{"workflow": req.Workflow, "intentHash": req.IntentHash, "authorization": token}
			metadata := map[string]any{"name": req.Intent.Stack, "namespace": req.Intent.Namespace, "uid": req.Intent.UID, "generation": req.Intent.Generation, "resourceVersion": "1"}
			spec := map[string]any{}
			status := map[string]any{"execution": map[string]any{
				"intent": intent, "workflow": req.Workflow, "intentHash": req.IntentHash,
				"authorization": token, "phase": "AuthorizationRequested",
			}}
			if test.deleting {
				metadata["deletionTimestamp"] = "2026-11-30T00:00:00Z"
				status["deletionIntent"] = intent
			}
			if test.initial != nil {
				test.initial(metadata, spec, status)
			}
			obj := map[string]any{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack", "metadata": metadata, "spec": spec, "status": status}
			var mu sync.Mutex
			patches := 0
			path := "/apis/iacstack.io/v1alpha1/namespaces/platform-system/iacstacks/network"
			handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				mu.Lock()
				defer mu.Unlock()
				w.Header().Set("Content-Type", "application/json")
				switch {
				case r.Method == "GET" && r.URL.Path == path:
				case r.Method == "PATCH" && r.URL.Path == path+"/status":
					patches++
					var patch []struct {
						Op, Path string
						Value    any
					}
					if err := json.NewDecoder(r.Body).Decode(&patch); err != nil || len(patch) != 2 ||
						patch[0].Op != "test" || patch[0].Path != "/metadata/resourceVersion" ||
						patch[1].Op != "add" || patch[1].Path != "/status/claim" || !reflect.DeepEqual(patch[1].Value, expected) {
						t.Error("PATCH deve testar versão e adicionar apenas claim")
						w.WriteHeader(http.StatusBadRequest)
						return
					}
					if test.conflict && patches == 1 {
						metadata["resourceVersion"] = "2"
					}
					if patch[0].Value != metadata["resourceVersion"] {
						w.WriteHeader(http.StatusConflict)
						fmt.Fprint(w, `{"kind":"Status","apiVersion":"v1","status":"Failure","reason":"Conflict","code":409}`)
						return
					}
					status["claim"] = patch[1].Value
					metadata["resourceVersion"] = "3"
					if test.ambiguous {
						w.Header().Set("Retry-After", "1")
						w.WriteHeader(http.StatusServiceUnavailable)
						return
					}
				default:
					t.Errorf("rota inesperada: %s %s", r.Method, r.URL.Path)
					w.WriteHeader(http.StatusNotFound)
					return
				}
				if err := json.NewEncoder(w).Encode(obj); err != nil {
					t.Error(err)
				}
			})
			transport := roundTripFunc(func(req *http.Request) (*http.Response, error) {
				response := httptest.NewRecorder()
				handler.ServeHTTP(response, req)
				return response.Result(), nil
			})
			config := dynamic.ConfigFor(&rest.Config{Host: "https://kube.test", QPS: -1})
			client, err := rest.UnversionedRESTClientForConfigAndClient(config, &http.Client{Transport: transport})
			if err != nil {
				t.Fatal(err)
			}
			stacks := restStacks{client: client, namespace: req.Intent.Namespace}
			timeout := 2 * time.Second
			if test.want == errClaimDeadline {
				timeout = 30 * time.Millisecond
			}
			ctx, cancel := context.WithTimeout(context.Background(), timeout)
			defer cancel()
			if test.concurrent {
				outcomes := make(chan error, 2)
				for range 2 {
					go func() { outcomes <- claim(ctx, stacks, req, token, time.Millisecond) }()
				}
				first, second := <-outcomes, <-outcomes
				if !((first == nil && errors.Is(second, errClaimRejected)) || (second == nil && errors.Is(first, errClaimRejected))) {
					t.Fatalf("esperava um único vencedor, recebeu %v e %v", first, second)
				}
				return
			}
			if err := claim(ctx, stacks, req, token, time.Millisecond); !errors.Is(err, test.want) {
				t.Fatalf("claim: recebeu %v, esperava %v", err, test.want)
			}
			mu.Lock()
			defer mu.Unlock()
			if patches != test.patches {
				t.Fatalf("PATCHs: recebeu %d, esperava %d", patches, test.patches)
			}
		})
	}
}
