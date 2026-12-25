package cli

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net"
	"net/http"
	"net/url"
	"regexp"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	kerr "k8s.io/apimachinery/pkg/api/errors"
	meta "k8s.io/apimachinery/pkg/apis/meta/v1"
	u "k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/apimachinery/pkg/util/wait"
	"k8s.io/client-go/dynamic"
	"k8s.io/client-go/rest"
	"k8s.io/client-go/tools/clientcmd"
)

type labOpener func(string, string) (dynamic.Interface, error)
type labReceipt struct{ Name, UID, Effect, Cleanup string }

var labContext = regexp.MustCompile("^kind-iacstack-[a-z0-9-]{1,40}$")
var labPins = map[string]string{
	"argo":   "bfb9d6d7460de146a5f64f8acec19d67572d4caf139675d24c0170e9e88f291d",
	"tekton": "57e067fc22ee1291f74bfd03221dd0c2bcafbf2fd72789a2eaee1c92a582f970",
}

const labModule = "573cfda87fc2a763c003af674984959945eb4ebb9d7faa5dec3ab1e1fb9f06ca"
const labMarker = "iacstack.io/contract-lab"

var labResources = map[string]schema.GroupVersionResource{
	"argo":      {Group: "argoproj.io", Version: "v1alpha1", Resource: "workflows"},
	"tekton":    {Group: "tekton.dev", Version: "v1", Resource: "pipelineruns"},
	"tasks":     {Group: "tekton.dev", Version: "v1", Resource: "taskruns"},
	"namespace": {Version: "v1", Resource: "namespaces"},
}

// Use only an explicit local Kind profile. Do not merge ambient settings,
// follow redirects, use proxies, invoke helpers or read referenced files.
func openLab(file, name string) (dynamic.Interface, error) {
	bad := errors.New("invalid local lab")
	raw, err := clientcmd.LoadFromFile(file)
	if err != nil || !labContext.MatchString(name) {
		return nil, bad
	}
	selection := raw.Contexts[name]
	if selection == nil || selection.Cluster != name {
		return nil, bad
	}
	c, a := raw.Clusters[selection.Cluster], raw.AuthInfos[selection.AuthInfo]
	if c == nil || a == nil || c.InsecureSkipTLSVerify || c.ProxyURL != "" || len(c.CertificateAuthorityData) == 0 ||
		a.Exec != nil || a.AuthProvider != nil || len(a.ClientCertificateData) == 0 || len(a.ClientKeyData) == 0 {
		return nil, bad
	}
	endpoint, err := url.Parse(c.Server)
	if err != nil || endpoint.Scheme != "https" || !net.ParseIP(endpoint.Hostname()).IsLoopback() || endpoint.User != nil ||
		endpoint.RawQuery != "" || endpoint.Fragment != "" || endpoint.Path != "" || endpoint.Port() == "" {
		return nil, bad
	}
	config := &rest.Config{Host: c.Server, Timeout: 10 * time.Second, Proxy: func(*http.Request) (*url.URL, error) { return nil, nil },
		TLSClientConfig: rest.TLSClientConfig{CAData: c.CertificateAuthorityData, CertData: a.ClientCertificateData, KeyData: a.ClientKeyData}}
	h, err := rest.HTTPClientFor(config)
	if err != nil {
		return nil, bad
	}
	h.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	return dynamic.NewForConfigAndClient(config, h)
}

func labRequest(ns, nonce string) ex.Request {
	intent := ex.Intent{Stack: "contract", Namespace: ns, UID: nonce, Generation: 1, Operation: ex.Apply,
		SourceRef: api.SourceRef{Repository: "local", Path: "typed-inputs", Version: labModule},
		Inputs:    ex.Data{"label": "007", "enabled": false, "replicas": int64(0), "tags": ex.Data{"text": "false"}, "settings": ex.Data{"empty": []any{}, "nested": ex.Data{}, "ports": []any{int64(443), int64(8443)}}}}
	wire, _ := json.Marshal(intent)
	var m ex.Data
	_ = json.Unmarshal(wire, &m)
	return ex.Request{Identity: ex.AttemptIdentity(m, 1), Intent: intent, Binding: "local:typed-inputs:" + nonce, PinnedReference: labModule}
}

