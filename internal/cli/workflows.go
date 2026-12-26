package cli

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"sort"

	"k8s.io/apimachinery/pkg/util/validation"
)

const workflowUsage = `kubectl iacstack workflows list -n EXECUTION_NAMESPACE [--engine argo|tekton] [-o json]
kubectl iacstack workflows describe NAME -n EXECUTION_NAMESPACE [--engine argo|tekton] [-o json]
Lists visible native definitions. The controller verifies the execution contract separately.
`

type visibleDefinition struct {
	Name       string `json:"name"`
	Namespace  string `json:"namespace"`
	Engine     string `json:"engine"`
	UID        string `json:"uid"`
	Generation int64  `json:"generation"`
}

func runWorkflows(ctx context.Context, args []string, kube kubeCall, out io.Writer) error {
	if len(args) == 0 || args[0] == "--help" || args[0] == "-h" {
		_, err := io.WriteString(out, workflowUsage)
		return err
	}
	op, args := args[0], args[1:]
	var ns, name, engine, format string
	if op == "describe" && len(args) > 0 {
		name, args = args[0], args[1:]
	}
	fs := flag.NewFlagSet("workflows", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.StringVar(&ns, "n", "", "")
	fs.StringVar(&ns, "namespace", "", "")
	fs.StringVar(&engine, "engine", "argo", "")
	fs.StringVar(&format, "o", "", "")
	fs.StringVar(&format, "output", "", "")
	if fs.Parse(args) != nil || fs.NArg() != 0 || (op != "list" && op != "describe") || (op == "describe" && len(validation.IsDNS1123Subdomain(name)) > 0) || len(validation.IsDNS1123Label(ns)) > 0 || (engine != "argo" && engine != "tekton") || (format != "" && format != "json") {
		return errors.New(workflowUsage)
	}
	resource := "workflowtemplates.argoproj.io"
	if engine == "tekton" {
		resource = "pipelines.tekton.dev"
	}
	call := []string{"-n", ns, "get", resource}
	if name != "" {
		call = append(call, name)
	}
	raw, err := captureKube(ctx, kube, append(call, "-o", "json")...)
	if err != nil {
		return fmt.Errorf("cannot %s native definitions in %s: check context, installed engine and RBAC: %w", op, ns, err)
	}
	type metadata struct{ Metadata visibleDefinition }
	var response struct{ Items []metadata }
	if name != "" {
		var item metadata
		if json.Unmarshal(raw, &item) != nil || item.Metadata.Name != name {
			return errors.New("unexpected native definition")
		}
		response.Items = []metadata{item}
	} else if json.Unmarshal(raw, &response) != nil || response.Items == nil {
		return errors.New("invalid native list")
	}
	rows := make([]visibleDefinition, 0, len(response.Items))
	for _, item := range response.Items {
		row := item.Metadata
		if row.Namespace != ns || len(validation.IsDNS1123Subdomain(row.Name)) > 0 || row.UID == "" || len(validation.IsDNS1123Subdomain(row.UID)) > 0 || row.Generation <= 0 {
			return errors.New("invalid native identity")
		}
		row.Engine = engine
		rows = append(rows, row)
	}
	sort.Slice(rows, func(i, j int) bool { return rows[i].Name < rows[j].Name })
	if format == "json" {
		if name != "" {
			return json.NewEncoder(out).Encode(rows[0])
		}
		return json.NewEncoder(out).Encode(rows)
	}
	fmt.Fprintln(out, "NAME\tENGINE\tNAMESPACE\tGENERATION\tUID")
	for _, r := range rows {
		fmt.Fprintf(out, "%s\t%s\t%s\t%d\t%s\n", r.Name, engine, ns, r.Generation, r.UID)
	}
	return nil
}
