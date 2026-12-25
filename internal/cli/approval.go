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
		Spec     json.RawMessage
		Metadata struct {
			Name, Namespace, UID string
			Annotations          map[string]string
			Generation           int64
		}
		Status struct {
			Execution struct {
				DefinitionDigest string
				Intent           struct {
					Generation         int64
					RevisionAnnotation string
				}
				Integration struct{ Namespace string }
				Approval    execution.ApprovalGate
			}
		}
	}
	dec := json.NewDecoder(io.LimitReader(in, 1<<20))
	if err := dec.Decode(&stack); err != nil {
		return fail("expected IaCStack JSON on stdin")
	}
	x, m := stack.Status.Execution, stack.Metadata
	g := x.Approval
	// Keep integer tokens intact when checking a gate after a scheduling edit.
	var spec map[string]any
	if len(stack.Spec) != 0 {
		fields, err := strictjson.UnmarshalStrict(stack.Spec, &spec)
		if err != nil || len(fields) != 0 || spec == nil {
			return fail("invalid IaCStack spec")
		}
	}
	current := &unstructured.Unstructured{Object: map[string]any{"spec": spec}}
	current.SetGeneration(m.Generation)
	if m.Generation == 0 || m.Annotations[api.RevisionAnnotation] != x.Intent.RevisionAnnotation || !execution.MatchesGeneration(current, x.Intent.Generation, map[string]any{"definitionDigest": x.DefinitionDigest}) || !g.Pending ||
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
