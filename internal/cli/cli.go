package cli

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/cli/generator"
	"github.com/iacstack/iac-stack-controller/internal/execution"
)

const (
	exitInvalid     = 2
	exitRejected    = 3
	exitDeadline    = 4
	exitOperational = 5
)

const usage = `Uso: iacstack [--intent-file ARQUIVO] [--output-dir DIRETÓRIO] COMANDO
  kubectl status|impact|check|retry|plan|approve|reject|steps|artifacts|logs STACK [--namespace NAMESPACE]
  generate workflow [--help]
  contract validate|test FILE [--profile FILE] [--case C09] [--output json]
  report plan [--output plan.html]  (lê o JSON do plano em stdin)
  intent read
  intent get CAMPO
  execution prepare --dir DIR [--tool terraform|tofu|ansible]
  execution launch --dir DIR --digest SHA -- PROGRAM [ARG...]
  execution plan-id --dir DIR --digest SHA --reference REV --binding TARGET --plan FILE --review FILE [--expect ID]
  execution binding --reference REV --binding VÍNCULO
  execution progress --phase Running|Waiting [--drift-detected] [diagnóstico]
  approval request --plan-id ID --artifact NAME [--ttl 24h] [--require FIELD]
  approval request --artifact plan --plan-id ID --review-file FILE --tekton-namespace NS --reference REV --binding TARGET
  approval plan-path  (reads stack JSON from stdin)
  approval decide --plan-id ID --decision Approve|Reject [--field KEY=VALUE]  (reads stack JSON from stdin)
  authorization request --token TOKEN
  authorization claim --token TOKEN [--timeout 30s]
  execution result --outcome Verified|NoChanges|Blocked|Cancelled [diagnóstico]
         [--collect-outputs | --output-values-file ARQUIVO]
         [--collect-execution-data [--execution-data-json]]
  aliases: resolve|execution-binding, progress|execution-progress, result|execution-result
  diagnóstico: --reason CÓDIGO --message TEXTO --detail CHAVE=VALOR (repetível)
`

type details map[string]string

func (d details) String() string { return "" }

func (d details) Set(value string) error {
	key, val, ok := strings.Cut(value, "=")
	if _, duplicate := d[key]; !ok || key == "" || duplicate {
		return errors.New("detalhe inválido ou duplicado")
	}
	d[key] = val
	return nil
}

func Run(ctx context.Context, args []string, getenv func(string) string, stdout, stderr io.Writer) int {
	return run(ctx, args, getenv, os.Stdin, stdout, stderr)
}

// RunWithLookupEnv preserves the distinction between unset and explicitly
// empty variables for an engine that chooses to collect execution data.
func RunWithLookupEnv(ctx context.Context, args []string, lookup func(string) (string, bool), stdout, stderr io.Writer) int {
	getenv := func(key string) string { v, _ := lookup(key); return v }
	return runWithLookupEnv(ctx, args, getenv, lookup, os.Stdin, stdout, stderr)
}

