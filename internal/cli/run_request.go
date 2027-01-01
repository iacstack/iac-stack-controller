package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	beta "github.com/iacstack/iac-stack-controller/api/v1beta1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/util/validation"
	strictjson "sigs.k8s.io/json"
)

const runRequestResource = "iacstackrunrequests.iacstack.io"
const runRequestUsage = `Usage:
  kubectl iacstack run STACK --name REQUEST [-n NAMESPACE] [--input KEY=VALUE] [--input-json KEY=JSON] [-o json]
  kubectl iacstack requests [--stack STACK] [--phase PHASE] [-n NAMESPACE | -A] [-o json]
  kubectl iacstack request REQUEST [-n NAMESPACE] [-o json]
--input always takes literal text. --input-json takes strict JSON without null.
Repeat either flag for distinct keys. Use only non-sensitive values.
Use one explicit idempotency name per operation. Retrying that name only succeeds
when the entire payload and stack UID/generation/revision preconditions still match.
Submission/Pending is not acceptance, approval or successful execution.
Reads omit values, free-form messages and actor claims.
`

var (
	errRunForbidden   = errors.New("Forbidden")
	errRunNotFound    = errors.New("NotFound")
	errRunExists      = errors.New("AlreadyExists")
	errRunConflict    = errors.New("Conflict")
	errRunInvalid     = errors.New("Invalid")
	errRunOperational = errors.New("Kubernetes operation failed")
	runInputName      = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9_]{0,63}$`)
	runDigest         = regexp.MustCompile(`^[a-f0-9]{64}$`)
)

func categorizeRunRequestError(err error, diagnostic string) error {
	if err == nil {
		return nil
	}
	for _, category := range []struct {
		label string
		err   error
	}{
		{"Forbidden", errRunForbidden}, {"NotFound", errRunNotFound}, {"AlreadyExists", errRunExists},
		{"Conflict", errRunConflict}, {"Invalid", errRunInvalid}, {"BadRequest", errRunInvalid},
	} {
		if strings.Contains(diagnostic, "Error from server ("+category.label+")") {
			return category.err
		}
	}
	return errRunOperational
}

type runRequestOptions struct {
	action, target, name, namespace, stack, phase, output string
	allNamespaces                                         bool
	inputs                                                map[string]any
}

func validRunRequestPhase(phase string) bool {
	switch api.RunRequestPhase(phase) {
	case api.RunRequestPending, api.RunRequestWaitingForDependencies, api.RunRequestWaitingForExecution,
		api.RunRequestAccepted, api.RunRequestRunning, api.RunRequestSucceeded, api.RunRequestFailed,
		api.RunRequestBlocked, api.RunRequestRejected, api.RunRequestCancelled, api.RunRequestExpired:
		return true
	}
	return false
}

func parseRunRequestOptions(args []string) (runRequestOptions, error) {
	opt := runRequestOptions{output: "table", inputs: map[string]any{}}
	invalid := errors.New("invalid individual-request options; see request --help")
	if len(args) == 0 {
		return opt, invalid
	}
	opt.action, args = args[0], args[1:]
	switch opt.action {
	case "run", "request":
		if len(args) == 0 || len(validation.IsDNS1123Subdomain(args[0])) != 0 {
			return opt, invalid
		}
		opt.target, args = args[0], args[1:]
	case "requests":
	default:
		return opt, invalid
	}
	seen := map[string]bool{}
	for len(args) > 0 {
		key, value, inline := strings.Cut(args[0], "=")
		args = args[1:]
		if key == "-A" || key == "--all-namespaces" {
			if inline || opt.action != "requests" || seen["all"] {
				return opt, invalid
			}
			opt.allNamespaces, seen["all"] = true, true
			continue
		}
		if !inline {
			if len(args) == 0 || strings.HasPrefix(args[0], "-") {
				return opt, invalid
			}
			value, args = args[0], args[1:]
		}
		switch key {
		case "-n", "--namespace":
			key, opt.namespace = "namespace", value
		case "-o", "--output":
			key, opt.output = "output", value
		case "--name":
			if opt.action != "run" {
				return opt, invalid
			}
			opt.name = value
		case "--stack":
			if opt.action != "requests" {
				return opt, invalid
			}
			opt.stack = value
		case "--phase":
			if opt.action != "requests" || (!validRunRequestPhase(value) && value != "Unknown") {
				return opt, invalid
			}
			opt.phase = value
		case "--input", "--input-json":
			if opt.action != "run" {
				return opt, invalid
			}
			name, input, ok := strings.Cut(value, "=")
			if _, duplicate := opt.inputs[name]; !ok || duplicate || !runInputName.MatchString(name) {
				return opt, invalid
			}
			if key == "--input-json" {
				if len(input) > execution.MaxRequestBytes || !utf8.ValidString(input) {
					return opt, invalid
				}
				var decoded any
				fields, err := strictjson.UnmarshalStrict([]byte(input), &decoded)
				if err != nil || len(fields) != 0 {
					return opt, errors.New("invalid --input-json value. Supply one JSON value per key")
				}
				opt.inputs[name] = decoded
			} else {
				opt.inputs[name] = input
			}
			continue
		default:
			return opt, invalid
		}
		if value == "" || seen[key] {
			return opt, invalid
		}
		seen[key] = true
	}
	if (opt.namespace != "" && len(validation.IsDNS1123Label(opt.namespace)) != 0) ||
		(opt.stack != "" && len(validation.IsDNS1123Subdomain(opt.stack)) != 0) ||
		(opt.action == "run" && len(validation.IsDNS1123Subdomain(opt.name)) != 0) ||
		(opt.output != "json" && opt.output != "table") || (opt.allNamespaces && opt.namespace != "") {
		return opt, invalid
	}
	if opt.action == "run" && api.ValidateOverrides(opt.inputs) != nil {
		return opt, errors.New("invalid runtime overrides. Check names, value types and size limits")
	}
	return opt, nil
}

func individualRequestNamespace(ctx context.Context, namespace string, kube kubeCall) (string, error) {
	if namespace == "" {
		raw, err := captureKube(ctx, kube, "config", "view", "--minify", "-o", "jsonpath={.contexts[0].context.namespace}")
		if err != nil {
			return "", errors.New("could not determine current context namespace")
		}
		namespace = strings.TrimSpace(string(raw))
		if namespace == "" {
			namespace = "default"
		}
	}
	if len(validation.IsDNS1123Label(namespace)) != 0 {
		return "", errors.New("invalid current context namespace")
	}
	return namespace, nil
}

type runRequestDocument struct {
	APIVersion, Kind string
	Metadata         struct {
		Name, Namespace, UID string
		Generation           int64
		CreationTimestamp    string
	}
	Spec   json.RawMessage
	Status struct {
		ObservedGeneration                        int64
		Phase, Reason, Closure, Message           string
		StackRef                                  *api.RunRequestStackRef
		Workflow                                  *api.RunRequestWorkflowRef
		Sequence, Attempt                         int64
		BaseIntentHash, OverridesHash, IntentHash string
		AcceptedAt, StartedAt, FinishedAt         string
	}
}

type individualRequestStack struct {
	Namespace  string `json:"namespace"`
	Name       string `json:"name"`
	UID        string `json:"uid"`
	Generation int64  `json:"generation"`
}

type individualRequestView struct {
	InvalidKey         string                     `json:"invalidKey,omitempty"`
	Closure            string                     `json:"closure,omitempty"`
	Namespace          string                     `json:"namespace"`
	Name               string                     `json:"name"`
	UID                string                     `json:"uid"`
	Stack              individualRequestStack     `json:"stack"`
	Phase              string                     `json:"phase"`
	ControllerObserved bool                       `json:"controllerObserved"`
	Submission         string                     `json:"submission,omitempty"`
	Reason             string                     `json:"reason,omitempty"`
	Workflow           *api.RunRequestWorkflowRef `json:"workflow,omitempty"`
	Sequence           int64                      `json:"sequence,omitempty"`
	Attempt            *int64                     `json:"attempt,omitempty"`
	BaseIntentHash     string                     `json:"baseIntentHash,omitempty"`
	OverridesHash      string                     `json:"overridesHash,omitempty"`
	IntentHash         string                     `json:"intentHash,omitempty"`
	CreatedAt          string                     `json:"createdAt,omitempty"`
	AcceptedAt         string                     `json:"acceptedAt,omitempty"`
	StartedAt          string                     `json:"startedAt,omitempty"`
	FinishedAt         string                     `json:"finishedAt,omitempty"`
}

// Discovery can return either served representation. Keep new requests on
// the existing wire version so older clusters remain supported.
func servedRequestVersion(v string) bool {
	return v == api.GroupVersion.String() || v == beta.GroupVersion.String()
}

func readRunRequest(raw []byte, strictSpec bool) (runRequestDocument, api.RunRequestSpec, error) {
	var o runRequestDocument
	var spec api.RunRequestSpec
	invalid := errors.New("unexpected individual-request identity or structure")
	if json.Unmarshal(raw, &o) != nil || !servedRequestVersion(o.APIVersion) || o.Kind != "IaCStackRunRequest" ||
		len(validation.IsDNS1123Subdomain(o.Metadata.Name)) != 0 || len(validation.IsDNS1123Label(o.Metadata.Namespace)) != 0 ||
		!execution.ValidOpaque(o.Metadata.UID) || o.Metadata.Generation < 1 {
		return o, spec, invalid
	}
	if strictSpec {
		fields, err := strictjson.UnmarshalStrict(o.Spec, &spec)
		if err != nil || len(fields) != 0 || api.ValidateOverrides(spec.RuntimeOverrides) != nil {
			return o, spec, invalid
		}
		if spec.RuntimeOverrides == nil {
			// Explicit null must not compare equal to an omitted override map.
			var rawSpec map[string]json.RawMessage
			if json.Unmarshal(o.Spec, &rawSpec) != nil || rawSpec["runtimeOverrides"] != nil {
				return o, spec, invalid
			}
		}
	} else if strictjson.UnmarshalCaseSensitivePreserveInts(o.Spec, &spec) != nil {
		return o, spec, invalid
	}
	ref := spec.StackRef
	if len(validation.IsDNS1123Subdomain(ref.Name)) != 0 || !execution.ValidOpaque(ref.UID) || ref.Generation < 1 {
		return o, spec, invalid
	}
	return o, spec, nil
}

func validRequestTime(value string) string {
	if _, err := time.Parse(time.RFC3339, value); err == nil {
		return value
	}
	return ""
}

var invalidOverrideMessage = regexp.MustCompile(`^Check runtimeOverrides\.([A-Za-z][A-Za-z0-9_]{0,63}) against allowedOverrides and protected names\.$`)

func summarizeIndividualRequest(o runRequestDocument, spec api.RunRequestSpec) individualRequestView {
	m, s := o.Metadata, o.Status
	v := individualRequestView{Namespace: m.Namespace, Name: m.Name, UID: m.UID,
		Stack: individualRequestStack{m.Namespace, spec.StackRef.Name, spec.StackRef.UID, spec.StackRef.Generation},
		Phase: "Pending", CreatedAt: validRequestTime(m.CreationTimestamp)}
	if s.ObservedGeneration != m.Generation {
		if s.Phase != "" {
			v.Phase = "Unknown"
		}
		return v
	}
	if s.StackRef != nil && *s.StackRef != spec.StackRef {
		v.Phase = "Unknown"
		return v
	}
	v.ControllerObserved = true
	if !validRunRequestPhase(s.Phase) {
		v.Phase = "Unknown"
		return v
	}
	v.Phase = s.Phase
	switch s.Closure {
	case "Confirmed", "NotStarted", "Unknown", "Active":
		v.Closure = s.Closure
	}
	if reasonCode.MatchString(s.Reason) {
		v.Reason = s.Reason
		if s.Phase == "Rejected" && (s.Reason == "InvalidOverrides" || s.Reason == "OverrideNotAllowed" || s.Reason == "InvalidOverrideValue") {
			if match := invalidOverrideMessage.FindStringSubmatch(s.Message); match != nil {
				if _, exists := spec.RuntimeOverrides[match[1]]; exists {
					v.InvalidKey = match[1]
				}
			}
		}
	}
	if s.Workflow != nil && len(validation.IsDNS1123Subdomain(s.Workflow.Name)) == 0 &&
		len(validation.IsDNS1123Label(s.Workflow.Namespace)) == 0 && (s.Workflow.UID == "" || execution.ValidOpaque(s.Workflow.UID)) {
		v.Workflow = s.Workflow
	}
	if s.Sequence > 0 {
		v.Sequence = s.Sequence
		if s.Attempt >= 0 {
			a := s.Attempt
			v.Attempt = &a
		}
	}
	if runDigest.MatchString(s.BaseIntentHash) {
		v.BaseIntentHash = s.BaseIntentHash
	}
	if runDigest.MatchString(s.OverridesHash) {
		v.OverridesHash = s.OverridesHash
	}
	if runDigest.MatchString(s.IntentHash) {
		v.IntentHash = s.IntentHash
	}
	v.AcceptedAt, v.StartedAt, v.FinishedAt = validRequestTime(s.AcceptedAt), validRequestTime(s.StartedAt), validRequestTime(s.FinishedAt)
	return v
}

func runIndividualRequestCLI(ctx context.Context, opt runRequestOptions, kube kubeCall, out io.Writer) error {
	if !opt.allNamespaces {
		var err error
		opt.namespace, err = individualRequestNamespace(ctx, opt.namespace, kube)
		if err != nil {
			return err
		}
	}
	if opt.action == "run" {
		return submitIndividualRequest(ctx, opt, kube, out)
	}
	args := []string{"-n", opt.namespace, "get", runRequestResource}
	if opt.allNamespaces {
		args = []string{"get", runRequestResource, "--all-namespaces"}
	}
	if opt.action == "request" {
		args = append(args, opt.target)
	}
	args = append(args, "-o", "json")
	raw, err := captureKube(ctx, kube, args...)
	if err != nil {
		return fmt.Errorf("could not read individual requests: %w", safeRunError(err))
	}
	if opt.action == "request" {
		o, spec, err := readRunRequest(raw, false)
		if err != nil {
			return err
		}
		if o.Metadata.Namespace != opt.namespace || o.Metadata.Name != opt.target {
			return errors.New("unexpected individual-request identity")
		}
		return printIndividualRequests(out, []individualRequestView{summarizeIndividualRequest(o, spec)}, opt.output, false)
	}
	var list struct{ Items []json.RawMessage }
	if json.Unmarshal(raw, &list) != nil || list.Items == nil {
		return errors.New("invalid individual-request list")
	}
	rows := make([]individualRequestView, 0, len(list.Items))
	for _, item := range list.Items {
		o, spec, err := readRunRequest(item, false)
		if err != nil {
			return err
		}
		if !opt.allNamespaces && o.Metadata.Namespace != opt.namespace {
			return errors.New("unexpected individual-request namespace")
		}
		v := summarizeIndividualRequest(o, spec)
		if (opt.stack == "" || v.Stack.Name == opt.stack) && (opt.phase == "" || v.Phase == opt.phase) {
			rows = append(rows, v)
		}
	}
	sort.Slice(rows, func(i, j int) bool {
		if rows[i].Namespace != rows[j].Namespace {
			return rows[i].Namespace < rows[j].Namespace
		}
		return rows[i].Name < rows[j].Name
	})
	return printIndividualRequests(out, rows, opt.output, true)
}

func safeRunError(err error) error {
	for _, category := range []error{errRunForbidden, errRunNotFound, errRunExists, errRunConflict, errRunInvalid} {
		if errors.Is(err, category) {
			return category
		}
	}
	return errRunOperational
}

func sameRunRequestSpec(a, b api.RunRequestSpec) bool {
	// Compare the same canonical JSON the apiserver receives. Empty maps are
	// omitted. JSON 1.0 and 1 are equivalent, while "1" is distinct.
	left, lerr := json.Marshal(a)
	right, rerr := json.Marshal(b)
	return lerr == nil && rerr == nil && bytes.Equal(left, right)
}

func submitIndividualRequest(ctx context.Context, opt runRequestOptions, kube kubeCall, out io.Writer) error {
	raw, err := captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstacks.iacstack.io", opt.target, "-o", "json")
	if err != nil {
		return fmt.Errorf("could not read IaCStack: %w", safeRunError(err))
	}
	var stack struct {
		APIVersion, Kind string
		Metadata         struct {
			Name, Namespace, UID, DeletionTimestamp string
			Generation                              int64
			Annotations                             map[string]string
		}
	}
	if json.Unmarshal(raw, &stack) != nil || !servedRequestVersion(stack.APIVersion) || stack.Kind != "IaCStack" ||
		stack.Metadata.Name != opt.target || stack.Metadata.Namespace != opt.namespace || !execution.ValidOpaque(stack.Metadata.UID) ||
		stack.Metadata.Generation < 1 || stack.Metadata.DeletionTimestamp != "" {
		return errors.New("unexpected or deleting IaCStack identity")
	}
	annotation := stack.Metadata.Annotations[api.RevisionAnnotation]
	if !utf8.ValidString(annotation) || utf8.RuneCountInString(annotation) > 256 || strings.ContainsFunc(annotation, unicode.IsControl) {
		return errors.New("IaCStack revision annotation is outside the request contract")
	}
	wanted := api.RunRequestSpec{StackRef: api.RunRequestStackRef{Name: opt.target, UID: stack.Metadata.UID, Generation: stack.Metadata.Generation,
		RevisionAnnotation: annotation}, RuntimeOverrides: opt.inputs}
	object := struct {
		APIVersion string             `json:"apiVersion"`
		Kind       string             `json:"kind"`
		Metadata   map[string]string  `json:"metadata"`
		Spec       api.RunRequestSpec `json:"spec"`
	}{beta.GroupVersion.String(), "IaCStackRunRequest", map[string]string{"name": opt.name, "namespace": opt.namespace}, wanted}
	body, err := json.Marshal(object)
	if err != nil {
		return errors.New("could not encode individual request")
	}
	var created bytes.Buffer
	createErr := kube(ctx, bytes.NewReader(body), &created, "-n", opt.namespace, "create", "--validate=strict", "-f", "-", "-o", "json")
	source, submission := created.Bytes(), "Created"
	if createErr != nil {
		switch safeRunError(createErr) {
		case errRunForbidden, errRunNotFound, errRunInvalid:
			return fmt.Errorf("request submission failed: %w", safeRunError(createErr))
		}
		// A timeout/transport error may have committed the immutable object.
		// Read the same name; never patch, replace or choose a second identity.
		source, err = captureKube(ctx, kube, "-n", opt.namespace, "get", runRequestResource, opt.name, "-o", "json")
		if err != nil {
			return fmt.Errorf("submission not confirmed; inspect or retry the same request name: %w", safeRunError(err))
		}
		submission = "Existing"
	}
	o, spec, err := readRunRequest(source, true)
	if err != nil {
		if createErr != nil {
			return errors.New("Conflict: the existing request could not be matched to the full payload; it was not changed")
		}
		return errors.New("submission response could not be confirmed; inspect the same request name")
	}
	if o.Metadata.Name != opt.name || o.Metadata.Namespace != opt.namespace || !sameRunRequestSpec(spec, wanted) {
		return errors.New("Conflict: existing request payload or stack preconditions differ; it was not changed")
	}
	v := summarizeIndividualRequest(o, spec)
	v.Submission = submission
	return printIndividualRequests(out, []individualRequestView{v}, opt.output, false)
}

func printIndividualRequests(out io.Writer, rows []individualRequestView, format string, list bool) error {
	if format == "json" {
		if list {
			return json.NewEncoder(out).Encode(rows)
		}
		return json.NewEncoder(out).Encode(rows[0])
	}
	if _, err := fmt.Fprintln(out, "NAMESPACE\tNAME\tSTACK\tREQUEST_PHASE\tCONTROLLER_OBSERVED\tWORKFLOW\tSUBMISSION\tREASON\tCLOSURE"); err != nil {
		return err
	}
	for _, row := range rows {
		if row.InvalidKey != "" {
			row.Reason += " (runtimeOverrides." + row.InvalidKey + ")"
		}
		workflow := "-"
		if row.Workflow != nil {
			workflow = row.Workflow.Namespace + "/" + row.Workflow.Name
		}
		if _, err := fmt.Fprintf(out, "%s\t%s\t%s\t%s\t%t\t%s\t%s\t%s\t%s\n", row.Namespace, row.Name, row.Stack.Name, row.Phase, row.ControllerObserved, workflow, row.Submission, row.Reason, row.Closure); err != nil {
			return err
		}
	}
	return nil
}

type runRequestAttemptView struct {
	Name           string `json:"name"`
	Namespace      string `json:"namespace"`
	UID            string `json:"uid"`
	BaseIntentHash string `json:"baseIntentHash"`
	OverridesHash  string `json:"overridesHash"`
}

func projectIndividualRequestBinding(raw []byte, s fleetStack, v *stackView) {
	type reference struct{ Name, UID, BaseIntentHash, OverridesHash string }
	var o struct {
		Status struct {
			Execution struct {
				RunRequest *reference
				Intent     struct {
					UID        string
					RunRequest *reference
				}
				Sequence int64
			}
		}
	}
	if json.Unmarshal(raw, &o) != nil {
		return
	}
	x := o.Status.Execution
	if x.Sequence < 1 || x.Intent.UID != s.Metadata.UID || x.RunRequest == nil || x.Intent.RunRequest == nil ||
		*x.RunRequest != *x.Intent.RunRequest {
		return
	}
	r := x.RunRequest
	if len(validation.IsDNS1123Subdomain(r.Name)) != 0 || !execution.ValidOpaque(r.UID) ||
		!runDigest.MatchString(r.BaseIntentHash) || !runDigest.MatchString(r.OverridesHash) {
		return
	}
	v.Execution.RunRequest = &runRequestAttemptView{r.Name, s.Metadata.Namespace, r.UID, r.BaseIntentHash, r.OverridesHash}
}
