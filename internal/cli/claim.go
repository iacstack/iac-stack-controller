package cli

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"strings"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/client-go/dynamic"
	"k8s.io/client-go/rest"
)

var errClaimRejected = errors.New("claim rejeitado pela intenção vigente")
var errClaimDeadline = errors.New("prazo para obter o claim expirou")
var errClaimUnknown = errors.New("não foi possível confirmar o claim na API Kubernetes")

type stackStatusClient interface {
	Get(context.Context, string) (*unstructured.Unstructured, error)
	PatchClaim(context.Context, string, []byte) (*unstructured.Unstructured, error)
}

type restStacks struct {
	client    rest.Interface
	namespace string
}

func inClusterStacks(namespace string) (stackStatusClient, error) {
	config, err := rest.InClusterConfig()
	if err != nil {
		return nil, errClaimUnknown
	}
	client, err := rest.UnversionedRESTClientFor(dynamic.ConfigFor(config))
	if err != nil {
		return nil, errClaimUnknown
	}
	return restStacks{client: client, namespace: namespace}, nil
}

func (s restStacks) stackPath(name string) []string {
	return []string{"apis", beta.GroupVersion.Group, beta.GroupVersion.Version, "namespaces", s.namespace, "iacstacks", name}
}

func (s restStacks) Get(ctx context.Context, name string) (*unstructured.Unstructured, error) {
	var stack unstructured.Unstructured
	err := s.client.Get().AbsPath(s.stackPath(name)...).Do(ctx).Into(&stack)
	return &stack, err
}

func (s restStacks) PatchClaim(ctx context.Context, name string, patch []byte) (*unstructured.Unstructured, error) {
	var stack unstructured.Unstructured
	path := append(s.stackPath(name), "status")
	// Não delegar retries de PATCH ao transporte, inclusive em Retry-After.
	err := s.client.Patch(types.JSONPatchType).AbsPath(path...).MaxRetries(0).Body(patch).Do(ctx).Into(&stack)
	return &stack, err
}

func claim(ctx context.Context, client stackStatusClient, req execution.Request, token string, poll time.Duration, workflowUID ...string) error {
	intent, err := runtime.DefaultUnstructuredConverter.ToUnstructured(&req.Intent)
	if err != nil {
		return errClaimUnknown
	}
	expected := map[string]any{
		"workflow": req.Workflow, "intentHash": req.IntentHash, "authorization": token,
	}
	for {
		if ctx.Err() != nil {
			return errClaimDeadline
		}
		stack, err := client.Get(ctx, req.Intent.Stack)
		switch {
		case ctx.Err() != nil || errors.Is(err, context.DeadlineExceeded):
			return errClaimDeadline
		case apierrors.IsNotFound(err):
			return errClaimRejected
		case err != nil:
			return errClaimUnknown
		}
		ready, err := claimable(stack, req, intent, token, workflowUID...)
		if err != nil {
			return err
		}
		if ready {
			if managed, _, _ := unstructured.NestedBool(stack.Object, "status", "execution", "integration", "controllerClaim"); managed {
				rest, ok := client.(restStacks)
				if !ok || len(workflowUID) != 1 {
					return errClaimRejected
				}
				return rest.requestClaim(ctx, stack, req, token, workflowUID[0], poll)
			}
			patch, err := json.Marshal([]map[string]any{
				{"op": "test", "path": "/metadata/resourceVersion", "value": stack.GetResourceVersion()},
				{"op": "add", "path": "/status/claim", "value": expected},
			})
			if err != nil {
				return errClaimUnknown
			}
			updated, err := client.PatchClaim(ctx, req.Intent.Stack, patch)
			if err == nil {
				if updated == nil {
					return errClaimUnknown
				}
				actual, _, invalid := unstructured.NestedMap(updated.Object, "status", "claim")
				if invalid != nil || !reflect.DeepEqual(actual, expected) ||
					updated.GetUID() != stack.GetUID() || updated.GetNamespace() != stack.GetNamespace() ||
					updated.GetName() != stack.GetName() {
					return errClaimUnknown
				}
				return nil
			}
			// Um PATCH ambíguo pode ter sido aplicado. Uma leitura posterior
			// não prova que esta chamada venceu a corrida pelo claim.
			if !staleVersion(err) {
				return errClaimUnknown
			}
		}

		timer := time.NewTimer(poll)
		select {
		case <-ctx.Done():
			timer.Stop()
			return errClaimDeadline
		case <-timer.C:
		}
	}
}

func staleVersion(err error) bool {
	if apierrors.IsConflict(err) {
		return true
	}
	// A API também pode responder 422 quando o teste de JSON Patch falha.
	message := err.Error()
	return apierrors.IsInvalid(err) &&
		strings.Contains(message, "/metadata/resourceVersion") && strings.Contains(message, "test failed")
}

