package controller

import (
	"context"
	"io"
	"net/http"
	"os"
	"slices"
	"sort"
	"strings"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/catalog"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	core "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/utils/lru"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

var downloads = make(chan struct{}, 4)
var packages = lru.New(64)
var blobClient = &http.Client{Timeout: 5 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}

func blob(ctx context.Context, s CatalogSource, e CatalogEntry) ([]byte, error) {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	select {
	case downloads <- struct{}{}:
		defer func() { <-downloads }()
	case <-ctx.Done():
		return nil, ctx.Err()
	}
	var body io.ReadCloser
	switch s.Mode {
	case "Mounted":
		info, err := os.Lstat(s.Root)
		if err != nil || !info.IsDir() {
			return nil, catalog.ErrInvalid
		}
		root, err := os.OpenRoot(s.Root)
		if err != nil {
			return nil, err
		}
		defer root.Close()
		for path := e.Path; path != ""; {
			info, err := root.Lstat(path)
			if err != nil || info.Mode()&os.ModeSymlink != 0 || path == e.Path && !info.Mode().IsRegular() {
				return nil, catalog.ErrInvalid
			}
			i := strings.LastIndex(path, "/")
			if i < 0 {
				break
			}
			path = path[:i]
		}
		body, err = root.Open(e.Path)
		if err != nil {
			return nil, err
		}
	case "HTTPS":
		request, err := http.NewRequestWithContext(ctx, http.MethodGet, s.Root+"/"+e.Path, nil)
		if err != nil {
			return nil, err
		}
		if s.CredentialFile != "" {
			token, err := os.ReadFile(s.CredentialFile)
			if err != nil || len(token) == 0 {
				return nil, catalog.ErrInvalid
			}
			request.Header.Set("Authorization", "Bearer "+strings.TrimSpace(string(token)))
		}
		response, err := blobClient.Do(request)
		if err != nil {
			return nil, err
		}
		if response.StatusCode != http.StatusOK {
			response.Body.Close()
			return nil, catalog.ErrInvalid
		}
		body = response.Body
	default:
		return nil, catalog.ErrInvalid
	}
	defer body.Close()
	data, err := io.ReadAll(io.LimitReader(body, (256<<10)+1))
	if err != nil || len(data) > 256<<10 || catalog.Digest(data) != e.Digest {
		return nil, catalog.ErrInvalid
	}
	// Recheck availability and digest even on a cache hit. Revocation wins.
	if prior, ok := packages.Get(e.Digest); ok {
		return prior.([]byte), nil
	}
	packages.Add(e.Digest, data)
	return data, nil
}

type childPlan struct {
	id, name, hash, shape string
	spec                  M
	deps                  []string
}
type render struct {
	entry          CatalogEntry
	commit, digest string
	children       map[string]*childPlan
	order          []string
}

func (p PlatformConfig) lookup(namespace string, ref M) (CatalogSource, CatalogEntry, bool) {
	for _, s := range p.Composition.Sources {
		for _, e := range s.Entries {
			if e.Namespace == namespace && e.Name == ref["name"] && e.Version == ref["version"] && e.Digest == ref["digest"] {
				return s, e, true
			}
		}
	}
	return CatalogSource{}, CatalogEntry{}, false
}
func (r *Reconciler) projection(ctx context.Context, e CatalogEntry, p catalog.Package) bool {
	for _, name := range e.Visibility {
		cm := &core.ConfigMap{}
		if r.Reader.Get(ctx, client.ObjectKey{Namespace: r.Platform.Namespace, Name: name}, cm) != nil {
			return false
		}
		raw := []byte(cm.Data["catalog.json"])
		var index catalog.Index
		if len(raw) > 128<<10 || catalog.Strict(raw, &index) != nil || index.Schema != "iacstack.io/catalog/v1" || index.ConfigRevision != r.Platform.Revision {
			return false
		}
		matched := false
		for _, v := range index.Entries {
			if v.Name != e.Name || v.Version != e.Version {
				continue
			}
			if matched || v.Digest != e.Digest || !equal(p.Parameters, v.Parameters) || len(v.ChildIDs) != len(p.Stacks) {
				return false
			}
			for _, child := range p.Stacks {
				if !slices.Contains(v.ChildIDs, child.ID) {
					return false
				}
				if v.Dependencies != nil {
					var names []string
					for _, edge := range arr(child.Spec["dependsOn"]) {
						names = append(names, str(obj(edge)["name"]))
					}
					if !slices.Equal(names, v.Dependencies[child.ID]) {
						return false
					}
				}
			}
			matched = true
		}
		if !matched {
			return false
		}
	}
	return true
}

func childName(o *unstructured.Unstructured, id string) string {
	return "iacsc-" + id + "-" + intentDigest([]any{o.GetNamespace(), string(o.GetUID()), id})[:20]
}

func defaultChild(spec M) {
	if spec["suspend"] == nil {
		spec["suspend"] = false
	}
	life := obj(spec["lifecycle"])
	if life["destroy"] == nil {
		life["destroy"] = false
	}
	if life["deletionPolicy"] == nil {
		life["deletionPolicy"] = "Retain"
	}
	spec["lifecycle"] = life
	if reconc, ok := spec["reconciliation"].(M); ok {
		if reconc["mode"] == nil {
			reconc["mode"] = "Continuous"
		}
		if retry, ok := reconc["retryPolicy"].(M); ok && retry["strategy"] == nil {
			retry["strategy"] = "ExponentialBackoff"
		}
	}
}
func childHash(spec M) string {
	normalized := copyMap(spec)
	delete(normalized, "suspend")
	delete(obj(normalized["lifecycle"]), "destroy")
	return intentDigest(normalized)
}

func (r *Reconciler) render(ctx context.Context, o *unstructured.Unstructured) (*render, string) {
	spec := obj(o.Object["spec"])
	source, entry, ok := r.Platform.lookup(o.GetNamespace(), obj(spec["templateRef"]))
	if !ok {
		return nil, "PinUnavailable"
	}
	data, err := blob(ctx, source, entry)
	if err != nil {
		return nil, "PinUnavailable"
	}
	var p catalog.Package
	if catalog.Strict(data, &p) != nil || p.APIVersion != "catalog.iacstack.io/v1" || p.Name != entry.Name || p.Version != entry.Version || len(p.Stacks) < 1 || len(p.Stacks) > 16 {
		return nil, "InvalidTemplate"
	}
	if !r.projection(ctx, entry, p) {
		return nil, "CatalogMismatch"
	}
	params, err := p.Parameters.Resolve(obj(spec["parameters"]))
	if err != nil {
		return nil, "InvalidParameters"
	}
	plan := &render{entry: entry, commit: source.Commit, children: map[string]*childPlan{}}
	specs := M{}
	for _, s := range p.Stacks {
		id := s.ID
		if validName("id", id, true) != nil || len(id) > 32 || plan.children[id] != nil || s.Spec == nil || api.NormalizeSpec(s.Spec) != nil || p.Bind(s, params) != nil {
			return nil, "InvalidTemplate"
		}
		var typed api.StackSpec
		if catalog.Strict([]byte(canonical(s.Spec)), &typed) != nil || typed.WorkflowRef == nil || !slices.Contains(entry.Workflows, typed.WorkflowRef.Name) || !commitPattern.MatchString(typed.SourceRef.Version) || typed.Lifecycle.Destroy {
			return nil, "InvalidTemplate"
		}
		defaultChild(s.Spec)
		plan.children[id] = &childPlan{id: id, name: childName(o, id), spec: s.Spec}
	}
	edges := 0
	for id, c := range plan.children {
		for _, raw := range arr(c.spec["dependsOn"]) {
			dep := obj(raw)
			local := str(dep["name"])
			target := plan.children[local]
			edges++
			if target == nil || edges > 64 || slices.Contains(c.deps, local) {
				return nil, "InvalidGraph"
			}
			c.deps = append(c.deps, local)
			dep["name"] = target.name
			if dep["checkOutputKeys"] != nil && !r.Platform.OutputContracts.Enabled {
				return nil, "UnsupportedProfile"
			}
		}
		for _, raw := range obj(c.spec["inputRefs"]) {
			ref := obj(raw)
			local := str(ref["stack"])
			target := plan.children[local]
			if target == nil || !slices.Contains(c.deps, local) || !slices.Contains(arr(target.spec["outputs"]), ref["output"]) {
				return nil, "InvalidGraph"
			}
			ref["stack"] = target.name
		}
		child := stackObject()
		child.SetNamespace(o.GetNamespace())
		child.SetName(c.name)
		child.SetUID("00000000-0000-0000-0000-000000000000")
		child.SetGeneration(1)
		child.Object["spec"] = c.spec
		intent, err := Intent(child)
		if err != nil {
			return nil, "InvalidTemplate"
		}
		alias, engine, err := r.resolveStackEngine(ctx, stackReference(child), o.GetNamespace())
		if err != nil || len(obj(c.spec["inputRefs"])) > 0 && !yes(engine.Snapshot()["controllerClaim"]) {
			return nil, "UnsupportedProfile"
		}
		attempt := execution(intent, M{}, "GitOps", 0)
		attempt["integration"], attempt["workflowRef"] = engine.Snapshot(), alias
		if len(obj(intent["inputRefs"])) > 0 {
			// Intent validated the declaration. No producer exists yet.
			// Only the known part can be measured. Reservation decodes
			// the complete snapshot with typed values and provenance.
			raw, err := requestBytes(attempt)
			if err != nil {
				return nil, "InvalidTemplate"
			}
			if len(raw) > ex.MaxRequestBytes {
				return nil, tooLarge
			}
		} else if _, err := reservationRequest(child, attempt); err != nil {
			return nil, envelopeReason(err)
		}
		shape := copyMap(c.spec)
		delete(shape, "inputs")
		delete(shape, "suspend")
		delete(obj(shape["sourceRef"]), "version")
		c.hash, c.shape = childHash(c.spec), intentDigest(shape)
		specs[id] = c.spec
	}
	for len(plan.order) < len(plan.children) {
		var ready []string
		for id, c := range plan.children {
			if slices.Contains(plan.order, id) {
				continue
			}
			if allIncluded(plan.order, c.deps) {
				ready = append(ready, id)
			}
		}
		if len(ready) == 0 {
			return nil, "InvalidGraph"
		}
		sort.Strings(ready)
		plan.order = append(plan.order, ready...)
	}
	plan.digest = intentDigest([]any{entry.Digest, source.Commit, o.GetNamespace(), string(o.GetUID()), specs})
	return plan, ""
}
func allIncluded(list, want []string) bool {
	for _, item := range want {
		if !slices.Contains(list, item) {
			return false
		}
	}
	return true
}
