package cli

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"reflect"
	"regexp"
	"strings"
	"unicode/utf8"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	ex "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	yaml "go.yaml.in/yaml/v3"
	sy "sigs.k8s.io/yaml"
)

func contractFile(path string, dest any) error { return loadContract(path, dest, nil) }
func loadContract(path string, dest any, sum *string) error {
	f, e := os.Open(path)
	if e != nil {
		return e
	}
	defer f.Close()
	raw, e := io.ReadAll(io.LimitReader(f, 1048577))
	if e != nil || len(raw) > 1048576 {
		return flag.ErrHelp
	}
	if sum != nil {
		*sum = fmt.Sprintf("%x", sha256.Sum256(bytes.ReplaceAll(raw, []byte("\r\n"), []byte("\n"))))
	}
	var doc yaml.Node
	d := yaml.NewDecoder(bytes.NewReader(raw))
	if d.Decode(&doc) != nil || d.Decode(&yaml.Node{}) != io.EOF {
		return flag.ErrHelp
	}
	var plain func(*yaml.Node) bool
	plain = func(n *yaml.Node) bool {
		if n.Anchor != "" || n.Kind == yaml.AliasNode || n.Tag == "!!merge" {
			return false
		}
		for i, c := range n.Content {
			if n.Kind == yaml.MappingNode && i%2 == 0 && c.Tag != "!!str" || !plain(c) {
				return false
			}
		}
		return true
	}
	if !plain(&doc) {
		return flag.ErrHelp
	}
	return sy.UnmarshalStrict(raw, dest)
}