func labObject(engine, ns, image string, spec ex.Data, request ex.Request) *u.Unstructured {
	wire, _ := json.Marshal(request)
	p := ex.Data{"name": "intent", "value": string(wire)}
	g := labResources[engine]
	obj := &u.Unstructured{}
	obj.SetAPIVersion(g.GroupVersion().String())
	obj.SetNamespace(ns)
	obj.SetName(request.Workflow)
	obj.SetLabels(map[string]string{labMarker: request.Intent.UID})
	if engine == "argo" {
		obj.SetKind("Workflow")
		spec["arguments"] = ex.Data{"parameters": []any{p}}
		spec["activeDeadlineSeconds"] = int64(180)
		spec["templates"].([]any)[0].(ex.Data)["container"].(ex.Data)["image"] = image
		obj.Object["spec"] = spec
	} else {
		obj.SetKind("PipelineRun")
		step := spec["tasks"].([]any)[0].(ex.Data)["taskSpec"].(ex.Data)["steps"].([]any)[0].(ex.Data)
		step["image"] = image
		obj.Object["spec"] = ex.Data{"pipelineSpec": spec, "params": []any{p}, "taskRunTemplate": ex.Data{"serviceAccountName": "typed-inputs"}, "timeouts": ex.Data{"pipeline": "3m0s"}}
	}
	return obj
}

func labValues(items []any) (map[string]string, bool) {
	out := map[string]string{}
	for _, item := range items {
		v, _ := item.(ex.Data)
		name, _ := v["name"].(string)
		if _, duplicate := out[name]; duplicate || name == "" {
			return nil, false
		}
		out[name], _ = v["value"].(string)
	}
	return out, true
}

func compareLab(ctx context.Context, cl dynamic.Interface, engine string, run *u.Unstructured, r ex.Request) bool {
	if engine == "argo" {
		values, _, _ := u.NestedSlice(run.Object, "status", "outputs", "parameters")
		m, ok := labValues(values)
		var source ex.ResolvedSource
		var result ex.Result
		return ok && ex.DecodeOutput(m["execution-binding"], &source) && source.Identity == r.Identity && r.AcceptsResolution(source.Resolution) &&
			ex.DecodeOutput(m["execution-result"], &result) && result.Identity == r.Identity && result.Outcome == ex.NoChanges
	}
	children, _, _ := u.NestedSlice(run.Object, "status", "childReferences")
	if len(children) != 1 {
		return false
	}
	ref, _ := children[0].(ex.Data)
	n, _ := ref["name"].(string)
	if n == "" || ref["pipelineTaskName"] != "preview" || ref["kind"] != "TaskRun" {
		return false
	}
	child, err := cl.Resource(labResources["tasks"]).Namespace(run.GetNamespace()).Get(ctx, n, meta.GetOptions{})
	if err != nil || child.GetUID() == "" || !tekton.Owned(child, run) || tekton.State(child) != "True" || child.GetDeletionTimestamp() != nil {
		return false
	}
	values, _, _ := u.NestedSlice(child.Object, "status", "results")
	m, ok := labValues(values)
	var signal struct {
		ex.Identity
		ex.Resolution
		UID      string `json:"uid"`
		Decision string `json:"decision"`
	}
	return ok && m["plan-id"] == "none" && m["decision"] == "NoChanges" && ex.DecodeOutput(m["signal"], &signal) &&
		signal.Identity == r.Identity && signal.UID == string(run.GetUID()) && signal.Decision == "NoChanges" && r.AcceptsResolution(signal.Resolution)
}

