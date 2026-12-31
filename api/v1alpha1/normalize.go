package v1alpha1

import (
	"fmt"
	"io/fs"
	"k8s.io/apimachinery/pkg/util/validation"
	"regexp"
	"slices"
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
	// Keep diagnostic filters outside attempt identity only after validating
	// the complete declared selection, including referenced outputs.
	deps, _ := spec["dependsOn"].([]any)
	refs, _ := spec["inputRefs"].(map[string]any)
	total := 0
	for _, v := range deps {
		edge, _ := v.(map[string]any)
		if raw, set := edge["checkOutputKeys"]; set {
			list, _ := raw.([]any)
			total += len(list)
			if len(list) == 0 || total > 32 || edge["checkOnOutputChange"] != true {
				return fmt.Errorf("invalid checkOutputKeys")
			}
			names := make([]string, len(list))
			for i, x := range list {
				names[i], _ = x.(string)
			}
			if err := ValidateOutputNames(names); err != nil {
				return err
			}
			for _, rawRef := range refs {
				ref, _ := rawRef.(map[string]any)
				name, _ := ref["output"].(string)
				if ref["stack"] == edge["name"] && !slices.Contains(names, name) {
					return fmt.Errorf("incomplete checkOutputKeys")
				}
			}
		}
	}
	return nil
}

func ValidModulePath(p string) bool {
	return p == "." || (len(p) <= 512 && modulePath.MatchString(p) && fs.ValidPath(p))
}
