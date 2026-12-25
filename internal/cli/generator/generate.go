package generator

import (
	"crypto/sha256"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"

	"sigs.k8s.io/yaml"
)

const example = "examples/stack.example.yaml"

func stack(c object) object {
	return object{"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack", "metadata": object{"name": "example"},
		"spec": object{"workflowRef": object{"name": c["name"]},
			"reconciliation": object{"mode": "OnDemand"}, "lifecycle": object{"deletionPolicy": "Retain"},
			"inputs":    object{"label": "007", "enabled": false, "size": 0},
			"sourceRef": object{"repository": "iacstack-reference", "path": kitPath + "/module", "version": kitRevision}}}
}

func guide(c object) string {
	b := c["backend"].(object)
	s := fmt.Sprintf("# %s\n\n%s / %s %s / %s / %s, workflow/v1. Offline authoring only.\n\n", c["name"], c["engine"], c["tool"], c["toolVersion"], b["kind"], c["preset"])
	s += fmt.Sprintf("1. Review generation.lock.yaml (provenance only), workflow.yaml and the pinned scripts. Install the Controller and engine independently. Match an authorized native profile (stack namespace, execution namespace, engine and existing ServiceAccount %s). Restrict definition writers, runners, plan storage and reviews. Enable Controller claims. Use the exact preloaded Linux runner %s or regenerate with a reviewed --runner-image digest. The local reference image is unpublished. Provide HTTPS Git access to the pinned commits. Mount each configured read identity at /etc/iacstack-git/NAME/config. Keep inputs public and module-only.\n", c["serviceAccount"], c["runnerImage"])
	s += fmt.Sprintf("2. Prepare private writable POSIX PVC %s for per-attempt plans and review data. ", c["workClaim"])
	if b["kind"] == "pvc" {
		s += fmt.Sprintf("Keep existing state claim %s (class %s) across attempts. Both claims need locking and compatible scheduling. ", b["claim"], b["storageClass"])
	} else {
		s += fmt.Sprintf("Prepare encrypted bucket %s in %s with scoped state and lockfile access under %s/ via the existing same-account workload identity. ", b["bucket"], b["region"], b["prefix"])
	}
	if c["engine"] == "tekton" {
		s += "The profile supplies the account. Enable the approval CustomRun integration for human gates and write-once review storage.\n"
	} else {
		s += "Provide Argo artifact storage for review and restrict Suspend decisions to the managed approval flow.\n"
	}
	if p, ok := c["policy"].(object); ok {
		s += fmt.Sprintf("   Gate %s uses %s and profile %s for checks, %s for deployment decisions and the pinned platform environment with the requested operation. Review the reference rules. Allow still requires a claim, RequireApproval waits, Deny blocks. Evaluation errors stop execution.\n", p["version"], p["config"], p["profile"], p["deploy"])
	}
	s += "3. Run `iacstack contract validate workflow.yaml` and `iacstack contract test workflow.yaml`. These are offline checks. Verify storage, identity, policies and engine independently. After review, register only workflow.yaml via a PR with an explicit GitOps destination or `kubectl apply -n EXECUTION_NAMESPACE -f workflow.yaml` in a verified context. No new alias or Helm upgrade is needed with a compatible native profile.\n"
	s += fmt.Sprintf("4. Keep examples/stack.example.yaml separate. Review sourceRef against the platform catalog, inputs and workflowRef.name (%s). Register the intention separately in the authorized stack namespace. OnDemand + Retain requires an explicit run. Continuous can start on first sync. Reuse this definition across compatible stacks. Review the exact plan ID before decisions.\n", c["name"])
	s += "5. Inspect effects and receipts before retry. Never replay a claimed plan. Drain attempts before removing references. Retain state and evidence, then remove only owned expired reviews and work directories according to platform retention.\n\nPT-BR · Valide offline, confira o perfil e registre somente workflow.yaml no destino aprovado. Mantenha a intenção separada. Preserve o state e revise as permissões e o plano. Consulte docs/generate-workflow.pt-BR.md no Controller.\n"
	return s
}

func bundle(c object) (map[string][]byte, error) {
	files := map[string][]byte{"README.md": []byte(guide(c))}
	for name, v := range map[string]object{"workflow.yaml": native(c), example: stack(c)} {
		data, err := yaml.Marshal(v)
		if err != nil {
			return nil, err
		}
		files[name] = data
	}
	sums := object{}
	for k, v := range files {
		sums[k] = fmt.Sprintf("%x", sha256.Sum256(v))
	}
	lock, err := yaml.Marshal(object{"catalog": c, "sha256": sums, "entrypoint": "runner.py", "kitRevision": kitRevision, "runtime": []string{"python3", "git", "iacstack", "kubectl"}, "module": stack(c)["spec"].(object)["sourceRef"]})
	files["generation.lock.yaml"] = lock
	return files, err
}

// Reserve a new directory exclusively, roll back only files created by this invocation.
func save(dir string, files map[string][]byte, validate func(string) bool) (err error) {
	dir = filepath.Clean(dir)
	if err = os.Mkdir(dir, 0700); err != nil {
		return err
	}
	created := []string{dir}
	defer func() {
		if err != nil {
			for i := len(created) - 1; i >= 0; i-- {
				_ = os.Remove(created[i])
			}
		}
	}()
	sub := filepath.Join(dir, "examples")
	if err = os.Mkdir(sub, 0700); err != nil {
		return err
	}
	created = append(created, sub)
	for _, name := range []string{"workflow.yaml", example, "README.md", "generation.lock.yaml"} {
		p := filepath.Join(dir, name)
		f, e := os.OpenFile(p, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if e != nil {
			return e
		}
		created = append(created, p)
		_, e = f.Write(files[name])
		closeErr := f.Close()
		if e != nil {
			return e
		}
		if closeErr != nil {
			return closeErr
		}
		if name == "workflow.yaml" && !validate(p) {
			return fmt.Errorf("contract validation failed")
		}
	}
	return nil
}

func Run(args []string, out, stderr io.Writer, validate func(string) bool) int {
	if len(args) == 0 || args[0] != "workflow" {
		if len(args) == 1 && args[0] == "--help" {
			fmt.Fprintln(out, "iacstack generate workflow --help")
			return 0
		}
		fmt.Fprintln(stderr, "iacstack generate workflow --help")
		return 2
	}
	c, dir, err := parse(args[1:], out)
	if err == flag.ErrHelp {
		return 0
	}
	if err != nil {
		fmt.Fprintln(stderr, "Invalid options. Check for unknown, empty or repeated flags. Use generate workflow --help. ", err)
		return 2
	}
	files, err := bundle(c)
	if err == nil {
		err = save(dir, files, validate)
	}
	if err != nil {
		fmt.Fprintln(stderr, "Bundle unavailable. Use a new directory under a writable existing parent and check the workflow contract. Existing files are preserved.")
		return 5
	}
	fmt.Fprintf(out, "Generated %s in %s (offline). Review README.md before registration.\n", c["name"], dir)
	return 0
}
