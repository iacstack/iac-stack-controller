package cli

import (
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/url"
	"strings"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/validation"
	strictjson "sigs.k8s.io/json"
)

type fieldsList []string

func (l *fieldsList) String() string { return strings.Join(*l, ",") }
func (l *fieldsList) Set(value string) error {
	*l = append(*l, value)
	return nil
}

func runApprovalClient(command string, args []string, in io.Reader, out, stderr io.Writer, verified ...string) int {
	fail := func(message string) int { fmt.Fprintln(stderr, "iacstack:", message); return exitInvalid }
	flags := flag.NewFlagSet(command, flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	planID, decision := "", ""
	fields := details{}
	if command == "approval decide" {
		flags.StringVar(&planID, "plan-id", "", "")
		flags.StringVar(&decision, "decision", "", "")
		flags.Var(fields, "field", "")
	}
	if err := flags.Parse(args); err != nil || flags.NArg() != 0 {
		return fail("invalid approval options")
	}
	var stack struct {
		Metadata struct {
			Name, Namespace, UID string
			Annotations          map[string]string
			Generation           int64
		}
		Status struct {
			Execution struct {
				Intent           struct {
					Generation         int64
					RevisionAnnotation string
				}
				Integration struct{ Namespace string }
				Approval    execution.ApprovalGate
			}
		}
	}
	raw, err := io.ReadAll(io.LimitReader(in, (1<<20)+1))
	var body map[string]any
	fieldsErr, parseErr := strictjson.UnmarshalStrict(raw, &body)
	if err != nil || len(raw) > 1<<20 || parseErr != nil || len(fieldsErr) != 0 || json.Unmarshal(raw, &stack) != nil {
		return fail("expected IaCStack JSON on stdin")
	}
	current := &unstructured.Unstructured{Object: body}
	run, _, _ := unstructured.NestedMap(body, "status", "execution")
	x, m := stack.Status.Execution, stack.Metadata
	g := x.Approval
	if !execution.ReviewAvailable(current, run, time.Now().UTC()) {
		return fail("no current, unexpired gate with a review artifact")
	}
	if m.Generation == 0 || m.Annotations[api.RevisionAnnotation] != x.Intent.RevisionAnnotation || !execution.MatchesGeneration(current, x.Intent.Generation, run) || !g.Pending ||
		!time.Now().UTC().Before(g.ExpiresAt) || !g.Valid(g.Identity) ||
		len(validation.IsDNS1123Subdomain(m.Name)) != 0 || len(validation.IsDNS1123Label(m.Namespace)) != 0 ||
		len(validation.IsDNS1123Label(x.Integration.Namespace)) != 0 || len(validation.IsDNS1123Label(g.Workflow)) != 0 ||
		!execution.ValidOpaque(m.UID) || !execution.ValidOpaque(g.WorkflowUID) ||
		len(validation.IsDNS1123Subdomain(g.NodeID)) != 0 || len(validation.IsDNS1123Subdomain(g.ArtifactNodeID)) != 0 {
		return fail("no current, unexpired gate with a review artifact")
	}
	if command == "approval plan-path" {
		p := []string{"artifact-files", x.Integration.Namespace, "workflows", g.Workflow, g.ArtifactNodeID, "outputs", g.Artifact}
		for i := range p {
			p[i] = url.PathEscape(p[i])
		}
		fmt.Fprintln(out, "/"+strings.Join(p, "/"))
		return 0
	}
	d := execution.ApprovalDecision{Stack: m.Name, StackUID: m.UID, WorkflowUID: g.WorkflowUID, NodeID: g.NodeID,
		PlanID: planID, Decision: decision, Fields: fields}
	if decision == "Approve" && g.Preview != nil {
		if len(verified) != 1 || verified[0] != g.Preview.Digest {
			return fail("verified review bytes required")
		}
		d.ReviewDigest = verified[0]
	}
	req := execution.Request{Intent: execution.Intent{UID: m.UID, Stack: m.Name}}
	if !d.ValidFor(g, req) {
		return fail("decision does not match the reviewed plan or required fields")
	}
	if err := json.NewEncoder(out).Encode(map[string]any{
		"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackApproval",
		"metadata": map[string]string{"name": g.RecordName(m.UID), "namespace": m.Namespace},
		"spec":     d,
	}); err != nil {
		return exitOperational
	}
	return 0
}