func runContract(args []string, out, stderr io.Writer) int {
	return contractCommand(context.Background(), args, out, stderr, openLab)
}
func contractCommand(parent context.Context, args []string, out, stderr io.Writer, open labOpener) int {
	const help = "iacstack contract validate|test FILE [--profile FILE] [--output text|json] [--case C09] [--mode offline|cluster --context NAME --namespace iacstack-lab --lab-config FILE --lab-uid UID --execute-lab]"
	if len(args) == 1 && args[0] == "--help" || len(args) == 2 && args[1] == "--help" {
		fmt.Fprintln(out, help)
		return 0
	}
	if len(args) < 2 || args[0] != "validate" && args[0] != "test" {
		fmt.Fprintln(stderr, help)
		return exitInvalid
	}
	name, path := args[0], args[1]
	f := flag.NewFlagSet("contract", flag.ContinueOnError)
	f.SetOutput(io.Discard)
	profile := f.String("profile", "", "")
	format := f.String("output", "text", "")
	scenario := f.String("case", "", "")
	mode := f.String("mode", "offline", "")
	ctx := f.String("context", "", "")
	ns := f.String("namespace", "", "")
	cfg := f.String("lab-config", "", "")
	uid := f.String("lab-uid", "", "")
	execute := f.Bool("execute-lab", false, "")
	var fileHash string
	receipt := labReceipt{Effect: "none", Cleanup: "not-needed"}
	engine, proof := "unknown", "offline"
	emit := func(code int, where, reason string) int {
		if *format == "json" {
			if json.NewEncoder(out).Encode(ex.Data{"code": code, "file": path, "path": where, "engine": engine, "case": *scenario, "reason": reason, "proof": proof, "effect": receipt.Effect, "cleanup": receipt.Cleanup, "receipt": receipt.UID, "resource": receipt.Name}) != nil {
				return exitOperational
			}
		} else {
			fmt.Fprintln(out, engine, proof, where, reason, receipt.Name, receipt.UID, receipt.Cleanup)
		}
		return code
	}
	if f.Parse(args[2:]) != nil || f.NArg() != 0 || *format != "text" && *format != "json" || *mode != "offline" && *mode != "cluster" || name == "validate" && (*scenario != "" || *mode != "offline") || *mode == "cluster" && (*ns == "" || *ctx == "") || *mode == "offline" && (*ns != "" || *ctx != "" || *cfg != "" || *uid != "" || *execute) {
		return emit(2, "options", "InvalidOptions")
	}
	if *scenario != "" && !regexp.MustCompile("^C(0[1-9]|[12][0-9]|30)$").MatchString(*scenario) {
		*scenario = ""
		return emit(2, "case", "UnknownCase")
	}
	var obj struct {
		APIVersion string  `json:"apiVersion"`
		Kind       string  `json:"kind"`
		Metadata   ex.Data `json:"metadata"`
		Spec       ex.Data `json:"spec"`
	}
	if err := loadContract(path, &obj, &fileHash); err != nil {
		if _, ok := err.(*os.PathError); ok {
			return emit(5, "file", "Unreadable")
		}
		return emit(2, "file", "InvalidDocument")
	}
	ref, _ := obj.Metadata["name"].(string)
	if ref == "" {
		return emit(2, "metadata.name", "MissingName")
	}
	switch obj.APIVersion + "/" + obj.Kind {
	case "iacstack.io/v1alpha1/IaCStack", "iacstack.io/v1beta1/IaCStack":
		if *profile != "" || *mode != "offline" || *scenario != "" {
			return emit(2, "options", "InvalidOptions")
		}
		engine = "IaCStack"
		if api.NormalizeSpec(obj.Spec) != nil {
			return emit(2, "spec.workflowRef", "InvalidOrAmbiguousReference")
		}
		src, _ := obj.Spec["sourceRef"].(map[string]any)
		path, _ := src["path"].(string)
		repo, _ := src["repository"].(string)
		if repo == "" || len(repo) > 512 || !api.ValidModulePath(path) {
			return emit(2, "spec.sourceRef", "InvalidSource")
		}
		if value, present := src["version"]; present {
			version, ok := value.(string)
			if !ok || version == "" || utf8.RuneCountInString(version) > 256 {
				return emit(2, "spec.sourceRef.version", "InvalidSource")
			}
		}
		if value, present := obj.Spec["inputs"]; present {
			inputs, ok := value.(map[string]any)
			if !ok || api.ValidateInputs(inputs) != nil {
				return emit(2, "spec.inputs", "InvalidInputs")
			}
		}
		return emit(0, "spec", "SourceAndReferenceValid")
	case "argoproj.io/v1alpha1/WorkflowTemplate":
		engine = "argo"
		var config argo.WorkflowConfig
		if *profile != "" {
			if contractFile(*profile, &config) != nil || config.TemplateRef.Name != ref {
				return emit(2, "profile", "InvalidProfile")
			}
		} else {
			config.TemplateRef.Name = ref
			config.NamespaceMode = "stack"
			config.ServiceAccountName, _ = obj.Spec["serviceAccountName"].(string)
			config.Parameters.Input.Intent = "intent"
			config.Parameters.Output.Result = "execution-result"
			config.Parameters.Output.ResolvedSource = "execution-binding"
			disabled := false
			config.Contract.Authorization = &disabled
		}
		if config.Validate() != nil {
			return emit(2, "profile", "InvalidProfile")
		}
		var external func(any) bool
		external = func(v any) bool {
			switch x := v.(type) {
			case ex.Data:
				for k, c := range x {
					if k == "templateRef" || k == "workflowTemplateRef" || external(c) {
						return true
					}
				}
			case []any:
				for _, c := range x {
					if external(c) {
						return true
					}
				}
			}
			return false
		}
		if external(obj.Spec) {
			return emit(6, "spec", "ExternalReference")
		}
		if !argo.AllowedTemplate(obj.Spec, config) {
			return emit(2, "spec", "InvalidTemplate")
		}
		entry := false
		templates, _ := obj.Spec["templates"].([]any)
		seen := map[string]bool{}
		for _, v := range templates {
			t, _ := v.(ex.Data)
			n, _ := t["name"].(string)
			if n == "" || seen[n] {
				return emit(2, "spec.templates", "InvalidTemplateName")
			}
			seen[n] = true
			entry = entry || n == obj.Spec["entrypoint"]
		}
		if !entry {
			return emit(2, "spec.entrypoint", "MissingEntrypoint")
		}
	case "tekton.dev/v1/Pipeline":
		engine = "tekton"
		if *profile != "" {
			var c tekton.Config
			if contractFile(*profile, &c) != nil || c.Validate() != nil || c.Pipeline.Name != ref || c.Pipeline.SHA256 != tekton.Digest(obj.Spec) {
				return emit(2, "profile", "InvalidProfile")
			}
		}

		for _, field := range []string{"tasks", "finally"} {
			items, _ := obj.Spec[field].([]any)
			for _, v := range items {
				task, _ := v.(ex.Data)
				ref, _ := task["taskRef"].(ex.Data)
				if ref != nil && !tekton.LocalApprovalRef(ref) {
					return emit(6, "spec."+field, "ExternalReference")
				}
			}
		}
		if !tekton.AllowedPipeline(obj.Spec) {
			return emit(2, "spec.tasks", "InvalidProducers")
		}
	default:
		return emit(2, "kind", "UnsupportedGVK")
	}
	if !graph(obj.Spec, engine) {
		return emit(2, "spec", "InvalidGraph")
	}
	if name == "validate" {
		return emit(0, "spec", "StaticProfileValid")
	}

	if *scenario != "" && *scenario != "C01" && *scenario != "C09" && *scenario != "C06" && *scenario != "C08" && *scenario != "C14" && *scenario != "C19" {
		return emit(6, "case", "AdditionalEvidenceRequired")
	}
	if *mode == "cluster" {
		proof = "cluster-unverified"
		if !*execute || *cfg == "" || *uid == "" || *profile != "" || *ns != "iacstack-lab" || !labContext.MatchString(*ctx) || fileHash != labPins[engine] || (*scenario != "" && *scenario != "C01") {
			return emit(6, "mode", "ApprovedClusterFixtureRequired")
		}
		client, err := open(*cfg, *ctx)
		if err != nil {
			return emit(5, "context", "LabUnavailable")
		}
		code, reason := exerciseLab(parent, client, engine, *ns, *uid, obj.Spec, &receipt)
		if code == 0 {
			proof = "cluster-plan"
		}
		return emit(code, "lab", reason)
	}
	intent := ex.Intent{Stack: "web", Namespace: "lab", UID: "sample", Generation: 1, Operation: ex.Apply, SourceRef: api.SourceRef{Repository: "lab", Path: "web", Version: "v1"}, Inputs: ex.Data{"label": "007", "enabled": false, "replicas": int64(0), "ports": []any{int64(443), int64(8443)}, "text": "false", "empty": "", "options": ex.Data{"flags": []any{}, "limits": ex.Data{}}}}
	raw, _ := json.Marshal(intent)
	var data ex.Data
	_ = json.Unmarshal(raw, &data)
	request := ex.Request{Identity: ex.AttemptIdentity(data, 1), Intent: intent, PinnedReference: "pinned", Binding: "lab"}
	raw, _ = json.Marshal(request)
	decoded, err := ex.DecodeRequest(raw, request.Workflow)
	if err != nil || !decoded.AcceptsResolution(ex.Resolution{Reference: "pinned", Binding: "lab"}) || decoded.AcceptsResolution(ex.Resolution{Reference: "changed", Binding: "lab"}) || !reflect.DeepEqual(intent.Inputs, decoded.Intent.Inputs) {
		return emit(5, "intent", "SimulationFailed")
	}
	if *scenario == "C06" || *scenario == "C08" || *scenario == "C14" || *scenario == "C19" {
		proof = "offline-reference"
		outcomes, ok := simulateCase(*scenario)
		if !ok {
			return emit(5, "scenario", "ReferenceMismatch")
		}
		return emit(0, "scenario", strings.Join(outcomes, ","))
	}
	if *scenario == "C09" && engine != "tekton" {
		return emit(6, "case", "TektonEvidenceRequired")
	}
	if engine == "tekton" {
		if !tekton.SimulatePlan(obj.Spec, decoded) {
			return emit(5, "spec.tasks", "SimulationFailed")
		}
		proof = "offline-plan"
		return emit(0, "spec", "SyntheticPlanObserved")
	}
	resolved, _ := json.Marshal(ex.ResolvedSource{Identity: decoded.Identity, Resolution: ex.Resolution{Reference: "pinned", Binding: "lab"}})
	result, _ := json.Marshal(ex.Result{Identity: decoded.Identity, Outcome: ex.NoChanges})
	var source ex.ResolvedSource
	var observed ex.Result
	if !ex.DecodeOutput(string(resolved), &source) || !decoded.AcceptsResolution(source.Resolution) || source.Identity != request.Identity || !ex.DecodeOutput(string(result), &observed) || observed.Identity != request.Identity || observed.Outcome != ex.NoChanges {
		return emit(5, "outputs", "SimulationFailed")
	}
	proof = "offline-envelope"
	return emit(0, "spec", "SyntheticEnvelopeAccepted")
}