func claimable(stack *unstructured.Unstructured, req execution.Request, intent map[string]any, token string, workflowUID ...string) (bool, error) {
	if stack == nil {
		return false, errClaimUnknown
	}
	desired := req.Intent
	suspended, _, suspendErr := unstructured.NestedBool(stack.Object, "spec", "suspend")
	run, _, runErr := unstructured.NestedMap(stack.Object, "status", "execution")
	existing, _, claimErr := unstructured.NestedFieldNoCopy(stack.Object, "status", "claim")
	if suspendErr != nil || runErr != nil || claimErr != nil {
		return false, errClaimUnknown
	}
	if stack.GetName() != desired.Stack || stack.GetNamespace() != desired.Namespace ||
		string(stack.GetUID()) != desired.UID || !execution.MatchesGeneration(stack, desired.Generation, run) ||
		stack.GetAnnotations()[api.RevisionAnnotation] != desired.RevisionAnnotation ||
		(!stack.GetDeletionTimestamp().IsZero()) != desired.Deleting ||
		suspended || existing != nil || run["cancelling"] == true ||
		run["workflow"] != req.Workflow || run["intentHash"] != req.IntentHash ||
		!reflect.DeepEqual(run["intent"], intent) {
		return false, errClaimRejected
	}
	if binding := desired.RunRequest; binding != nil {
		if len(workflowUID) != 1 || !execution.ValidOpaque(workflowUID[0]) ||
			(run["workflowUID"] != nil && run["workflowUID"] != "" && run["workflowUID"] != workflowUID[0]) ||
			(run["authorization"] != nil && run["authorization"] != "" && run["workflowUID"] != workflowUID[0]) {
			return false, errClaimRejected
		}

		saved, _, err := unstructured.NestedMap(stack.Object, "status", "execution", "runRequest")
		expected, convertErr := runtime.DefaultUnstructuredConverter.ToUnstructured(binding)
		base, _, baseErr := unstructured.NestedMap(stack.Object, "status", "execution", "baseIntent")
		wire, marshalErr := json.Marshal(base)
		if err != nil || convertErr != nil || baseErr != nil || marshalErr != nil || !reflect.DeepEqual(saved, expected) ||
			fmt.Sprintf("%x", sha256.Sum256(wire)) != binding.BaseIntentHash || base["uid"] != desired.UID ||
			base["stack"] != desired.Stack || base["namespace"] != desired.Namespace || base["generation"] != desired.Generation ||
			base["revisionAnnotation"] != desired.RevisionAnnotation || base["runRequest"] != nil {
			return false, errClaimRejected
		}
	}
	if desired.Deleting {
		snapshot, _, err := unstructured.NestedMap(stack.Object, "status", "deletionIntent")
		if err != nil || !reflect.DeepEqual(snapshot, intent) {
			return false, errClaimRejected
		}
	}
	switch run["phase"] {
	case string(execution.Pending), string(execution.Running), string(execution.Waiting):
		if run["authorization"] == nil || run["authorization"] == "" {
			return false, nil
		}
	case string(execution.AuthorizationRequested):
		if run["authorization"] == token && stack.GetResourceVersion() != "" {
			return true, nil
		}
	}
	return false, errClaimRejected
}

// Only the caller that received the successful create response may proceed.
// Never adopt an existing claim, including after a lost response.
func (s restStacks) requestClaim(ctx context.Context, stack *unstructured.Unstructured, req execution.Request, token, uid string, poll time.Duration) error {
	run, _, _ := unstructured.NestedMap(stack.Object, "status", "execution")
	grant, _, _ := unstructured.NestedMap(run, "grant")
	expiry, _, _ := unstructured.NestedString(grant, "expiresAt")
	end, err := time.Parse(time.RFC3339Nano, expiry)
	if err != nil || !time.Now().Add(time.Second).Before(end) || uid == "" || run["workflowUID"] != uid || grant["token"] != token {
		return errClaimRejected
	}
	o := execution.Object("IaCStackClaim")
	o.SetName("claim-" + req.Workflow)
	o.SetNamespace(s.namespace)
	spec := execution.RequestSpec(req, uid)
	spec["grantID"], spec["authorization"] = grant["id"], token
	o.Object["spec"] = spec
	var created unstructured.Unstructured
	path := s.stackPath("")
	path = append(path[:len(path)-2], "iacstackclaims")
	if err := s.client.Post().AbsPath(path...).MaxRetries(0).Body(o).Do(ctx).Into(&created); err != nil || created.GetUID() == "" || !reflect.DeepEqual(created.Object["spec"], spec) {
		return errClaimUnknown
	}
	for {
		fresh, err := s.Get(ctx, req.Intent.Stack)
		if err != nil {
			return errClaimUnknown
		}
		received, _, _ := unstructured.NestedMap(fresh.Object, "status", "claim")
		if fresh.GetUID() != stack.GetUID() || !execution.MatchesGeneration(fresh, req.Intent.Generation, run) || fresh.GetAnnotations()[api.RevisionAnnotation] != req.Intent.RevisionAnnotation || fresh.GetDeletionTimestamp().IsZero() != stack.GetDeletionTimestamp().IsZero() || !time.Now().Add(time.Second).Before(end) {
			return errClaimRejected
		}
		if received != nil {
			if received["uid"] != string(created.GetUID()) || received["grantID"] != grant["id"] || received["workflowUID"] != uid || received["authorization"] != token || received["workflow"] != req.Workflow || received["intentHash"] != req.IntentHash {
				return errClaimRejected
			}
			return nil
		}
		select {
		case <-ctx.Done():
			return errClaimDeadline
		case <-time.After(poll):
		}
	}
}
