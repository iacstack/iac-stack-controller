// Package tekton implements the optional inline PipelineRun execution profile.
package tekton

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"regexp"

	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/apimachinery/pkg/util/validation"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

type M = map[string]any
type Object = unstructured.Unstructured

func obj(v any) M         { m, _ := v.(M); return m }
func str(v any) string    { s, _ := v.(string); return s }
func arr(v any) []any     { a, _ := v.([]any); return a }
func wire(v any) string   { b, _ := json.Marshal(v); return string(b) }
func Digest(v any) string { return fmt.Sprintf("%x", sha256.Sum256([]byte(wire(v)))) }

var digest = regexp.MustCompile("^[0-9a-f]{64}$")

type PipelineRef struct {
	Name   string `json:"name"`
	SHA256 string `json:"sha256"`
}
type Config struct {
	ReviewDigest                      bool
	Namespace, NamespaceMode, Account string
	Pipeline                          PipelineRef
}
type Adapter struct {
	client.Client
	Reader       client.Reader
	Registration M
	Config
}

func (c Config) Validate() error {
	if (c.NamespaceMode == "stack" && c.Namespace != "") || (c.NamespaceMode != "stack" && (c.NamespaceMode != "" || len(validation.IsDNS1123Label(c.Namespace)) > 0)) ||
		len(validation.IsDNS1123Subdomain(c.Account)) > 0 || len(validation.IsDNS1123Subdomain(c.Pipeline.Name)) > 0 || !digest.MatchString(c.Pipeline.SHA256) {
		return fmt.Errorf("invalid Tekton placement, account or Pipeline digest")
	}
	return nil
}
func (a *Adapter) ForStackNamespace(ns string) (ex.Engine, error) {
	b := *a
	if b.NamespaceMode == "stack" {
		b.Namespace = ns
		b.NamespaceMode = ""
	}
	return &b, b.Validate()
}
func (a *Adapter) Snapshot() M {
	s := a.Config.Snapshot()
	if a.Registration != nil {
		s["registration"] = a.Registration
	}
	return s
}

func (c Config) Snapshot() M {
	s := M{"engine": "tekton", "apiVersion": "tekton.dev/v1", "kind": "PipelineRun", "namespace": c.Namespace, "serviceAccountName": c.Account, "pipelineRef": c.Pipeline.Name, "sha256": c.Pipeline.SHA256, "controllerClaim": true}
	if c.ReviewDigest {
		s["reviewDigest"] = true
	}
	return s
}

func Native(kind string) *Object {
	v := "v1"
	if kind == "CustomRun" {
		v = "v1beta1"
	}
	o := &Object{}
	o.SetGroupVersionKind(schema.GroupVersionKind{Group: "tekton.dev", Version: v, Kind: kind})
	return o
}

const gateVersion = "iacstack.io/v1alpha1"
const gateKind = "IaCStackApprovalGate"

func custom(ref M) bool {
	return ref["kind"] == gateKind && ref["apiVersion"] == gateVersion && str(ref["name"]) == "" && ref["resolver"] == nil
}

// AllowedPipeline checks the native profile before exposing an alias.
func AllowedPipeline(s M) bool { return safePipeline(s) }
func legacyPipeline(s M) bool {
	spaces := arr(s["workspaces"])
	if len(spaces) > 1 || len(spaces) == 1 && obj(spaces[0])["name"] != "work" {
		return false
	}
	if len(arr(s["finally"])) > 0 {
		return false
	}
	found := map[string]bool{}
	for _, v := range arr(s["tasks"]) {
		task := obj(v)
		name := str(task["name"])
		if found[name] || task["matrix"] != nil || task["onError"] == "continue" || (task["retries"] != nil && wire(task["retries"]) != "0") {
			return false
		}
		found[name] = true
		switch name {
		case "approval":
			if !custom(obj(task["taskRef"])) || task["taskSpec"] != nil {
				return false
			}
		case "plan", "apply":
			inline := obj(task["taskSpec"])
			if task["taskRef"] != nil || len(arr(inline["steps"])) == 0 || len(arr(inline["sidecars"])) > 0 {
				return false
			}
			for _, v := range arr(inline["steps"]) {
				step := obj(v)
				if step["ref"] != nil || step["onError"] == "continue" || (step["retries"] != nil && wire(step["retries"]) != "0") {
					return false
				}
			}
		default:
			return false
		}
	}
	return found["plan"] && found["apply"]
}
func params(req ex.Request) []any { return []any{M{"name": "intent", "value": wire(req)}} }
func (a *Adapter) Create(ctx context.Context, req ex.Request) error {
	p := Native("Pipeline")
	if err := a.Reader.Get(ctx, client.ObjectKey{Namespace: a.Namespace, Name: a.Pipeline.Name}, p); err != nil {
		return err
	}
	spec := obj(p.Object["spec"])
	if !p.GetDeletionTimestamp().IsZero() || Digest(spec) != a.Pipeline.SHA256 || !safePipeline(spec) || (a.Registration != nil && string(p.GetUID()) != a.Registration["templateUID"]) {
		return fmt.Errorf("untrusted Pipeline definition or unsupported task topology")
	}
	pr := Native("PipelineRun")
	pr.SetName(req.Workflow)
	pr.SetNamespace(a.Namespace)
	pr.SetAnnotations(map[string]string{"iacstack.io/stack": req.Intent.Stack, "iacstack.io/namespace": req.Intent.Namespace, "iacstack.io/uid": req.Intent.UID})
	body := M{"pipelineSpec": spec, "params": params(req), "taskRunTemplate": M{"serviceAccountName": a.Account}, "timeouts": M{"pipeline": "26h0m0s"}}
	if len(arr(spec["workspaces"])) > 0 {
		body["workspaces"] = []any{M{"name": "work", "volumeClaimTemplate": M{"spec": M{"accessModes": []any{"ReadWriteOnce"}, "resources": M{"requests": M{"storage": "1Gi"}}}}}}
	}
	if a.Registration != nil {
		annotations := pr.GetAnnotations()
		annotations["iacstack.io/native-binding"] = wire(a.Snapshot())
		pr.SetAnnotations(annotations)
	}
	pr.Object["spec"] = body
	return a.Client.Create(ctx, pr)
}
func (a *Adapter) parent(ctx context.Context, req ex.Request) (*Object, error) {
	pr := Native("PipelineRun")
	if err := a.Reader.Get(ctx, client.ObjectKey{Namespace: a.Namespace, Name: req.Workflow}, pr); err != nil {
		return nil, client.IgnoreNotFound(err)
	}
	return pr, nil
}

