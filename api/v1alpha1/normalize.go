package v1alpha1

import (
	"fmt"
	"io/fs"
	"k8s.io/apimachinery/pkg/util/validation"
	"regexp"
)

var modulePath = regexp.MustCompile(`^[a-zA-Z0-9][a-zA-Z0-9_./-]*$`)

// NormalizeSpec accepts a private copy of a submitted spec. Never mutate a
// cached object, a frozen attempt or the original Kubernetes representation.
func NormalizeSpec(spec map[string]any) error {
	alias, alternate := spec["pipelineRef"]
	_, canonical := spec["workflowRef"]
	if alternate && canonical {
		return fmt.Errorf("workflowRef and pipelineRef are mutually exclusive")
	}
	if alternate {
		spec["workflowRef"] = alias
		delete(spec, "pipelineRef")
	}
	if alternate || canonical {
		ref, _ := spec["workflowRef"].(map[string]any)
		name, _ := ref["name"].(string)
		if len(validation.IsDNS1123Subdomain(name)) != 0 {
			return fmt.Errorf("invalid workflowRef or pipelineRef name")
		}
	}
	if source, ok := spec["sourceRef"].(map[string]any); ok {
		if _, present := source["path"]; !present {
			source["path"] = "."
		}
	}
	return nil
}

func ValidModulePath(p string) bool {
	return p == "." || (len(p) <= 512 && modulePath.MatchString(p) && fs.ValidPath(p))
}
