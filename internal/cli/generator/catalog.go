// Package generator composes offline workflow bundles from the v1 kit.
package generator

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"path"
	"regexp"
	"strings"

	"k8s.io/apimachinery/pkg/util/validation"
)

type object = map[string]any

const (
	kitRevision   = "e7b043f9cbbd92a2d88d1b25901447b2cc907b78"
	kitRepository = "https://github.com/iacstack/iac-stack-controller.git"
	kitPath       = "examples/orchestration/v1/workflow"
	gateRevision  = "8f089017af714b4181af9b10e01b05e517fa3ba3"
	defaultImage  = "localhost/iacstack-workflow@sha256:90d17b2ce70cd140f586cb0f027222ce244bd461b32218bb3782c6d72994fcc6"
)

var options = []struct{ key, value, help string }{
	{"engine", "argo", "argo | tekton"},
	{"tool", "terraform", "terraform | opentofu"},
	{"preset", "manual-approval", "direct-apply | manual-approval | policy-gate"},
	{"backend", "pvc", "pvc | s3"},
	{"name", "", "workflow name (default TOOL-ENGINE-BACKEND-PRESET)"},
	{"service-account", "iacstack-runner", "existing runner ServiceAccount"},
	{"storage-class", "standard", "existing PVC class (pvc only)"},
	{"region", "", "required S3 region"},
	{"bucket", "", "required existing S3 bucket"},
	{"state-prefix", "iacstack", "relative S3 key prefix (s3 only)"},
	{"scripts-repository", kitRepository, "approved HTTPS Git URL (set with path and revision)"},
	{"scripts-path", kitPath, "runner directory in Git"},
	{"scripts-revision", kitRevision, "full commit SHA"},
	{"scripts-auth-ref", "", "optional Git reader identity name"},
	{"policy-repository", "https://github.com/iacstack/iac-policy-gate.git", "policy-gate only, set with revision, config and profile"},
	{"policy-revision", gateRevision, "policy-gate commit SHA"},
	{"policy-config", "policy-gate.yaml", "policy-gate check configuration in checkout"},
	{"policy-profile", "basic", "policy-gate check profile"},
	{"policy-auth-ref", "", "optional policy-gate Git reader identity name"},
	{"deploy-policy", "examples/deployment/deploy.rego", "policy-gate deployment decision in same checkout"},
	{"runner-image", defaultImage, "preloaded runner at immutable sha256 digest"},
	{"output", "", "new directory (default workflow name)"},
}

