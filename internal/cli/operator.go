package cli

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"regexp"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode"

	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/validation"
)

const operatorUsage = `Usage: kubectl iacstack COMMAND STACK [-n NAMESPACE]
  list [-n NAMESPACE | -A] [-l SELECTOR] [--state STATE] [-o json]
                                        summarize IaCStacks visible to the current Kubernetes identity
  run STACK --name REQUEST [--input KEY=VALUE] [--input-json KEY=JSON] [-n NAMESPACE] [-o json]
                                        submit one immutable named request; does not approve or wait
  requests [--stack STACK] [--phase PHASE] [-n NAMESPACE | -A] [-o json]
  request REQUEST [-n NAMESPACE] [-o json]
                                        inspect individual requests without reading inputs or Argo
  generate workflow [--help]             generate a local native workflow bundle
  contract validate|test FILE           check a native workflow offline by default
  workflows list|describe              inspect visible native templates and pipelines
  history [-o json]                     list retained executions of this stack UID
  describe STACK -n NAMESPACE          inspect the current execution and review
  doctor -n NS --workflow NAME [--engine argo|tekton] [--engine-namespace NS] [--account NAME] [-o json]
  status [--legacy] [-o json] [--sequence N]                      show stack and derived request status
  plan [--raw]                          fetch the pending approval's exact review artifact
  approve|reject --plan-id ID [--field KEY=VALUE]
  check --name REQUEST [-o json]        request one pinned read-only check
  impact                                list possible downstream impacts in this namespace
  retry [--execution-uid UID] [-o json] request a retry of the current failed attempt
  steps [--verbose] [--sequence N]      list observed steps, verbose includes names and IDs
  artifacts [--sequence N] [--step STEP | --node ID] [--artifact NAME]
                                        list node outputs, or stream one exact artifact
  logs [--sequence N] [--raw] (--step STEP | --node ID) [--container NAME]
                                        stream logs from one exact Pod (default container: main)

STEP is an exact display name or full node name. Use steps --verbose and NODE_ID to
disambiguate retries/loops. Legacy positional NAMESPACE is also accepted.
Argo inline reviews use Kubernetes access and the bound digest.
External Argo artifacts require IACSTACK_ARGO_URL (trusted HTTPS) and IACSTACK_ARGO_TOKEN.
`

type operatorOptions struct {
	sequence                                                          int64
	interactive, legacy, verbose, raw, explicitContainer              bool
	checkName                                                         string
	executionUID                                                      string
	action, stack, namespace, step, node, artifact, container, output string
	decisionArgs                                                      []string
}