func exerciseLab(parent context.Context, cl dynamic.Interface, engine, ns, uid string, spec ex.Data, out *labReceipt) (code int, reason string) {
	ctx, cancel := context.WithTimeout(parent, 210*time.Second)
	defer cancel()
	scope, e := cl.Resource(labResources["namespace"]).Get(ctx, ns, meta.GetOptions{})
	if e != nil {
		return 5, "NamespaceUnavailable"
	}
	image := scope.GetAnnotations()["iacstack.io/"+engine+"-lab-image"]
	if string(scope.GetUID()) != uid || scope.GetDeletionTimestamp() != nil || scope.GetLabels()[labMarker] != "v1" ||
		!regexp.MustCompile("^[a-z0-9][a-z0-9./_-]{1,180}@sha256:[0-9a-f]{64}$").MatchString(image) {
		return 6, "UnenrolledLab"
	}
	nonce := make([]byte, 16)
	if _, e = rand.Read(nonce); e != nil {
		return 5, "IdentityUnavailable"
	}
	req := labRequest(ns, hex.EncodeToString(nonce))
	raw, _ := json.Marshal(req)
	if _, e = ex.DecodeRequest(raw, req.Workflow); e != nil || engine == "tekton" && !tekton.SimulatePlan(spec, req) {
		return 5, "SimulationFailed"
	}
	runs := cl.Resource(labResources[engine]).Namespace(ns)
	obj := labObject(engine, ns, image, spec, req)
	out.Name, out.Effect, out.Cleanup = req.Workflow, "unknown", "unconfirmed"
	created, e := runs.Create(ctx, obj, meta.CreateOptions{})
	if e != nil {
		created, e = runs.Get(ctx, req.Workflow, meta.GetOptions{})
	}
	if e != nil || created.GetName() != req.Workflow || created.GetNamespace() != ns || created.GetUID() == "" ||
		created.GetLabels()[labMarker] != req.Intent.UID {
		return 6, "UnknownDelivery"
	}
	id := created.GetUID()
	out.UID, out.Effect = string(id), "lab-run"
	defer func() {
		clean, stop := context.WithTimeout(context.WithoutCancel(parent), 30*time.Second)
		defer stop()
		policy := meta.DeletePropagationForeground
		err := runs.Delete(clean, req.Workflow, meta.DeleteOptions{PropagationPolicy: &policy, Preconditions: &meta.Preconditions{UID: &id}})
		if err == nil || kerr.IsNotFound(err) {
			err = wait.PollUntilContextCancel(clean, time.Second, true, func(ctx context.Context) (bool, error) {
				o, e := runs.Get(ctx, req.Workflow, meta.GetOptions{})
				if kerr.IsNotFound(e) {
					return true, nil
				}
				if e != nil || o.GetUID() != id {
					return false, errors.New("cleanup uncertain")
				}
				return false, nil
			})
			if err == nil {
				out.Cleanup = "confirmed"
				return
			}
		}
		code, reason = 6, "CleanupUnconfirmed"
	}()
	err := wait.PollUntilContextCancel(ctx, time.Second, true, func(ctx context.Context) (bool, error) {
		current, e := runs.Get(ctx, req.Workflow, meta.GetOptions{})
		if e != nil {
			return false, e
		}
		if current.GetUID() != types.UID(out.UID) || current.GetDeletionTimestamp() != nil || current.GetLabels()[labMarker] != req.Intent.UID {
			return false, errors.New("changed")
		}
		phase, _, _ := u.NestedString(current.Object, "status", "phase")
		if engine == "tekton" {
			phase = tekton.State(current)
		}
		switch phase {
		case "Succeeded", "True":
			if compareLab(ctx, cl, engine, current, req) {
				return true, nil
			}
			return false, errors.New("mismatch")
		case "False", "Failed", "Error", "Invalid":
			return false, errors.New("failed")
		}
		return false, nil
	})
	if err != nil {
		return 6, "PlanNotConfirmed"
	}
	return 0, "NoChangesConfirmed"
}
