package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os/exec"
	"strings"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/validation"
)

type doctorObservation struct {
	Check  string `json:"check"`
	Status string `json:"status"`
	Reason string `json:"reason"`
	Action string `json:"action,omitempty"`
}

// doctor deliberately issues only named reads. Never pass through server
// messages, object payloads or credentials in diagnostics.
func doctor(ctx context.Context, args []string, out, stderr io.Writer) int {
	f := flag.NewFlagSet("doctor", flag.ContinueOnError)
	f.SetOutput(stderr)
	ns := f.String("n", "", "stack namespace")
	f.StringVar(ns, "namespace", "", "stack namespace")
	name := f.String("workflow", "", "native workflow name")
	engine := f.String("engine", "argo", "argo or tekton")
	target := f.String("engine-namespace", "", "native engine namespace")
	account := f.String("account", "iacstack-runner", "runner service account")
	system := f.String("controller-namespace", "iacstack-system", "controller namespace")
	deploy := f.String("controller", "iacstack-controller", "controller deployment")
	format := f.String("o", "table", "table or json")
	if err := f.Parse(args); err != nil {
		if err == flag.ErrHelp {
			return 0
		}
		return exitInvalid
	}
	if *target == "" {
		*target = *engine
	}
	if f.NArg() != 0 || (*format != "table" && *format != "json") || (*engine != "argo" && *engine != "tekton") {
		return exitInvalid
	}
	for _, v := range []string{*name, *account, *deploy} {
		if len(validation.IsDNS1123Subdomain(v)) != 0 {
			return exitInvalid
		}
	}
	for _, v := range []string{*ns, *target, *system} {
		if len(validation.IsDNS1123Label(v)) != 0 {
			return exitInvalid
		}
	}
	var rows []doctorObservation
	code := 0
	check := func(namespace, resource, id string, validate func(map[string]any) bool, action string) {
		label := resource + "/" + id
		args := []string{"get", resource, id, "-o", "json", "--request-timeout=5s"}
		if namespace != "" {
			args = append(args, "-n", namespace)
			label = namespace + "/" + label
		}
		call, cancel := context.WithTimeout(ctx, 7*time.Second)
		defer cancel()
		cmd := exec.CommandContext(call, "kubectl", args...)
		var diagnostic bytes.Buffer
		cmd.Stderr = &diagnostic
		data, err := cmd.Output()
		row := doctorObservation{label, "PASS", "Observed", ""}
		var o unstructured.Unstructured
		switch {
		case err != nil && strings.Contains(diagnostic.String(), "(Forbidden)"):
			row.Status, row.Reason, row.Action = "UNKNOWN", "Forbidden", "Check read permissions"
		case err != nil && strings.Contains(diagnostic.String(), "(NotFound)"):
			row.Status, row.Reason, row.Action = "FAIL", "NotFound", action
		case err != nil || json.Unmarshal(data, &o) != nil || o.GetName() != id || o.GetNamespace() != namespace:
			row.Status, row.Reason, row.Action = "UNKNOWN", "Unavailable", "Check cluster context and API availability"
		case o.GetDeletionTimestamp() != nil || validate != nil && !validate(o.Object):
			row.Status, row.Reason, row.Action = "FAIL", "IncompatibleOrNotReady", action
		}
		if row.Status != "PASS" {
			code = exitOperational
		}
		rows = append(rows, row)
	}
	check("", "namespace", *ns, nil, "Check stack namespace")
	for _, plural := range []string{"iacstacks", "iacstackclaims", "iacstackapprovals", "iacstackrunrequests", "iacstackretryrequests", "iacstackcheckrequests", "iacstackreconcilerequests"} {
		check("", "customresourcedefinition", plural+".iacstack.io", func(o map[string]any) bool {
			versions, _, _ := unstructured.NestedSlice(o, "spec", "versions")
			for _, v := range versions {
				m, _ := v.(map[string]any)
				if m["served"] == true && (m["name"] == "v1alpha1" || m["name"] == "v1beta1") {
					return true
				}
			}
			return false
		}, "Check installed CRDs and served versions")
	}
	check(*system, "deployment", *deploy, func(o map[string]any) bool {
		n, _, _ := unstructured.NestedInt64(o, "status", "availableReplicas")
		return n > 0
	}, "Check deployment name and availability")
	check(*target, "serviceaccount", *account, nil, "Check the runner identity in the engine namespace")
	resource := "workflowtemplates.argoproj.io"
	runCRD, runVersion := "workflows.argoproj.io", "v1alpha1"
	action := "Check that Argo Workflows serves argoproj.io/v1alpha1"
	if *engine == "tekton" {
		resource = "pipelines.tekton.dev"
		runCRD, runVersion = "pipelineruns.tekton.dev", "v1"
		action = "Check that Tekton serves tekton.dev/v1 PipelineRun"
	}
	// Reading a template does not establish that the adapter's run API is served.
	check("", "customresourcedefinition", runCRD, func(o map[string]any) bool {
		versions, _, _ := unstructured.NestedSlice(o, "spec", "versions")
		for _, v := range versions {
			m, _ := v.(map[string]any)
			if m["name"] == runVersion && m["served"] == true {
				return true
			}
		}
		return false
	}, action)
	check(*target, resource, *name, func(o map[string]any) bool {
		spec, ok, _ := unstructured.NestedMap(o, "spec")
		if !ok {
			return false
		}
		if *engine == "tekton" {
			return tekton.AllowedPipeline(spec)
		}
		w := argo.WorkflowConfig{ServiceAccountName: *account}
		w.Parameters.Input.Intent = "intent"
		return argo.AllowedTemplate(spec, w)
	}, "Check the engine namespace, native template and contract")
	rows = append(rows, doctorObservation{"execution", "WARN", "NotExecuted", "Confirm profile selection, runtime permissions and backend separately"})
	if *format == "json" {
		if json.NewEncoder(out).Encode(rows) != nil {
			return exitOperational
		}
	} else {
		for _, r := range rows {
			fmt.Fprintln(out, r.Status, r.Check, r.Reason, r.Action)
		}
	}
	return code
}
