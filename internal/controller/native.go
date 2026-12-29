package controller

import (
	"context"
	"fmt"
	"strings"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	core "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// NativeProfile is a placement and trust boundary, never a list of template names.
// One source per stack namespace avoids probing multiple namespaces or engines.
type NativeProfile struct {
	StackNamespace     string          `json:"stackNamespace"`
	Namespace          string          `json:"namespace"`
	ServiceAccountName string          `json:"serviceAccountName"`
	Engine             string          `json:"engine,omitempty"`
	Parameters         argo.Parameters `json:"parameters,omitempty"`
	Check              *CheckProfile   `json:"check,omitempty"`
}

func (p NativeProfile) integration(name, digest string) NamedWorkflow {
	w := NamedWorkflow{Name: name, Engine: p.Engine, Check: p.Check}
	w.Namespace = p.Namespace
	w.ServiceAccountName = p.ServiceAccountName
	w.Contract.ControllerClaim = true
	w.Contract.ReviewDigest = true
	if p.Engine == "tekton" {
		w.PipelineRef = tekton.PipelineRef{Name: name, SHA256: digest}
	} else {
		w.TemplateRef.Name = name
		w.Parameters = p.Parameters
		if w.Parameters == (argo.Parameters{}) {
			w.Parameters.Input.Intent = "intent"
			w.Parameters.Output = argo.OutputParameters{ExecutionProgress: "execution-progress", AuthorizationRequest: "authorization-request", ExecutionResult: "execution-result", ExecutionBinding: "execution-binding", ApprovalRequest: "approval-request"}
		}
	}
	return w
}

func (c Config) validateNative() error {
	seen := map[string]bool{}
	for _, p := range c.NativeWorkflows {
		if seen[p.StackNamespace] || (p.StackNamespace != "*" && (validName("stackNamespace", p.StackNamespace, true) != nil || (!c.Controller.WatchAllNamespaces && p.StackNamespace != c.Controller.StackNamespace))) || (p.Engine == "tekton" && p.Parameters != (argo.Parameters{})) {
			return fmt.Errorf("invalid or ambiguous native workflow scope %q", p.StackNamespace)
		}
		seen[p.StackNamespace] = true
		if err := p.integration("validation", strings.Repeat("0", 64)).Validate(); err != nil {
			return fmt.Errorf("native workflow profile: %w", err)
		}
	}
	return nil
}

func (p NativeProfile) Object() *unstructured.Unstructured {
	if p.Engine == "tekton" {
		return tekton.Native("Pipeline")
	}
	o := argo.WorkflowObject()
	o.SetKind("WorkflowTemplate")
	return o
}

func (r *Reconciler) checkProfile(alias string, engine ex.Engine) (CheckProfile, bool) {
	if engine != nil {
		if ns := str(obj(engine.Snapshot()["registration"])["stackNamespace"]); ns != "" {
			p, _ := r.nativeProfile(ns)
			if p.Check == nil {
				return CheckProfile{}, false
			}
			return *p.Check, true
		}
	}
	v, ok := r.Checks[alias]
	return v, ok
}

func (r *Reconciler) accountUID(ctx context.Context, p NativeProfile) (string, error) {
	sa := &core.ServiceAccount{}
	if err := r.Reader.Get(ctx, client.ObjectKey{Namespace: p.Namespace, Name: p.ServiceAccountName}, sa); err != nil {
		return "", err
	}
	if sa.GetUID() == "" || sa.DeletionTimestamp != nil {
		return "", fmt.Errorf("native runner unavailable")
	}
	return string(sa.UID), nil
}

// Read one approved native object. Never combine a cached template body and a
// live UID. Reject an unsynchronized or stale watch before reserving new work.
func (r *Reconciler) nativeEngine(ctx context.Context, name, ns string) (ex.Engine, error) {
	p, ok := r.nativeProfile(ns)
	if !ok || r.NativeCache == nil || validName("workflowRef.name", name, false) != nil {
		return nil, fmt.Errorf("native reference unavailable")
	}
	key := client.ObjectKey{Namespace: p.Namespace, Name: name}
	cached, live := p.Object(), p.Object()
	if err := r.NativeCache.Get(ctx, key, cached); err != nil {
		return nil, err
	}
	if err := r.Reader.Get(ctx, key, live); err != nil {
		return nil, err
	}
	if live.GetUID() == "" || live.GetDeletionTimestamp() != nil || cached.GetUID() != live.GetUID() || cached.GetResourceVersion() != live.GetResourceVersion() {
		return nil, fmt.Errorf("native reference stale or not authorized")
	}
	account, err := r.accountUID(ctx, p)
	if err != nil {
		return nil, err
	}
	spec := obj(live.Object["spec"])
	digest := argo.TemplateDigest(spec)
	if p.Engine == "tekton" {
		digest = tekton.Digest(spec)
	}
	binding := M{"templateUID": string(live.GetUID()), "digest": digest, "accountUID": account, "stackNamespace": ns}
	w := p.integration(name, str(binding["digest"]))
	if err = w.Validate(); err != nil {
		return nil, err
	}
	if w.Engine == "tekton" {
		if !tekton.AllowedPipeline(spec) {
			return nil, fmt.Errorf("unsupported Pipeline topology")
		}
	} else if !argo.AllowedTemplate(spec, w.WorkflowConfig) {
		return nil, fmt.Errorf("unsupported WorkflowTemplate contract")
	}
	return r.boundEngine(w, binding, spec), nil
}

func (r *Reconciler) boundEngine(w NamedWorkflow, binding, spec M) ex.Engine {
	if w.Engine == "tekton" {
		return &tekton.Adapter{Client: r.Client, Reader: r.Reader, Config: w.Tekton(), Registration: binding}
	}
	return &argo.Adapter{Client: r.Client, Reader: r.Reader, Config: w.WorkflowConfig, Registration: binding, Inline: spec}
}

// RestoreNative observes only the original embedded run. It cannot launch a
// replacement. Reconstruct mappings from installation policy and compare the
// complete snapshot, including the approved ServiceAccount UID, after restart.
func (r *Reconciler) RestoreNative(ctx context.Context, name, ns string, saved M) (ex.Engine, error) {
	p, ok := r.nativeProfile(ns)
	b := obj(saved["registration"])
	if !ok || b["stackNamespace"] != ns || str(b["templateUID"]) == "" || len(str(b["digest"])) != 64 {
		return nil, fmt.Errorf("no native binding")
	}
	account, err := r.accountUID(ctx, p)
	if err != nil {
		return nil, err
	}
	w := p.integration(name, str(b["digest"]))
	adapter := r.boundEngine(w, b, nil)
	if account != b["accountUID"] || w.Validate() != nil || !equal(saved, adapter.Snapshot()) {
		return nil, fmt.Errorf("native binding changed")
	}
	return adapter, nil
}

// A wildcard selects a profile only in the absence of an exact one. A failed
// exact lookup must never authorize a second namespace or service account.
func (r *Reconciler) nativeProfile(ns string) (NativeProfile, bool) {
	if !r.WatchAllNamespaces && r.StackNamespace != "" && ns != r.StackNamespace {
		return NativeProfile{}, false
	}
	if p, ok := r.Native[ns]; ok && ns != "*" {
		return p, true
	}
	if ns == "" || ns == "*" || (!r.WatchAllNamespaces && ns != r.StackNamespace) {
		return NativeProfile{}, false
	}
	p, ok := r.Native["*"]
	return p, ok
}