func parseOperatorOptions(args []string) (opt operatorOptions, err error) {
	invalid := errors.New("invalid command or options; see --help")
	if len(args) < 2 {
		return opt, invalid
	}
	opt.action, opt.stack, args = args[0], args[1], args[2:]
	if len(validation.IsDNS1123Subdomain(opt.stack)) != 0 {
		return opt, invalid
	}
	if len(args) > 0 && !strings.HasPrefix(args[0], "-") {
		opt.namespace, args = args[0], args[1:]
	}
	seen := map[string]bool{}
	if opt.namespace != "" {
		seen["namespace"] = true
	}
	for len(args) > 0 {
		key, value, inline := strings.Cut(args[0], "=")
		args = args[1:]
		if key == "--legacy" {
			if inline || opt.legacy || opt.action != "status" {
				return opt, invalid
			}
			opt.legacy = true
			continue
		}
		if key == "--verbose" || key == "--raw" {
			if inline || seen[key] || (key == "--verbose" && opt.action != "steps") || (key == "--raw" && opt.action != "logs" && opt.action != "plan") {
				return opt, invalid
			}
			seen[key] = true
			opt.verbose, opt.raw = key == "--verbose", key == "--raw"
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
			if (opt.action != "history" && opt.action != "status" && opt.action != "retry" && opt.action != "impact" && opt.action != "check") || (value != "json" && value != "table") {
				return opt, invalid
			}
			key, opt.output = "output", value
		case "--name":
			if opt.action != "check" || len(validation.IsDNS1123Subdomain(value)) != 0 || strings.HasPrefix(value, "impact-") {
				return opt, invalid
			}
			opt.checkName = value
		case "--execution-uid":
			if opt.action != "retry" || !execution.ValidOpaque(value) {
				return opt, invalid
			}
			opt.executionUID = value
		case "--sequence":
			n, e := strconv.ParseInt(value, 10, 64)
			if e != nil || n <= 0 || strconv.FormatInt(n, 10) != value || (opt.action != "status" && opt.action != "steps" && opt.action != "logs" && opt.action != "artifacts") {
				return opt, invalid
			}
			opt.sequence = n
		case "--step":
			opt.step = value
		case "--node":
			opt.node = value
		case "--artifact":
			opt.artifact = value
		case "--container":
			opt.container = value
			opt.explicitContainer = true
		case "--plan-id", "--field":
			opt.decisionArgs = append(opt.decisionArgs, key+"="+value)
		default:
			return opt, invalid
		}
		if value == "" || (key != "--field" && seen[key]) {
			return opt, invalid
		}
		seen[key] = true
	}
	if (opt.namespace != "" && len(validation.IsDNS1123Label(opt.namespace)) != 0) ||
		(opt.node != "" && len(validation.IsDNS1123Subdomain(opt.node)) != 0) ||
		(opt.artifact != "" && len(validation.IsDNS1123Subdomain(opt.artifact)) != 0) ||
		(opt.container != "" && len(validation.IsDNS1123Label(opt.container)) != 0) ||
		(opt.step != "" && opt.node != "") {
		return opt, invalid
	}
	switch opt.action {
	case "describe", "history", "check", "status", "impact", "retry", "plan", "steps":
		if opt.action == "check" && opt.checkName == "" {
			return opt, invalid
		}
		if opt.step+opt.node+opt.artifact+opt.container != "" || len(opt.decisionArgs) != 0 {
			return opt, invalid
		}
	case "approve", "reject":
		if !seen["--plan-id"] || opt.step+opt.node+opt.artifact+opt.container != "" {
			return opt, invalid
		}
	case "artifacts":
		if opt.container != "" || len(opt.decisionArgs) != 0 {
			return opt, invalid
		}
	case "logs":
		if opt.step+opt.node == "" || opt.artifact != "" || len(opt.decisionArgs) != 0 {
			return opt, invalid
		}
		if opt.container == "" {
			opt.container = "main"
		}
	default:
		return opt, invalid
	}
	return opt, nil
}

type kubeCall func(context.Context, io.Reader, io.Writer, ...string) error
type artifactCall func(context.Context, string, io.Writer) error

type operatorMeta struct {
	Name, Namespace, UID string
	Annotations          map[string]string
	OwnerReferences      []struct {
		APIVersion, Kind, Name, UID string
		Controller                  *bool
	}
}

type operatorBinding struct {
	Namespace, Engine, APIVersion, Kind, SHA256                   string
	PipelineRef, TemplateRef, ServiceAccountName, Intent          string
	State, Authorization, Result, ResolvedSource, ApprovalRequest string
	AuthorizationRequired                                         *bool
	Registration                                                  execution.Data
	ControllerClaim, ReviewDigest                                 bool
}

type reviewRef struct{ UID, Digest, PlanID, TaskUID string }

type operatorStack struct {
	Kind, APIVersion string
	Metadata         operatorMeta
	Status           struct {
		Execution struct {
			Workflow, WorkflowUID, IntentHash string
			Sequence                          int64
			Integration                       operatorBinding
			Children                          map[string]string
			Review                            reviewRef
			Approval                          execution.ApprovalGate
		}
	}
}

type operatorNode struct {
	ID, Name, DisplayName, Phase, Type, TemplateName string
	Outputs                                          struct {
		Artifacts []struct {
			Name    string
			Raw     *struct{ Data string }
			Deleted bool
		}
	}
}

type operatorWorkflow struct {
	Kind, APIVersion string
	Metadata         operatorMeta
	Status           struct {
		Nodes map[string]operatorNode
	}
}

