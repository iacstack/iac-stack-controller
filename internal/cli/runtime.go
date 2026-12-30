package cli

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"io"
	"k8s.io/apimachinery/pkg/util/validation"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
)

var runtimeDigest = regexp.MustCompile("^[0-9a-f]{64}$")

func stepContext(r execution.Request) map[string]string {
	s := r.Intent.SourceRef
	v := s.Version
	if v == "latest" {
		v = ""
	}
	return map[string]string{
		"IACSTACK_STACK": r.Intent.Stack, "IACSTACK_NAMESPACE": r.Intent.Namespace,
		"IACSTACK_OPERATION": string(r.Intent.Operation), "IACSTACK_REPOSITORY": s.Repository,
		"IACSTACK_MODULE_PATH": s.Path, "IACSTACK_VERSION": v, "IACSTACK_INTENT_HASH": r.IntentHash,
	}
}

// planIdentity is deliberately opt-in for new recipes. Never recalculate a
// legacy approval or use the result in place of an authorization claim.
func planIdentity(r execution.Request, res execution.Resolution, toolchain string, plan, review io.Reader) (string, error) {
	if !r.AcceptsResolution(res) || !runtimeDigest.MatchString(toolchain) {
		return "", errors.New("invalid resolution or toolchain")
	}
	parts := []string{"iacstack-plan-v2", r.Workflow, r.IntentHash, res.Reference, res.Binding, toolchain}
	for _, file := range []io.Reader{plan, review} {
		h := sha256.New()
		n, e := io.Copy(h, file)
		if e != nil || n == 0 {
			return "", errors.New("missing plan or review")
		}
		parts = append(parts, fmt.Sprintf("%x", h.Sum(nil)))
	}
	raw, _ := json.Marshal(parts)
	return fmt.Sprintf("%x", sha256.Sum256(raw)), nil
}