// Matches checks the same execution binding for read-only history discovery.
func (a *Adapter) Matches(pr *Object, req ex.Request) bool { return a.valid(pr, req) }

func (a *Adapter) valid(pr *Object, req ex.Request) bool {
	s := obj(pr.Object["spec"])
	annotations := pr.GetAnnotations()
	return pr.GetName() == req.Workflow && pr.GetNamespace() == a.Namespace && pr.GroupVersionKind() == Native("PipelineRun").GroupVersionKind() && pr.GetUID() != "" && (req.NativeUID == "" || string(pr.GetUID()) == req.NativeUID) && annotations["iacstack.io/uid"] == req.Intent.UID && annotations["iacstack.io/namespace"] == req.Intent.Namespace && annotations["iacstack.io/stack"] == req.Intent.Stack &&
		Digest(s["pipelineSpec"]) == a.Pipeline.SHA256 && safePipeline(obj(s["pipelineSpec"])) && s["pipelineRef"] == nil && len(arr(s["taskRunSpecs"])) == 0 &&
		obj(s["taskRunTemplate"])["serviceAccountName"] == a.Account && wire(s["params"]) == wire(params(req))
}
func (a *Adapter) Cancel(ctx context.Context, req ex.Request) error {
	pr, err := a.parent(ctx, req)
	if err != nil || pr == nil {
		return err
	}
	if req.NativeUID == "" || !a.valid(pr, req) {
		return fmt.Errorf("PipelineRun identity changed")
	}
	if obj(pr.Object["spec"])["status"] == "Cancelled" {
		return nil
	}
	patch := []M{{"op": "test", "path": "/metadata/uid", "value": req.NativeUID}, {"op": "test", "path": "/metadata/resourceVersion", "value": pr.GetResourceVersion()}, {"op": "add", "path": "/spec/status", "value": "Cancelled"}}
	return a.Patch(ctx, pr, client.RawPatch(types.JSONPatchType, []byte(wire(patch))))
}

// Children joins status references to actual controlling owners. Labels are
// never evidence. Pin the first observed UID for each role in stack status.
func Children(ctx context.Context, r client.Reader, pr *Object, known M) (map[string]*Object, error) {
	rmap, ok := pipelineRoles(pr)
	if !ok {
		return nil, nil
	}
	result := map[string]*Object{}
	names := map[string]bool{}
	uids := map[types.UID]bool{}
	for _, v := range arr(obj(pr.Object["status"])["childReferences"]) {
		ref := obj(v)
		name := str(ref["name"])
		role, declared := rmap.byName[str(ref["pipelineTaskName"])]
		if !declared || len(validation.IsDNS1123Subdomain(name)) != 0 || names[name] {
			return nil, nil
		}
		names[name] = true
		if role == "" {
			continue
		}
		kind := "TaskRun"
		if role == "approval" {
			kind = "CustomRun"
		} else if role != "plan" && role != "apply" {
			return nil, nil
		}
		child := Native(kind)
		if name == "" || result[role] != nil || ref["kind"] != kind || (ref["apiVersion"] != nil && ref["apiVersion"] != child.GetAPIVersion()) {
			return nil, nil
		}
		if err := r.Get(ctx, client.ObjectKey{Namespace: pr.GetNamespace(), Name: name}, child); err != nil {
			if apierrors.IsNotFound(err) {
				// A first reference can precede visibility of its object. Retry this
				// observation without presenting partial evidence for authorization.
				if known[role] == nil && State(pr) == "Unknown" && str(obj(pr.Object["spec"])["status"]) == "" {
					return nil, err
				}
				return nil, nil
			}
			return nil, err
		}
		if child.GetName() != name || child.GroupVersionKind() != Native(kind).GroupVersionKind() || !Owned(child, pr) || uids[child.GetUID()] || known[role] != nil && known[role] != string(child.GetUID()) {
			return nil, nil
		}
		if rmap.explicit && !validProducerChild(obj(child.Object["spec"]), role, pr) {
			return nil, nil
		}
		uids[child.GetUID()] = true
		result[role] = child
	}
	for role := range known {
		if result[role] == nil {
			return nil, nil
		}
	}
	return result, nil
}
func Owned(child, parent *Object) bool {
	count := 0
	for _, ref := range child.GetOwnerReferences() {
		if ref.Controller != nil && *ref.Controller {
			count++
		}
	}
	if count != 1 {
		return false
	}
	owner := metav1.GetControllerOf(child)
	return owner != nil && child.GetUID() != "" && parent.GetUID() != "" && owner.UID == parent.GetUID() && owner.Kind == parent.GetKind() && owner.APIVersion == parent.GetAPIVersion() && owner.Name == parent.GetName() && child.GetNamespace() == parent.GetNamespace() && child.GetDeletionTimestamp().IsZero()
}