func runOperatorCLI(ctx context.Context, args []string, getenv func(string) string, out, stderr io.Writer) int {
	if len(args) == 0 || (len(args) == 1 && (args[0] == "--help" || args[0] == "-h")) {
		fmt.Fprint(out, operatorUsage)
		return 0
	}
	if args[0] == "doctor" {
		return doctor(ctx, args[1:], out, stderr)
	}
	platform := args[0] == "composition" || args[0] == "catalog" || args[0] == "history" && slices.Contains(args, "--receipts") || args[0] == "impact" && slices.Contains(args, "--outputs")
	individualRequestCommand := args[0] == "run" || args[0] == "requests" || args[0] == "request"
	kube := func(ctx context.Context, input io.Reader, output io.Writer, args ...string) error {
		cmd := exec.CommandContext(ctx, "kubectl", args...)
		cmd.Stdin, cmd.Stdout, cmd.Stderr = input, output, stderr
		if platform {
			var diagnostic bytes.Buffer
			cmd.Stderr = &diagnostic
			err := cmd.Run()
			if err != nil && strings.Contains(diagnostic.String(), "(Forbidden)") {
				return errRequestForbidden
			}
			return err
		}
		if individualRequestCommand {
			// API validation errors can contain input values. Only fixed error
			// categories cross the individual-request command boundary.
			var diagnostic bytes.Buffer
			cmd.Stderr = &diagnostic
			return categorizeRunRequestError(cmd.Run(), diagnostic.String())
		}
		if len(args) > 3 && args[3] == requestResource {
			// Keep kubectl diagnostics out of the structured response. Only
			// the API error category is relevant, never the message text.
			var diagnostic bytes.Buffer
			cmd.Stderr = &diagnostic
			err := cmd.Run()
			if err != nil && strings.Contains(diagnostic.String(), "Error from server (Forbidden)") {
				return errRequestForbidden
			}
			return err
		}
		return cmd.Run()
	}
	if platform {
		return runPlatformCLI(ctx, args, getenv, kube, out, stderr)
	}
	if args[0] == "workflows" {
		if err := runWorkflows(ctx, args[1:], kube, out); err != nil {
			fmt.Fprintln(stderr, "iacstack:", err)
			return exitOperational
		}
		return 0
	}
	if individualRequestCommand {
		if len(args) == 2 && (args[1] == "--help" || args[1] == "-h") {
			fmt.Fprint(out, runRequestUsage)
			return 0
		}
		opt, err := parseRunRequestOptions(args)
		if err != nil {
			fmt.Fprintln(stderr, "iacstack:", err)
			return exitInvalid
		}
		if err := runIndividualRequestCLI(ctx, opt, kube, out); err != nil {
			fmt.Fprintln(stderr, "iacstack:", err)
			return exitOperational
		}
		return 0
	}
	if args[0] == "list" {
		if len(args) == 2 && (args[1] == "--help" || args[1] == "-h") {
			fmt.Fprint(out, fleetUsage)
			return 0
		}
		opt, err := parseFleetOptions(args[1:])
		if err != nil {
			fmt.Fprintln(stderr, "iacstack:", err)
			return exitInvalid
		}
		if err := runFleetList(ctx, opt, kube, out, time.Now()); err != nil {
			fmt.Fprintln(stderr, "iacstack:", err)
			return exitOperational
		}
		return 0
	}
	opt, err := parseOperatorOptions(args)
	if err != nil {
		fmt.Fprintln(stderr, "iacstack:", err)
		return exitInvalid
	}
	if file, ok := out.(*os.File); ok {
		if info, e := file.Stat(); e == nil {
			opt.interactive = info.Mode()&os.ModeCharDevice != 0
		}
	}
	fetch := func(ctx context.Context, path string, out io.Writer) error {
		transport, err := operatorArtifactTransport(getenv("CURL_CA_BUNDLE"))
		if err != nil {
			return err
		}
		return fetchOperatorArtifact(ctx, getenv("IACSTACK_ARGO_URL"), getenv("IACSTACK_ARGO_TOKEN"), path, out, transport)
	}
	if err := runOperator(ctx, opt, kube, fetch, out); err != nil {
		fmt.Fprintln(stderr, "iacstack:", err)
		return exitOperational
	}
	return 0
}