func runtimeStep(ctx context.Context, args []string, r execution.Request, getenv func(string) string, out, stderr io.Writer) int {
	f := flag.NewFlagSet(args[0], flag.ContinueOnError)
	f.SetOutput(stderr)
	tool := f.String("tool", getenv("IACSTACK_TOOL"), "terraform, tofu or ansible")
	dir := f.String("dir", "", "absolute attempt tool directory")
	expected := f.String("digest", "", "SHA-256 returned by prepare")
	reference := f.String("reference", "", "resolved Git revision")
	binding := f.String("binding", "", "resolved target binding")
	plan := f.String("plan", "", "saved plan")
	review := f.String("review", "", "review text")
	match := f.String("expect", "", "reviewed plan ID")
	if f.Parse(args[1:]) != nil || !filepath.IsAbs(*dir) || (*tool != "terraform" && *tool != "tofu" && *tool != "ansible") {
		return exitInvalid
	}
	if !api.ValidModulePath(r.Intent.SourceRef.Path) {
		return exitInvalid
	}
	action := args[0]
	if (action == "launch") != (f.NArg() > 0) || (action != "plan-id" && *plan+*review+*reference+*binding+*match != "") {
		return exitInvalid
	}
	mode := "verify"
	if action == "prepare" {
		if *expected != "" {
			return exitInvalid
		}
		mode = "prepare"
	} else if !runtimeDigest.MatchString(*expected) {
		return exitInvalid
	}
	helper := exec.CommandContext(ctx, "python3", "-I", "/usr/share/iacstack/runtime.py", mode, *tool, *dir)
	helper.Stderr = stderr
	raw, err := helper.Output()
	digest := strings.TrimSpace(string(raw))
	if err != nil || !runtimeDigest.MatchString(digest) || mode == "verify" && digest != *expected {
		fmt.Fprintln(stderr, "Toolchain preparation or verification failed")
		return exitOperational
	}
	if action == "prepare" {
		fmt.Fprintln(out, digest)
		return 0
	}
	if action == "plan-id" {
		p, e := os.Open(*plan)
		if e != nil {
			return exitInvalid
		}
		defer p.Close()
		t, e := os.Open(*review)
		if e != nil {
			return exitInvalid
		}
		defer t.Close()
		id, e := planIdentity(r, execution.Resolution{Reference: *reference, Binding: *binding}, digest, p, t)
		if e != nil || *match != "" && id != *match {
			fmt.Fprintln(stderr, "Plan identity mismatch")
			return exitRejected
		}
		fmt.Fprintln(out, id)
		return 0
	}
	// Resolve tools from the verified directory even when the original image
	// entrypoint was overridden. No shell or intent-supplied command strings.
	bin := filepath.Join(*dir, "payload", "bin")
	command := f.Arg(0)
	if !filepath.IsAbs(command) {
		if filepath.Base(command) != command {
			return exitInvalid
		}
		command = filepath.Join(bin, command)
	}
	cmd := exec.CommandContext(ctx, command, f.Args()[1:]...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, out, stderr
	cmd.Env = append(os.Environ(), "PATH="+bin+":"+getenv("PATH"), "PYTHONDONTWRITEBYTECODE=1")
	for key, value := range stepContext(r) {
		cmd.Env = append(cmd.Env, key+"="+value)
	}
	if err := cmd.Run(); err != nil {
		var status *exec.ExitError
		if errors.As(err, &status) {
			if n := status.ExitCode(); n > 0 {
				return n
			}
			if ws, ok := status.Sys().(syscall.WaitStatus); ok && ws.Signaled() {
				return 128 + int(ws.Signal())
			}
		}
		return exitOperational
	}
	return 0
}

// Publish only review text. A create failure is never retried as an update,
// and no Secret read or list permission is required by the publisher.
func publishReview(ctx context.Context, r execution.Request, res execution.Resolution, gate execution.ApprovalRequest, ns string, data []byte, create kubeCall) ([]byte, error) {
	if len(validation.IsDNS1123Label(ns)) != 0 || !r.AcceptsResolution(res) || !gate.Valid(r.Identity) || gate.Artifact != "plan" || gate.Preview == nil || !gate.Preview.Matches(data, gate.Preview.WorkflowUID) {
		return nil, errors.New("invalid review binding")
	}
	uid := gate.Preview.WorkflowUID
	name := "review-" + r.Workflow
	secret := map[string]any{"apiVersion": "v1", "kind": "Secret", "immutable": true, "metadata": map[string]any{"name": name, "namespace": ns, "annotations": map[string]string{"iacstack.io/run-uid": uid, "iacstack.io/plan-id": gate.PlanID}, "ownerReferences": []any{map[string]string{"apiVersion": "tekton.dev/v1", "kind": "PipelineRun", "uid": uid, "name": r.Workflow}}}, "data": map[string][]byte{"plan": data}}
	payload, err := json.Marshal(secret)
	if err != nil {
		return nil, err
	}
	var receipt bytes.Buffer
	if err = create(ctx, bytes.NewReader(payload), &receipt, "-n", ns, "create", "-f", "-", "-o", "json"); err != nil {
		return nil, err
	}
	var got struct {
		Metadata struct {
			Name, Namespace, UID string
			Annotations          map[string]string
		}
		Immutable bool
		Data      map[string][]byte
	}
	if json.Unmarshal(receipt.Bytes(), &got) != nil || got.Metadata.Name != name || got.Metadata.Namespace != ns || !execution.ValidOpaque(got.Metadata.UID) || !got.Immutable || got.Metadata.Annotations["iacstack.io/run-uid"] != uid || got.Metadata.Annotations["iacstack.io/plan-id"] != gate.PlanID || !bytes.Equal(got.Data["plan"], data) {
		return nil, errors.New("unexpected Secret receipt")
	}
	signal := struct {
		execution.Identity
		execution.Resolution
		UID          string                    `json:"uid"`
		Decision     string                    `json:"decision"`
		PlanID       string                    `json:"planID"`
		ReviewDigest string                    `json:"reviewDigest"`
		SecretUID    string                    `json:"secretUID"`
		Approval     execution.ApprovalRequest `json:"approval"`
	}{r.Identity, res, uid, "RequireApproval", gate.PlanID, gate.Preview.Digest, got.Metadata.UID, gate}
	result, err := json.Marshal(signal)
	if err != nil || len(result) > 2700 {
		return nil, errors.New("signal too large")
	}
	return result, nil
}

func createReview(ctx context.Context, in io.Reader, out io.Writer, args ...string) error {
	cmd := exec.CommandContext(ctx, "kubectl", args...)
	cmd.Stdin, cmd.Stdout = in, out
	return cmd.Run()
}