func matches(pattern, s string) bool { return regexp.MustCompile("^(" + pattern + ")$").MatchString(s) }
func relative(s string) bool {
	return len(s) <= 512 && path.Clean(s) == s && matches("[A-Za-z0-9][A-Za-z0-9._/-]*", s)
}
func label(s string) bool { return len(validation.IsDNS1123Label(s)) == 0 }
func gitSource(repo, pin, reader string) bool {
	host, sub, ok := strings.Cut(strings.TrimPrefix(repo, "https://"), "/")
	return strings.HasPrefix(repo, "https://") && ok && len(validation.IsDNS1123Subdomain(host)) == 0 && relative(sub) &&
		matches("[a-f0-9]{40}", pin) && pin != strings.Repeat("0", 40) && (reader == "" || label(reader))
}
func validImage(s string) bool {
	repo, sum, ok := strings.Cut(s, "@sha256:")
	host, sub, slash := strings.Cut(repo, "/")
	return ok && slash && len(validation.IsDNS1123Subdomain(host)) == 0 && len(repo) <= 255 &&
		matches("[a-z0-9]+([._/-][a-z0-9]+)*", sub) && matches("[0-9a-f]{64}", sum) && sum != strings.Repeat("0", 64)
}
func parse(args []string, out io.Writer) (object, string, error) {
	f := flag.NewFlagSet("workflow", flag.ContinueOnError)
	f.SetOutput(io.Discard)
	v := map[string]string{}
	seen := map[string]bool{}
	for _, o := range options {
		v[o.key] = o.value
		help := o.help
		if o.value != "" {
			help += " (default " + o.value + ")"
		}
		f.Func(o.key, help, func(s string) error {
			if seen[o.key] || strings.TrimSpace(s) == "" || strings.ContainsAny(s, "\x00\r\n") {
				return errors.New("empty or repeated option")
			}
			seen[o.key] = true
			v[o.key] = s
			return nil
		})
	}
	f.Usage = func() {
		fmt.Fprintln(out, "iacstack generate workflow [options] | kubectl iacstack generate workflow [options]\nOffline only. Use an existing parent directory and review README.md before registration.")
		f.VisitAll(func(o *flag.Flag) { fmt.Fprintf(out, "  --%-20s %s\n", o.Name, o.Usage) })
	}
	if len(args) == 1 && (args[0] == "--help" || args[0] == "-h") {
		f.Usage()
		return nil, "", flag.ErrHelp
	}
	f.Usage = func() {}
	if err := f.Parse(args); err != nil {
		return nil, "", errors.New("invalid workflow arguments")
	}
	invalid := func(s string) (object, string, error) { return nil, "", errors.New(s) }
	if f.NArg() != 0 {
		return invalid("unexpected argument, see --help")
	}
	tool, engine, preset, backend := v["tool"], v["engine"], v["preset"], v["backend"]
	versions := map[string]string{"terraform": "1.17.2", "opentofu": "1.13.11"}
	if versions[tool] == "" || !matches("argo|tekton", engine) || !matches("manual-approval|direct-apply|policy-gate", preset) || !matches("pvc|s3", backend) {
		return invalid("invalid --engine, --tool, --preset or --backend, see --help")
	}
	name := v["name"]
	if name == "" {
		name = strings.Join([]string{tool, engine, backend, preset}, "-")
	}
	if !label(name) || len(name) > 55 || !label(v["service-account"]) {
		return invalid("use DNS labels for --name (max 55) and --service-account")
	}
	if !validImage(v["runner-image"]) {
		return invalid("--runner-image requires registry/path@sha256:digest")
	}
	dest := v["output"]
	if dest == "" {
		dest = name
	}
	state := object{"kind": backend}
	if backend == "s3" {
		b := v["bucket"]
		if seen["storage-class"] || !matches("[a-z]{2}(-[a-z]+)+-[0-9]+", v["region"]) || len(b) < 3 || len(b) > 63 || len(validation.IsDNS1123Subdomain(b)) != 0 || net.ParseIP(b) != nil || !relative(v["state-prefix"]) {
			return invalid("s3 needs --region, --bucket and a relative --state-prefix, no --storage-class")
		}
		state["region"], state["bucket"], state["prefix"] = v["region"], b, v["state-prefix"]
	} else {
		if seen["region"] || seen["bucket"] || seen["state-prefix"] || len(validation.IsDNS1123Subdomain(v["storage-class"])) != 0 {
			return invalid("pvc needs a valid --storage-class and no S3 options")
		}
		state["claim"], state["storageClass"] = name+"-state", v["storage-class"]
	}
	together := func(keys ...string) bool {
		for _, k := range keys {
			if seen[k] != seen[keys[0]] {
				return false
			}
		}
		return true
	}
	source := func(prefix string) object {
		s := object{"repository": v[prefix+"-repository"], "revision": v[prefix+"-revision"]}
		if ref := v[prefix+"-auth-ref"]; ref != "" {
			s["authRef"] = ref
		}
		return s
	}
	if !together("scripts-repository", "scripts-revision", "scripts-path") || !gitSource(v["scripts-repository"], v["scripts-revision"], v["scripts-auth-ref"]) || !relative(v["scripts-path"]) {
		return invalid("scripts require HTTPS repository, relative path, full commit and optional reader name")
	}
	scripts := source("scripts")
	scripts["path"] = v["scripts-path"]
	cfg := object{"recipe": "workflow/v1", "contract": "iacstack.io/v1alpha1", "name": name, "engine": engine, "preset": preset, "tool": tool, "toolVersion": versions[tool], "backend": state, "workClaim": name + "-work", "runnerImage": v["runner-image"], "serviceAccount": v["service-account"], "scripts": scripts}
	if preset == "policy-gate" {
		if !together("policy-repository", "policy-revision", "policy-config", "policy-profile") || !gitSource(v["policy-repository"], v["policy-revision"], v["policy-auth-ref"]) || !relative(v["policy-config"]) || !relative(v["deploy-policy"]) || !matches("[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", v["policy-profile"]) {
			return invalid("policy-gate requires HTTPS repository, full commit, relative config and decision, profile and optional reader name")
		}
		pol := source("policy")
		pol["version"], pol["config"], pol["profile"], pol["deploy"] = "v1.2.1", v["policy-config"], v["policy-profile"], v["deploy-policy"]
		cfg["policy"] = pol
	} else {
		for k := range seen {
			if strings.HasPrefix(k, "policy-") || k == "deploy-policy" {
				return invalid("policy options require --preset policy-gate")
			}
		}
	}
	return cfg, dest, nil
}
