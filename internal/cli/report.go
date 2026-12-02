package cli

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"flag"
	"fmt"
	"html/template"
	"io"
	"os"
	"regexp"
	"sort"
)

//go:embed plan-report.html
var planReportHTML string

var (
	planReportTemplate = template.Must(template.New("plan").Parse(planReportHTML))
	planVersion        = regexp.MustCompile(`^1\.[0-9]+$`)
	reportIdentifier   = regexp.MustCompile(`^[a-zA-Z0-9_-]{1,128}$`)
)

const maxPlanJSON = 32 << 20

type planChange struct {
	Mode   string `json:"mode"`
	Type   string `json:"type"`
	Name   string `json:"name"`
	Change struct {
		Actions []string `json:"actions"`
	} `json:"change"`
}

type showPlan struct {
	FormatVersion string          `json:"format_version"`
	PlannedValues json.RawMessage `json:"planned_values"`
	Changes       []planChange    `json:"resource_changes"`
	Errored       bool            `json:"errored"`
	Complete      *bool           `json:"complete"`
}

type reportRow struct {
	Action   string
	Resource string
	Count    int
}

type planReport struct {
	Create, Update, Delete, Replace, Other int
	Rows                                   []reportRow
	Incomplete                             bool
}

func runReport(args []string, input io.Reader, stdout, stderr io.Writer) int {
	fail := func(code int, message string) int {
		fmt.Fprintln(stderr, "iacstack report:", message)
		return code
	}
	if len(args) == 0 || args[0] != "plan" {
		return fail(exitInvalid, "use report plan --help")
	}
	flags := flag.NewFlagSet("report plan", flag.ContinueOnError)
	flags.SetOutput(io.Discard)
	output := flags.String("output", "-", "")
	if err := flags.Parse(args[1:]); err == flag.ErrHelp {
		fmt.Fprintln(stdout, "Uso: iacstack report plan [--output ARQUIVO|-]\nLê o JSON de terraform show ou tofu show em stdin. Usa stdout por padrão.")
		return 0
	} else if err != nil || flags.NArg() != 0 || *output == "" {
		return fail(exitInvalid, "argumentos inválidos. Use report plan --help")
	}

	data, err := io.ReadAll(io.LimitReader(input, maxPlanJSON+1))
	if err != nil {
		return fail(exitOperational, "falha ao ler o plano")
	}
	var plan showPlan
	if len(data) > maxPlanJSON ||
		json.Unmarshal(data, &plan) != nil ||
		!planVersion.MatchString(plan.FormatVersion) ||
		(len(plan.PlannedValues) == 0 && plan.Changes == nil) {
		return fail(exitInvalid, "esperado JSON de plano em formato 1.x, com até 32 MiB")
	}
	if plan.Errored {
		return fail(exitInvalid, "o plano contém erros; revise o log da pipeline")
	}

	report := summarizePlan(plan)
	var html bytes.Buffer
	if err := planReportTemplate.Execute(&html, report); err != nil {
		return fail(exitOperational, "falha ao gerar o relatório")
	}
	if *output == "-" {
		_, err = stdout.Write(html.Bytes())
	} else {
		err = os.WriteFile(*output, html.Bytes(), 0o600)
	}
	if err != nil {
		return fail(exitOperational, "falha ao salvar o relatório")
	}
	return 0
}

func summarizePlan(plan showPlan) planReport {
	r := planReport{Incomplete: plan.Complete != nil && !*plan.Complete}
	rows := map[[2]string]int{}
	for _, resource := range plan.Changes {
		if resource.Mode != "managed" {
			continue
		}
		action := "Other"
		switch actions := resource.Change.Actions; {
		case len(actions) == 1 && actions[0] == "create":
			action = "Create"
			r.Create++
		case len(actions) == 1 && actions[0] == "update":
			action = "Update"
			r.Update++
		case len(actions) == 1 && actions[0] == "delete":
			action = "Delete"
			r.Delete++
		case len(actions) == 2 && ((actions[0] == "create" && actions[1] == "delete") || (actions[0] == "delete" && actions[1] == "create")):
			action = "Replace"
			r.Replace++
		case len(actions) == 1 && (actions[0] == "no-op" || actions[0] == "read"):
			continue
		default:
			r.Other++
		}
		// Do not render plan addresses: indexed instances can contain input values.
		name := "Managed resource"
		if reportIdentifier.MatchString(resource.Type) && reportIdentifier.MatchString(resource.Name) {
			name = resource.Type + "." + resource.Name
		}
		rows[[2]string{action, name}]++
	}
	for key, count := range rows {
		r.Rows = append(r.Rows, reportRow{Action: key[0], Resource: key[1], Count: count})
	}
	sort.Slice(r.Rows, func(i, j int) bool {
		if r.Rows[i].Action != r.Rows[j].Action {
			return r.Rows[i].Action < r.Rows[j].Action
		}
		return r.Rows[i].Resource < r.Rows[j].Resource
	})
	return r
}
