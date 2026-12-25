package cli

import (
	"bufio"
	"bytes"
	"context"
	"fmt"
	"io"
	"regexp"
)

func showSteps(out io.Writer, nodes []operatorNode, verbose bool) error {
	// Never collapse two loop/retry instances or hide an unexpected failure.
	seen := make(map[string]bool)
	for _, node := range nodes {
		display := terminalCell(node.DisplayName)
		if node.Type != "Pod" && node.Type != "Suspend" {
			if node.Phase == "Failed" || node.Phase == "Error" {
				verbose = true
			}
			continue
		}
		if display == "" || seen[display] {
			verbose = true
		}
		seen[display] = true
	}
	if verbose || len(seen) == 0 {
		fmt.Fprintln(out, "STEP\tNAME\tSTATE\tNODE_ID\tTYPE")
		for _, node := range nodes {
			fmt.Fprintf(out, "%s\t%s\t%s\t%s\t%s\n", terminalCell(node.DisplayName), terminalCell(node.Name), terminalCell(node.Phase), node.ID, terminalCell(node.Type))
		}
	} else {
		fmt.Fprintln(out, "STEP\tSTATE")
		for _, node := range nodes {
			if node.Type == "Pod" || node.Type == "Suspend" {
				fmt.Fprintf(out, "%s\t%s\n", terminalCell(node.DisplayName), terminalCell(node.Phase))
			}
		}
	}
	return nil
}

// Only collapse blank lines and an exact successful executor footer. Never
// filter based on severity substrings or drop the start of a long log.
var executorFooter = regexp.MustCompile(`^time="[0-9TZ:.+-]+" level=info msg="sub-process exited" argo=true error="<nil>"$`)

func streamLogs(ctx context.Context, kube kubeCall, out io.Writer, raw bool, args ...string) error {
	if raw {
		return kube(ctx, nil, out, args...)
	}
	r, w := io.Pipe()
	defer r.Close()
	go func() { _ = w.CloseWithError(kube(ctx, nil, w, args...)) }()
	reader := bufio.NewReader(r)
	long := false
	for {
		fragment, err := reader.ReadSlice('\n')
		if len(fragment) > 0 && (long || err == bufio.ErrBufferFull || (string(fragment) != "\n" && string(fragment) != "\r\n" && !executorFooter.Match(bytes.TrimRight(fragment, "\r\n")))) {
			if _, e := out.Write(fragment); e != nil {
				return e
			}
		}
		long = err == bufio.ErrBufferFull
		if err == io.EOF {
			return nil
		}
		if err != nil && !long {
			return err
		}
	}
}