func captureKube(ctx context.Context, kube kubeCall, args ...string) ([]byte, error) {
	var buf bytes.Buffer
	if err := kube(ctx, nil, &buf, args...); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func runOperator(ctx context.Context, opt operatorOptions, kube kubeCall, fetch artifactCall, out io.Writer) error {
	if opt.namespace == "" {
		raw, err := captureKube(ctx, kube, "config", "view", "--minify", "-o", "jsonpath={.contexts[0].context.namespace}")
		if err != nil {
			return errors.New("could not determine current context namespace")
		}
		opt.namespace = strings.TrimSpace(string(raw))
		if opt.namespace == "" {
			opt.namespace = "default"
		}
		if len(validation.IsDNS1123Label(opt.namespace)) != 0 {
			return errors.New("invalid current context namespace")
		}
	}
	if (opt.action == "status" || opt.action == "describe") && opt.sequence == 0 {
		return runStackStatus(ctx, opt, kube, out, time.Now())
	}
	raw, err := captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstacks.iacstack.io", opt.stack, "-o", "json")
	if err != nil {
		return errors.New("could not read IaCStack")
	}
	var stack operatorStack
	if json.Unmarshal(raw, &stack) != nil || stack.Kind != "IaCStack" || (stack.APIVersion != "iacstack.io/v1alpha1" && stack.APIVersion != "iacstack.io/v1beta1") ||
		stack.Metadata.Namespace != opt.namespace || stack.Metadata.Name != opt.stack || !execution.ValidOpaque(stack.Metadata.UID) {
		return errors.New("unexpected IaCStack identity")
	}
	if opt.action == "history" || opt.sequence != 0 {
		return readHistory(ctx, opt, stack, kube, fetch, out)
	}
	if opt.action == "check" {
		return submitCheck(ctx, opt, kube, raw, out)
	}
	if opt.action == "impact" {
		return impact(ctx, opt, stack.Metadata.UID, kube, out)
	}
	if opt.interactive && opt.action == "plan" && !opt.raw {
		var plan bytes.Buffer
		if err := operateAttempt(ctx, opt, kube, fetch, &plan, stack, raw); err != nil {
			return err
		}
		if _, err := out.Write(plan.Bytes()); err != nil {
			return err
		}
		return planHints(ctx, opt, kube, out, stack, plan.Bytes())
	}
	return operateAttempt(ctx, opt, kube, fetch, out, stack, raw)
}

// Keep byte verification and the decision on one selected snapshot. A later
// GET of the stack could otherwise select a different attempt during review.
func operateAttempt(ctx context.Context, opt operatorOptions, kube kubeCall, fetch artifactCall, out io.Writer, stack operatorStack, raw []byte) error {
	x := stack.Status.Execution
	if x.Integration.ReviewDigest && x.Approval.Preview == nil && (opt.action == "approve" || opt.action == "plan" || opt.action == "artifacts" && opt.artifact != "" && x.Approval.PlanID != "") {
		return errors.New("required review evidence is unavailable")
	}
	ns, workflow := x.Integration.Namespace, x.Workflow
	if len(validation.IsDNS1123Label(ns)) != 0 || len(validation.IsDNS1123Subdomain(workflow)) != 0 ||
		!execution.ValidOpaque(x.WorkflowUID) {
		return errors.New("IaCStack does not yet identify a Workflow by namespace, name, and UID")
	}
	if opt.action == "retry" {
		return submitRetry(ctx, opt, kube, raw, out)
	}
	verified := ""
	if x.Integration.Engine == "tekton" {
		if opt.action != "reject" {
			dest := out
			if opt.action == "approve" {
				dest = io.Discard
			}
			if err := tektonOperation(ctx, opt, stack, kube, dest); err != nil {
				return err
			}
			if x.Approval.Preview != nil {
				verified = x.Approval.Preview.Digest
			}
			if opt.action != "approve" {
				return nil
			}
		}
	} else if x.Integration.Engine != "" && x.Integration.Engine != "argo" {
		return errors.New("unsupported execution engine")
	}
	// Decisions are bound to the reviewed plan and workflow UID in stack
	// status. Keep the original least-privilege contract: the client need
	// not read Argo Workflows, and the controller revalidates the binding.
	if opt.action == "approve" || opt.action == "reject" {
		g := x.Approval
		if g.Workflow != workflow || g.WorkflowUID != x.WorkflowUID {
			return errors.New("approval gate does not match the recorded Workflow")
		}
		var resolved, diagnostic bytes.Buffer
		verdict := "Approve"
		if opt.action == "reject" {
			verdict = "Reject"
		} else if g.Preview != nil && x.Integration.Engine != "tekton" {
			plan := opt
			plan.action = "plan"
			plan.decisionArgs = nil
			if err := operateAttempt(ctx, plan, kube, fetch, io.Discard, stack, raw); err != nil {
				return err
			}
			verified = g.Preview.Digest
		}
		if runApprovalClient("approval decide", append(opt.decisionArgs, "--decision", verdict), bytes.NewReader(raw), &resolved, &diagnostic, verified) != 0 {
			return errors.New(strings.TrimPrefix(strings.TrimSpace(diagnostic.String()), "iacstack: "))
		}
		if err := kube(ctx, &resolved, out, "create", "-f", "-"); err != nil {
			return errors.New("could not create the approval decision")
		}
		return nil
	}
	wfRaw, err := captureKube(ctx, kube, "-n", ns, "get", "workflows.argoproj.io", workflow, "-o", "json")
	if err != nil {
		return errors.New("could not read the Workflow recorded on this IaCStack")
	}
	var wf operatorWorkflow
	if json.Unmarshal(wfRaw, &wf) != nil || wf.Kind != "Workflow" || wf.APIVersion != "argoproj.io/v1alpha1" ||
		wf.Metadata.Namespace != ns || wf.Metadata.Name != workflow || wf.Metadata.UID != x.WorkflowUID {
		return errors.New("Workflow identity does not match IaCStack status")
	}
	if x.Integration.Registration != nil {
		var native unstructured.Unstructured
		if native.UnmarshalJSON(wfRaw) != nil || verifyNativeBinding(stack, kube, &native) != nil {
			return errHistoryIdentity
		}
	}
	if opt.action == "plan" {
		g := x.Approval
		if g.Workflow != workflow || g.WorkflowUID != x.WorkflowUID {
			return errors.New("approval gate does not match the recorded Workflow")
		}
		var resolved, diagnostic bytes.Buffer
		if runApprovalClient("approval plan-path", nil, bytes.NewReader(raw), &resolved, &diagnostic) != 0 {
			return errors.New(strings.TrimPrefix(strings.TrimSpace(diagnostic.String()), "iacstack: "))
		}
		if g.Preview != nil {
			node, ok := wf.Status.Nodes[g.ArtifactNodeID]
			if !ok || node.ID != g.ArtifactNodeID {
				return errors.New("missing review node")
			}
			return readReview(ctx, fetch, strings.TrimSpace(resolved.String()), g, node, out)
		}
		return fetchReview(ctx, fetch, strings.TrimSpace(resolved.String()), g, out)
	}
	nodes, err := selectOperatorNodes(wf, opt)
	if err != nil {
		return err
	}
	switch opt.action {
	case "steps":
		return showSteps(out, nodes, opt.verbose)
	case "artifacts":
		var rows [][3]string
		for _, node := range nodes {
			for _, art := range node.Outputs.Artifacts {
				if !art.Deleted && len(validation.IsDNS1123Subdomain(art.Name)) == 0 && (opt.artifact == "" || art.Name == opt.artifact) {
					rows = append(rows, [3]string{terminalCell(node.DisplayName), node.ID, art.Name})
				}
			}
		}
		if opt.artifact != "" {
			if len(rows) != 1 {
				return errors.New("output artifact not found or ambiguous; list artifacts and select an exact --node")
			}
			path := operatorArtifactPath(ns, workflow, rows[0][1], rows[0][2])
			if g := x.Approval; g.Preview != nil && g.Artifact == rows[0][2] {
				if g.WorkflowUID != x.WorkflowUID || g.ArtifactNodeID != rows[0][1] {
					return errors.New("review artifact identity mismatch")
				}
				return readReview(ctx, fetch, path, g, wf.Status.Nodes[g.ArtifactNodeID], out)
			}
			return fetch(ctx, path, out)
		}
		sort.Slice(rows, func(i, j int) bool {
			return strings.Join(rows[i][:], "\t") < strings.Join(rows[j][:], "\t")
		})
		fmt.Fprintln(out, "STEP\tNODE_ID\tARTIFACT")
		for _, row := range rows {
			fmt.Fprintln(out, strings.Join(row[:], "\t"))
		}
	case "logs":
		if len(nodes) != 1 || nodes[0].Type != "Pod" {
			return errors.New("logs require exactly one Pod node; choose its --node from steps --verbose")
		}
		return operatorPodLogs(ctx, kube, wf.Metadata, nodes[0].ID, opt.container, opt.raw, out)
	}
	return nil
}

func selectOperatorNodes(wf operatorWorkflow, opt operatorOptions) ([]operatorNode, error) {
	var nodes []operatorNode
	if len(wf.Status.Nodes) == 0 {
		return nil, errors.New("Workflow node status is not available in Kubernetes (not yet recorded or offloaded)")
	}
	for key, node := range wf.Status.Nodes {
		if node.ID != key || len(validation.IsDNS1123Subdomain(key)) != 0 {
			return nil, errors.New("invalid Workflow node identity")
		}
		// Argo uses the Workflow name as the display name of a root Pod.
		// Preserve that native selector and accept the step shown in status.
		if node.Type == "Pod" && node.ID == wf.Metadata.Name && node.TemplateName != "" && (opt.step == "" || opt.step == node.TemplateName) && !opt.verbose {
			node.DisplayName = node.TemplateName
		}
		if (opt.node == "" || opt.node == key) && (opt.step == "" || opt.step == node.DisplayName || opt.step == node.Name) {
			nodes = append(nodes, node)
		}
	}
	if len(nodes) == 0 {
		return nil, errors.New("Workflow node not found; use steps to list exact names and IDs")
	}
	sort.Slice(nodes, func(i, j int) bool {
		if nodes[i].Name != nodes[j].Name {
			return nodes[i].Name < nodes[j].Name
		}
		return nodes[i].ID < nodes[j].ID
	})
	return nodes, nil
}

func terminalCell(value string) string {
	return strings.Map(func(r rune) rune {
		if unicode.IsControl(r) || unicode.In(r, unicode.Cf, unicode.Zl, unicode.Zp) {
			return ' '
		}
		return r
	}, value)
}

func operatorPodLogs(ctx context.Context, kube kubeCall, w operatorMeta, nodeID, container string, rawLogs bool, out io.Writer) error {
	raw, err := captureKube(ctx, kube, "-n", w.Namespace, "get", "pods", "-l", "workflows.argoproj.io/workflow="+w.Name, "-o", "json")
	if err != nil {
		return errors.New("could not list Workflow Pods")
	}
	var list struct {
		Items []struct{ Metadata operatorMeta }
	}
	if json.Unmarshal(raw, &list) != nil {
		return errors.New("invalid Pod list")
	}
	var names []string
	for _, item := range list.Items {
		p := item.Metadata
		if p.Namespace != w.Namespace || len(validation.IsDNS1123Subdomain(p.Name)) != 0 ||
			p.Annotations["workflows.argoproj.io/node-id"] != nodeID {
			continue
		}
		for _, owner := range p.OwnerReferences {
			if owner.APIVersion == "argoproj.io/v1alpha1" && owner.Kind == "Workflow" &&
				owner.Controller != nil && *owner.Controller && owner.Name == w.Name && owner.UID == w.UID {
				names = append(names, p.Name)
				break
			}
		}
	}
	if len(names) != 1 {
		return errors.New("exact Workflow Pod not found or ambiguous (it may have been garbage-collected)")
	}
	if err := streamLogs(ctx, kube, out, rawLogs, "-n", w.Namespace, "logs", "pod/"+names[0], "-c", container); err != nil {
		return errors.New("could not read the selected Pod logs")
	}
	return nil
}

func operatorArtifactPath(namespace, workflow, node, artifact string) string {
	parts := []string{"artifact-files", namespace, "workflows", workflow, node, "outputs", artifact}
	for i := range parts {
		parts[i] = url.PathEscape(parts[i])
	}
	return "/" + strings.Join(parts, "/")
}

var argoBearer = regexp.MustCompile(`^[A-Za-z0-9._~-]+$`)

// Preserve the existing wrapper's CA-bundle interface for private Argo installations.
func operatorArtifactTransport(caPath string) (http.RoundTripper, error) {
	if caPath == "" {
		return nil, nil
	}
	pem, err := os.ReadFile(caPath)
	roots := x509.NewCertPool()
	if err != nil || !roots.AppendCertsFromPEM(pem) {
		return nil, errors.New("CURL_CA_BUNDLE must point to a valid Argo CA bundle")
	}
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.TLSClientConfig = &tls.Config{RootCAs: roots, MinVersion: tls.VersionTLS12}
	return transport, nil
}

func fetchOperatorArtifact(ctx context.Context, endpoint, token, artifactPath string, out io.Writer, transport http.RoundTripper) error {
	base, err := url.Parse(endpoint)
	if err != nil || base.Scheme != "https" || base.Hostname() == "" || base.User != nil ||
		base.Opaque != "" || base.RawQuery != "" || base.ForceQuery || base.Fragment != "" {
		return errors.New("set IACSTACK_ARGO_URL to the trusted HTTPS Argo Server")
	}
	if !argoBearer.MatchString(token) {
		return errors.New("set IACSTACK_ARGO_TOKEN to a short-lived token for your Kubernetes identity")
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, strings.TrimSuffix(base.String(), "/")+artifactPath, nil)
	if err != nil {
		return errors.New("invalid Argo artifact request")
	}
	req.Header.Set("Authorization", "Bearer "+token)
	client := &http.Client{Transport: transport, Timeout: 2 * time.Minute,
		CheckRedirect: func(_ *http.Request, _ []*http.Request) error { return http.ErrUseLastResponse }}
	resp, err := client.Do(req)
	if err != nil {
		return errors.New("could not reach the trusted Argo Server over HTTPS")
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("Argo artifact request failed (HTTP %d)", resp.StatusCode)
	}
	if _, err := io.Copy(out, resp.Body); err != nil {
		return errors.New("could not stream the artifact")
	}
	return nil
}

type reviewBuffer struct{ data bytes.Buffer }

func (b *reviewBuffer) Write(p []byte) (int, error) {
	if len(p) > execution.MaxPreviewBytes-b.data.Len() {
		return 0, errors.New("oversized review")
	}
	return b.data.Write(p)
}
func fetchReview(ctx context.Context, fetch artifactCall, path string, g execution.ApprovalGate, out io.Writer) error {
	if g.Preview == nil {
		return fetch(ctx, path, out)
	}
	var b reviewBuffer
	if err := fetch(ctx, path, &b); err != nil {
		return err
	}
	return writeReview(b.data.Bytes(), g, out)
}

func writeReview(data []byte, g execution.ApprovalGate, out io.Writer) error {
	if !g.Preview.Matches(data, g.WorkflowUID) {
		return errors.New("review bytes do not match the recorded digest")
	}
	_, err := out.Write(data)
	return err
}

// The introductory workflows publish a small sanitized raw artifact. Verify the
// exact bytes from the observed node before displaying or approving it.
func readReview(ctx context.Context, fetch artifactCall, path string, g execution.ApprovalGate, node operatorNode, out io.Writer) error {
	matches := 0
	var inline *string
	for _, a := range node.Outputs.Artifacts {
		if !a.Deleted && a.Name == g.Artifact {
			matches++
			if a.Raw != nil {
				inline = &a.Raw.Data
			}
		}
	}
	if matches != 1 {
		return errors.New("missing or ambiguous review artifact")
	}
	if inline != nil {
		return writeReview([]byte(*inline), g, out)
	}
	return fetchReview(ctx, fetch, path, g, out)
}
