package cli

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"sort"
	"time"

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/fleet"
	"k8s.io/apimachinery/pkg/util/validation"
)

type impactRow struct {
	Name       string `json:"name"`
	UID        string `json:"uid"`
	Generation int64  `json:"generation"`
	State      string `json:"state"`
	Binding    string `json:"binding,omitempty"`
	Depth      int    `json:"depth"`
	Direct     bool   `json:"direct"`
}

func impact(ctx context.Context, opt operatorOptions, uid string, kube kubeCall, out io.Writer) error {
	raw, err := captureKube(ctx, kube, "-n", opt.namespace, "get", "iacstacks.iacstack.io", "-o", "json")
	if err != nil {
		return errors.New("cannot list IaCStacks in the selected namespace")
	}
	var list struct{ Items []json.RawMessage }
	if json.Unmarshal(raw, &list) != nil || list.Items == nil {
		return errors.New("missing namespace snapshot")
	}
	graph := fleet.Graph{}
	nodes := map[string]impactRow{}
	duplicate := map[string]bool{}
	partial := false
	for _, item := range list.Items {
		var s fleetStack
		var extra struct {
			Spec   struct{ DependsOn []api.Dependency }
			Status struct{ ResolvedSource struct{ Binding string } }
		}
		if json.Unmarshal(item, &s) != nil || json.Unmarshal(item, &extra) != nil || s.Metadata.Namespace != opt.namespace || !execution.ValidOpaque(s.Metadata.UID) || len(validation.IsDNS1123Subdomain(s.Metadata.Name)) != 0 {
			partial = true
			continue
		}
		m := s.Metadata
		if _, ok := nodes[m.Name]; ok {
			duplicate[m.Name] = true
			partial = true
			continue
		}
		b := extra.Status.ResolvedSource.Binding
		if !execution.ValidOpaque(b) {
			b = ""
		}
		nodes[m.Name] = impactRow{Name: m.Name, UID: m.UID, Generation: m.Generation, State: summarizeFleetStack(s, time.Now()).State, Binding: b}
		graph[m.Name] = extra.Spec.DependsOn
	}
	for n := range duplicate {
		delete(nodes, n)
		delete(graph, n)
	}
	if nodes[opt.stack].UID != uid {
		return errors.New("target disappeared or was replaced during impact lookup")
	}
	for _, deps := range graph {
		for _, dep := range deps {
			if _, ok := nodes[dep.Name]; !ok {
				partial = true
			}
		}
	}
	depths, cycle := graph.Descendants(opt.stack)
	rows := []impactRow{}
	for name, d := range depths {
		row := nodes[name]
		row.Depth = d
		row.Direct = d == 1
		rows = append(rows, row)
	}
	sort.Slice(rows, func(i, j int) bool {
		if rows[i].Depth == rows[j].Depth {
			return rows[i].Name < rows[j].Name
		}
		return rows[i].Depth < rows[j].Depth
	})
	if opt.output == "json" {
		return json.NewEncoder(out).Encode(map[string]any{"namespace": opt.namespace, "target": nodes[opt.stack], "assessment": "Possible", "cycle": cycle, "partial": partial, "descendants": rows})
	}
	fmt.Fprintf(out, "Possible downstream impact of %s/%s (%s)  cycle=%t  partial=%t\n", opt.namespace, opt.stack, uid, cycle, partial)
	fmt.Fprintln(out, "DEPTH\tNAME\tUID\tGENERATION\tSTATE\tBINDING")
	for _, row := range rows {
		fmt.Fprintf(out, "%d\t%s\t%s\t%d\t%s\t%s\n", row.Depth, row.Name, row.UID, row.Generation, row.State, row.Binding)
	}
	return nil
}
