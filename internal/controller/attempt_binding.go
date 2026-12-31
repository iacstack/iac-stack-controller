package controller

import (
	"regexp"
	"strings"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
)

const ownerPrefix = "iacstack.io/composition-"

var safeIdentifier = regexp.MustCompile("^[a-zA-Z0-9_.:-]{1,253}$")

func fields(m M, keys ...string) M {
	out := M{}
	for _, k := range keys {
		if v, ok := m[k]; ok && v != nil {
			out[k] = v
		}
	}
	return out
}

func freezeParent(o *unstructured.Unstructured, run M) {
	a := o.GetAnnotations()
	if !strings.HasPrefix(o.GetName(), "iacsc-") || a[ownerPrefix+"uid"] == "" {
		return
	}
	parent := M{"namespace": o.GetNamespace()}
	for _, key := range []string{"uid", "name", "childID", "templateVersion", "templateCommit", "templateDigest", "renderDigest"} {
		v := a[ownerPrefix+key]
		if !safeIdentifier.MatchString(v) {
			return
		}
		parent[key] = v
	}
	run["composition"] = parent
}

// Bind only at reservation. Later parent revisions cannot change this identity.
func (r *Reconciler) bindAttempt(o *unstructured.Unstructured, old, next M) {
	run, prior := obj(next["execution"]), obj(old["execution"])
	if run["sequence"] != prior["sequence"] {
		if r.Platform.Composition.Enabled {
			freezeParent(o, run)
		}
		if request := obj(next["lastReconcileRequest"]); request["workflow"] != nil && request["workflow"] == run["workflow"] {
			run["reconcileRequest"] = fields(request, "name", "uid")
		}
	}
}