func run(ctx context.Context, args []string, getenv func(string) string, stdin io.Reader, stdout, stderr io.Writer) int {
	return runWithLookupEnv(ctx, args, getenv, nil, stdin, stdout, stderr)
}
func runWithLookupEnv(ctx context.Context, args []string, getenv func(string) string, lookup func(string) (string, bool), stdin io.Reader, stdout, stderr io.Writer) int {
	fail := func(code int, message string) int {
		fmt.Fprintln(stderr, "iacstack:", message)
		return code
	}
	global := flag.NewFlagSet("iacstack", flag.ContinueOnError)
	global.SetOutput(io.Discard)
	intentFile := global.String("intent-file", "", "")
	outputDir := global.String("output-dir", "/tmp", "")
	if err := global.Parse(args); errors.Is(err, flag.ErrHelp) {
		fmt.Fprint(stdout, usage)
		return 0
	} else if err != nil || global.NArg() == 0 {
		return fail(exitInvalid, "argumentos inválidos. Use --help")
	}
	args = global.Args()
	command := args[0]
	args = args[1:]
	if command == "kubectl" && len(args) > 0 && (args[0] == "generate" || args[0] == "contract") {
		command, args = args[0], args[1:]
	}
	if command == "generate" {
		if global.NFlag() != 0 {
			return fail(exitInvalid, "generate workflow does not accept execution flags")
		}
		return generator.Run(args, stdout, stderr, func(file string) bool {
			return runContract([]string{"validate", file}, io.Discard, stderr) == 0
		})
	}
	if command == "contract" {
		return contractCommand(ctx, args, stdout, stderr, openLab)
	}
	if command == "kubectl" {
		return runOperatorCLI(ctx, args, getenv, stdout, stderr)
	}
	if command == "report" {
		return runReport(args, stdin, stdout, stderr)
	}
	// The grouped spelling follows the registered execution evidence roles.
	// Normalize only these three commands, preserving their existing parsers
	// and all validators, output filenames and envelope bytes.
	switch command {
	case "execution":
		if len(args) == 0 {
			return fail(exitInvalid, "subcomando obrigatório. Use --help")
		}
		switch args[0] {
		case "prepare", "launch", "plan-id":
			raw, err := readIntent(*intentFile, getenv)
			if err != nil {
				return fail(exitInvalid, "missing intent")
			}
			req, err := execution.DecodeRequest(raw, getenv("WORKFLOW"))
			if err != nil {
				return fail(exitInvalid, "invalid execution request")
			}
			return runtimeStep(ctx, args, req, getenv, stdout, stderr)
		case "binding":
			command = "resolve"
		case "progress", "result":
			command = args[0]
		case "--help", "-h":
			if len(args) == 1 {
				fmt.Fprint(stdout, usage)
				return 0
			}
			return fail(exitInvalid, "argumentos inválidos. Use --help")
		default:
			return fail(exitInvalid, "comando inválido. Use --help")
		}
		args = args[1:]
	case "execution-binding":
		command = "resolve"
	case "execution-progress":
		command = "progress"
	case "execution-result":
		command = "result"
	}
	if command == "intent" || command == "authorization" || command == "approval" {
		if len(args) == 0 {
			return fail(exitInvalid, "subcomando obrigatório. Use --help")
		}
		command += " " + args[0]
		args = args[1:]
	}

	if command == "approval plan-path" || command == "approval decide" {
		return runApprovalClient(command, args, stdin, stdout, stderr)
	}
	flags := flag.NewFlagSet(command, flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	var outputDigest, outputValuesFile string
	var collectExecutionData, executionDataJSON, collectOutputs bool
	var reference, binding, phase, outcome, token, reason, message string
	var drift bool
	var timeout time.Duration
	var artifact, planID, reviewFile, tektonNamespace string
	requiredFields := fieldsList{}
	diagnosticDetails := details{}
	switch command {
	case "intent read", "intent get":
	case "resolve":
		flags.StringVar(&reference, "reference", "", "")
		flags.StringVar(&binding, "binding", "", "")
	case "progress":
		flags.StringVar(&phase, "phase", "", "")
		flags.BoolVar(&drift, "drift-detected", false, "")
	case "approval request":
		flags.StringVar(&tektonNamespace, "tekton-namespace", "", "")
		flags.StringVar(&reference, "reference", "", "")
		flags.StringVar(&binding, "binding", "", "")
		flags.StringVar(&reviewFile, "review-file", "", "")
		flags.StringVar(&planID, "plan-id", "", "")
		flags.StringVar(&artifact, "artifact", "", "")
		flags.DurationVar(&timeout, "ttl", 24*time.Hour, "")
		flags.Var(&requiredFields, "require", "")
	case "authorization request", "authorization claim":
		flags.StringVar(&token, "token", "", "")
		if command == "authorization claim" {
			flags.DurationVar(&timeout, "timeout", 30*time.Second, "")
		}
	case "result":
		flags.StringVar(&outputDigest, "outputs-sha256", "", "")
		flags.StringVar(&outputValuesFile, "output-values-file", "", "selected public output values JSON")
		flags.BoolVar(&collectOutputs, "collect-outputs", false, "select declared non-sensitive Terraform/OpenTofu outputs from stdin")
		flags.BoolVar(&collectExecutionData, "collect-execution-data", false, "collect explicitly declared public environment data")
		flags.BoolVar(&executionDataJSON, "execution-data-json", false, "explicit JSON for all declared environment data")
		flags.StringVar(&outcome, "outcome", "", "")
	default:
		return fail(exitInvalid, "comando inválido. Use --help")
	}
	if command == "progress" || command == "result" {
		flags.StringVar(&reason, "reason", "", "")
		flags.StringVar(&message, "message", "", "")
		flags.Var(diagnosticDetails, "detail", "")
	}
	if err := flags.Parse(args); errors.Is(err, flag.ErrHelp) {
		fmt.Fprint(stdout, usage)
		return 0
	} else if err != nil ||
		(command == "intent get" && flags.NArg() != 1) ||
		(command != "intent get" && flags.NArg() != 0) {
		return fail(exitInvalid, "argumentos inválidos. Use --help")
	}

	raw, err := readIntent(*intentFile, getenv)
	if err != nil {
		return fail(exitInvalid, err.Error())
	}
	req, err := execution.DecodeRequest(raw, getenv("WORKFLOW"))
	if err != nil {
		return fail(exitInvalid, err.Error())
	}
	diagnostics := execution.Diagnostics{Reason: reason, Message: message, Details: diagnosticDetails}
	if !execution.ValidDiagnostics(diagnostics) {
		return fail(exitInvalid, "diagnóstico fora do contrato")
	}

	var output string
	var envelope any
	switch command {
	case "intent read":
		if err := json.NewEncoder(stdout).Encode(req); err != nil {
			return fail(exitOperational, "falha ao escrever a intenção")
		}
		return 0
	case "intent get":
		value, err := intentField(req.Intent, flags.Arg(0))
		if err != nil {
			return fail(exitInvalid, err.Error())
		}
		if _, err := fmt.Fprintln(stdout, value); err != nil {
			return fail(exitOperational, "falha ao escrever o campo")
		}
		return 0
	case "resolve":
		resolution := execution.Resolution{Reference: reference, Binding: binding}
		if !req.AcceptsResolution(resolution) {
			return fail(exitInvalid, "referência ou vínculo inválido")
		}
		output, envelope = "resolved-source", execution.ResolvedSource{Identity: req.Identity, Resolution: resolution}
	case "progress":
		progress := execution.Progress{Identity: req.Identity, Phase: execution.Phase(phase), DriftDetected: drift, Diagnostics: diagnostics}
		if progress.Phase != execution.Running && progress.Phase != execution.Waiting {
			return fail(exitInvalid, "fase de progresso inválida")
		}
		output, envelope = "execution-state", progress
	case "approval request":
		if timeout < time.Second || timeout > 15*24*time.Hour {
			return fail(exitInvalid, "invalid approval lifetime")
		}
		request := execution.ApprovalRequest{Identity: req.Identity, PlanID: planID, Artifact: artifact,
			ExpiresAt: time.Now().UTC().Add(timeout).Truncate(time.Second), Required: requiredFields}
		var reviewData []byte
		if reviewFile != "" {
			f, err := os.Open(reviewFile)
			if err != nil {
				return fail(exitInvalid, "review file unavailable")
			}
			defer f.Close()
			data, err := io.ReadAll(io.LimitReader(f, execution.MaxPreviewBytes+1))
			if err != nil {
				return fail(exitInvalid, "review file unavailable")
			}
			reviewData = data
			request.Preview = &execution.Preview{Digest: fmt.Sprintf("%x", sha256.Sum256(data)), Size: int64(len(data)), MediaType: "text/plain", WorkflowUID: getenv("IACSTACK_WORKFLOW_UID")}
		}
		if !request.Valid(req.Identity) {
			return fail(exitInvalid, "invalid approval request")
		}
		if tektonNamespace != "" {
			signal, e := publishReview(ctx, req, execution.Resolution{Reference: reference, Binding: binding}, request, tektonNamespace, reviewData, createReview)
			if e != nil {
				return fail(exitOperational, "could not publish immutable review")
			}
			for key, value := range map[string]string{"decision": "RequireApproval", "plan-id": planID, "signal": string(signal)} {
				if writeOutput(*outputDir, key, []byte(value)) != nil {
					return fail(exitOperational, "failed to write Tekton results")
				}
			}
			return 0
		}
		if reference != "" || binding != "" {
			return fail(exitInvalid, "unexpected resolution")
		}
		output, envelope = execution.ApprovalParameter, request
	case "authorization request":
		if !execution.ValidOpaque(token) {
			return fail(exitInvalid, "token de autorização inválido")
		}
		output, envelope = "authorization-request", execution.Authorization{Identity: req.Identity, Token: token}
	case "authorization claim":
		if !execution.ValidOpaque(token) || timeout <= 0 || timeout > 5*time.Minute {
			return fail(exitInvalid, "token ou prazo de claim inválido")
		}
		client, err := inClusterStacks(req.Intent.Namespace)
		if err != nil {
			return fail(exitOperational, err.Error())
		}
		deadline, cancel := context.WithTimeout(ctx, timeout)
		defer cancel()
		switch err := claim(deadline, client, req, token, time.Second, getenv("IACSTACK_WORKFLOW_UID")); err {
		case nil:
			return 0
		case errClaimRejected:
			return fail(exitRejected, err.Error())
		case errClaimDeadline:
			return fail(exitDeadline, err.Error())
		default:
			return fail(exitOperational, errClaimUnknown.Error())
		}
	case "result":
		result := execution.Result{Identity: req.Identity, Outcome: execution.Outcome(outcome), Diagnostics: diagnostics}
		if outputDigest != "" {
			uid := getenv("IACSTACK_WORKFLOW_UID")
			result.Outputs = &execution.OutputEvidence{Version: "v1", SHA256: outputDigest, WorkflowUID: uid}
			if result.Outcome != execution.Verified || req.Intent.Operation != execution.Apply || !result.Outputs.ValidFor(uid) {
				return fail(exitInvalid, "invalid verified output evidence")
			}
		}
		switch result.Outcome {
		case execution.NoChanges:
			if req.Intent.Operation != execution.Apply {
				return fail(exitInvalid, "NoChanges exige operação apply")
			}
		case execution.Verified, execution.OutcomeBlocked, execution.OutcomeCancelled:
		default:
			return fail(exitInvalid, "resultado inválido")
		}
		if collectOutputs && outputValuesFile != "" {
			return fail(exitInvalid, "choose one output collection method")
		}
		publishOutputs := len(req.Intent.Outputs) > 0 && req.Intent.Operation == execution.Apply && req.Intent.RunRequest == nil && (result.Outcome == execution.Verified || result.Outcome == execution.NoChanges)
		if collectOutputs && publishOutputs {
			result.OutputValues = &execution.OutputValues{Version: "v1", State: execution.OutputValuesUnavailable}
			if raw, err := io.ReadAll(io.LimitReader(stdin, execution.MaxOutputCollectionInputBytes+1)); err == nil {
				if receipt, err := execution.DecodeTerraformOutputSelection(req.Intent.Outputs, raw); err == nil {
					result.OutputValues = receipt
				}
			}
		}
		if outputValuesFile != "" && publishOutputs {
			// A collection failure does not falsify the execution outcome.
			result.OutputValues = &execution.OutputValues{Version: "v1", State: execution.OutputValuesUnavailable}
			if file, err := os.Open(outputValuesFile); err == nil {
				raw, readErr := io.ReadAll(io.LimitReader(file, 2049))
				closeErr := file.Close()
				if readErr == nil && closeErr == nil {
					if receipt, err := execution.DecodeSelectedOutputValues(req.Intent.Outputs, raw); err == nil {
						result.OutputValues = receipt
					}
				}
			}
		}
		if executionDataJSON && !collectExecutionData {
			return fail(exitInvalid, "JSON mode requires execution data collection")
		}
		if collectExecutionData && len(req.Intent.ExecutionData) > 0 {
			result.ExecutionData = &execution.ExecutionDataReceipt{Version: "v1", State: execution.OutputValuesUnavailable}
			typed := map[string]bool{}
			if executionDataJSON {
				for _, key := range req.Intent.ExecutionData {
					typed[key] = true
				}
			}
			if data, err := execution.CollectTypedExecutionData(req.Intent.ExecutionData, typed, lookup); err == nil {
				result.ExecutionData = &execution.ExecutionDataReceipt{Version: "v1", State: execution.OutputValuesCollected, Values: data}
			}
		}
		output, envelope = "execution-result", result
	}
	encoded, err := json.Marshal(envelope)
	if result, ok := envelope.(execution.Result); ok && result.ExecutionData != nil && (err != nil || len(encoded) > execution.MaxOutputBytes) {
		result.ExecutionData = &execution.ExecutionDataReceipt{Version: "v1", State: execution.OutputValuesUnavailable}
		encoded, err = json.Marshal(result)
		envelope = result
	}
	if result, ok := envelope.(execution.Result); ok && result.OutputValues != nil && (err != nil || len(encoded) > execution.MaxOutputBytes) {
		result.OutputValues = &execution.OutputValues{Version: "v1", State: execution.OutputValuesUnavailable}
		encoded, err = json.Marshal(result)
	}
	if err != nil || len(encoded) > execution.MaxOutputBytes {
		return fail(exitInvalid, "envelope inválido ou acima do limite de 4 KiB")
	}
	if err := writeOutput(*outputDir, output, encoded); err != nil {
		return fail(exitOperational, "falha ao gravar o arquivo de saída")
	}
	return 0
}

func readIntent(path string, getenv func(string) string) ([]byte, error) {
	if path == "" {
		return []byte(getenv("INTENT")), nil
	}
	input, err := os.Open(path)
	if err != nil {
		return nil, errors.New("falha ao abrir arquivo de intenção")
	}
	defer input.Close()
	data, err := io.ReadAll(io.LimitReader(input, execution.MaxRequestBytes+1))
	if err != nil {
		return nil, errors.New("falha ao ler arquivo de intenção")
	}
	return data, nil
}

func intentField(intent execution.Intent, path string) (string, error) {
	if path == "pipelineRef" || strings.HasPrefix(path, "pipelineRef.") {
		path = "workflowRef" + strings.TrimPrefix(path, "pipelineRef")
	}
	raw, err := json.Marshal(intent)
	if err != nil {
		return "", errors.New("estrutura de intenção inválida")
	}
	for _, key := range strings.Split(path, ".") {
		var fields map[string]json.RawMessage
		if err := json.Unmarshal(raw, &fields); err != nil || fields[key] == nil {
			return "", errors.New("campo ausente na intenção")
		}
		raw = fields[key]
	}
	var value string
	if raw[0] == '"' && json.Unmarshal(raw, &value) == nil {
		return value, nil
	}
	return string(raw), nil
}

func writeOutput(dir, name string, data []byte) error {
	file, err := os.CreateTemp(dir, "."+name+"-")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	_, writeErr := file.Write(data)
	if err := errors.Join(writeErr, file.Close()); err != nil {
		return err
	}
	return os.Rename(file.Name(), filepath.Join(dir, name))
}
