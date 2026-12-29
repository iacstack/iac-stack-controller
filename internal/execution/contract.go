package execution

import (
	"encoding/json"
	"errors"
	"reflect"
	"regexp"
	"strings"
	"unicode"
	"unicode/utf8"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"k8s.io/apimachinery/pkg/util/validation"
	strictjson "sigs.k8s.io/json"
)

const MaxOutputBytes = 4096
const MaxRequestBytes = 64 * 1024

var opaque = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._:@/+~-]{0,255}$`)
var code = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9_.-]{0,63}$`)
var digest = regexp.MustCompile(`^[a-f0-9]{64}$`)

func ValidOpaque(value string) bool { return opaque.MatchString(value) }

func ValidDiagnostics(d Diagnostics) bool {
	if (d.Reason != "" && !code.MatchString(d.Reason)) || len(d.Message) > 256 ||
		strings.ContainsFunc(d.Message, unicode.IsControl) || len(d.Details) > 12 {
		return false
	}
	for key, val := range d.Details {
		k := strings.ToLower(key)
		if !code.MatchString(key) || strings.Contains(k, "secret") || strings.Contains(k, "token") ||
			strings.Contains(k, "credential") || strings.Contains(k, "password") ||
			len(val) > 160 || strings.ContainsFunc(val, unicode.IsControl) {
			return false
		}
	}
	return true
}

func decodeStrict(raw []byte, into any) bool {
	strict, err := strictjson.UnmarshalStrict(raw, into)
	return err == nil && len(strict) == 0
}

func DecodeOutput(raw string, into any) bool {
	return raw != "" && len(raw) <= MaxOutputBytes && decodeStrict([]byte(raw), into)
}

func DecodeRequest(raw []byte, workflow string) (Request, error) {
	var req Request
	// A manifest importer may submit the alias. Strictly decode the whole
	// document before changing a copy. Never repair a mismatched identity.
	if len(raw) <= MaxRequestBytes && utf8.Valid(raw) {
		var wire Data
		if !decodeStrict(raw, &wire) {
			return Request{}, errors.New("invalid request")
		}
		intent, _ := wire["intent"].(Data)
		_, alias := intent["pipelineRef"]
		if alias {
			if api.NormalizeSpec(intent) != nil || AttemptIdentity(intent, 1).IntentHash != wire["intentHash"] {
				return Request{}, errors.New("ambiguous or unbound pipelineRef")
			}
			var err error
			raw, err = json.Marshal(wire)
			if err != nil {
				return Request{}, err
			}
		}
	}
	if len(raw) > MaxRequestBytes || !utf8.Valid(raw) || !decodeStrict(raw, &req) {
		return Request{}, errors.New("intenção JSON inválida ou acima do limite")
	}
	intent := req.Intent
	if len(validation.IsDNS1123Label(req.Workflow)) != 0 ||
		(workflow != "" && req.Workflow != workflow) || !digest.MatchString(req.IntentHash) ||
		len(validation.IsDNS1123Subdomain(intent.Stack)) != 0 ||
		len(validation.IsDNS1123Label(intent.Namespace)) != 0 || !ValidOpaque(intent.UID) ||
		intent.Generation <= 0 || (intent.Operation != Apply && intent.Operation != Destroy) ||
		intent.SourceRef.Repository == "" || intent.SourceRef.Path == "" || intent.SourceRef.Version == "" ||
		intent.Inputs == nil || api.ValidateInputs(intent.Inputs) != nil || (req.PinnedReference != "" && !ValidOpaque(req.PinnedReference)) ||
		(req.Binding != "" && !ValidOpaque(req.Binding)) {
		return Request{}, errors.New("identidade ou campos obrigatórios da intenção inválidos")
	}

	if err := validateInputReferenceEnvelope(intent); err != nil {
		return Request{}, err
	}
	if err := ValidateExecutionDataNames(intent.ExecutionData); err != nil {
		return Request{}, err
	}
	if err := api.ValidateOutputNames(intent.Outputs); err != nil {
		return Request{}, err
	}
	if binding := intent.RunRequest; binding != nil {
		if len(validation.IsDNS1123Subdomain(binding.Name)) != 0 ||
			!ValidOpaque(binding.UID) || !digest.MatchString(binding.BaseIntentHash) ||
			!digest.MatchString(binding.OverridesHash) || intent.Operation != Apply || intent.Deleting {
			return Request{}, errors.New("vínculo da solicitação individual inválido")
		}
	}

	// O round trip recusa campos obrigatórios ausentes e null em campos
	// escalares, que o decoder Go pode converter silenciosamente em zero.
	canonical, err := json.Marshal(req)
	var got, expected any
	if err != nil || strictjson.UnmarshalCaseSensitivePreserveInts(raw, &got) != nil ||
		strictjson.UnmarshalCaseSensitivePreserveInts(canonical, &expected) != nil ||
		!reflect.DeepEqual(got, expected) {
		return Request{}, errors.New("estrutura da intenção diverge do contrato")
	}
	return req, nil
}

func (r Request) AcceptsResolution(source Resolution) bool {
	return ValidOpaque(source.Reference) && ValidOpaque(source.Binding) &&
		(r.PinnedReference == "" || source.Reference == r.PinnedReference) &&
		(r.Binding == "" || source.Binding == r.Binding)
}
