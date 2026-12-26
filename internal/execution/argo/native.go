package argo

// AllowedTemplate checks constraints needed for an exact inline execution.
// Authorization of template writers and payload policy belong to the platform.
func AllowedTemplate(spec M, w WorkflowConfig) bool {
	if spec["serviceAccountName"] != w.ServiceAccountName || str(spec["entrypoint"]) == "" || len(arr(spec["templates"])) == 0 || spec["shutdown"] != nil || spec["suspend"] != nil {
		return false
	}
	args := obj(spec["arguments"])
	params := arr(args["parameters"])
	if len(args) != 1 || len(params) != 1 || len(obj(params[0])) != 1 || obj(params[0])["name"] != w.Parameters.Input.Intent {
		return false
	}
	return selfContained(spec, w.ServiceAccountName)
}

func selfContained(v any, account string) bool {
	switch x := v.(type) {
	case M:
		for key, value := range x {
			switch key {
			case "templateRef", "workflowTemplateRef", "podSpecPatch":
				return false
			case "serviceAccountName":
				if value != account {
					return false
				}
			}
			if !selfContained(value, account) {
				return false
			}
		}
	case []any:
		for _, item := range x {
			if !selfContained(item, account) {
				return false
			}
		}
	}
	return true
}
