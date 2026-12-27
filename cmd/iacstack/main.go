package main

import (
	"context"
	"fmt"
	"io"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"

	"github.com/iacstack/iac-stack-controller/internal/cli"
)

// The release job injects the reviewed version into standalone plugins.
var version = "dev"

func run(ctx context.Context, executable string, args []string, stdout, stderr io.Writer) int {
	name := strings.TrimSuffix(strings.ToLower(filepath.Base(executable)), ".exe")
	if name == "kubectl-iacstack" {
		args = append([]string{"kubectl"}, args...)
	}
	if len(args) == 2 && args[0] == "kubectl" && (args[1] == "version" || args[1] == "--version") {
		fmt.Fprintln(stdout, "kubectl-iacstack", version)
		return 0
	}
	return cli.RunWithLookupEnv(ctx, args, os.LookupEnv, stdout, stderr)
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	code := run(ctx, os.Args[0], os.Args[1:], os.Stdout, os.Stderr)
	stop()
	os.Exit(code)
}
