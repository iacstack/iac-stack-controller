package main

import (
	"context"
	"flag"
	"os"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/controller"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/observability"
	"go.opentelemetry.io/otel/trace"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/healthz"
	"sigs.k8s.io/controller-runtime/pkg/log/zap"
	"sigs.k8s.io/controller-runtime/pkg/metrics"
	metricsserver "sigs.k8s.io/controller-runtime/pkg/metrics/server"
)

func main() {
	var configPath string
	flag.StringVar(&configPath, "config", "/etc/iacstack-config/controller-config.yaml", "contrato de integração")
	opts := zap.Options{}
	opts.BindFlags(flag.CommandLine)
	flag.Parse()
	ctrl.SetLogger(zap.New(zap.UseFlagOptions(&opts)))
	logger := ctrl.Log.WithName("setup")
	config, e := controller.LoadConfig(configPath)
	if e != nil {
		logger.Error(e, "configuração inválida")
		os.Exit(1)
	}
	stackNS := config.Controller.StackNamespace
	watchAll := config.Controller.WatchAllNamespaces
	var stackNamespaces map[string]cache.Config
	if !watchAll {
		stackNamespaces = map[string]cache.Config{stackNS: {}}
	}
	defaultWorkflow, integrations, e := config.Integrations()
	if e != nil {
		logger.Error(e, "integrações inválidas")
		os.Exit(1)
	}
	workflowNamespaces := map[string]cache.Config{}
	watchedNamespaces := map[string]bool{}
	localWorkflows := false
	for _, integration := range integrations {
		if integration.UsesStackNamespace() {
			localWorkflows = true
			continue
		}
		workflowNamespaces[integration.Namespace] = cache.Config{}
		watchedNamespaces[integration.Namespace] = true
	}
	if localWorkflows {
		if watchAll {
			workflowNamespaces = nil
		} else {
			workflowNamespaces[stackNS] = cache.Config{}
		}
	}
	workers, leader := config.Controller.Workers, *config.Controller.LeaderElection
	lease := 15 * time.Second
	renew := 10 * time.Second
	retry := 2 * time.Second
	manager, e := ctrl.NewManager(ctrl.GetConfigOrDie(), ctrl.Options{
		Cache: cache.Options{ByObject: map[client.Object]cache.ByObject{
			controller.StackObject():                 {Namespaces: stackNamespaces},
			controller.ReconcileRequestObject():      {Namespaces: stackNamespaces},
			execution.Object("IaCStackClaim"):        {Namespaces: stackNamespaces},
			execution.Object("IaCStackRetryRequest"): {Namespaces: stackNamespaces},
			controller.RunRequestObject():            {Namespaces: stackNamespaces},
			argo.WorkflowObject():                    {Namespaces: workflowNamespaces},
		}},
		LeaderElection: leader, LeaderElectionID: "iacstack-controller.iacstack.io", LeaderElectionNamespace: stackNS, LeaseDuration: &lease, RenewDeadline: &renew, RetryPeriod: &retry,
		Metrics: metricsserver.Options{BindAddress: ":8080"}, HealthProbeBindAddress: ":8081",
	})
	if e != nil {
		logger.Error(e, "manager")
		os.Exit(1)
	}
	engines := make(map[string]execution.Engine, len(integrations))
	for name, integration := range integrations {
		engines[name] = &argo.Adapter{Client: manager.GetClient(), Reader: manager.GetAPIReader(), Config: integration}
	}
	metricsNamespace := stackNS
	if watchAll {
		metricsNamespace = ""
	}
	metrics.Registry.MustRegister(observability.NewHealthCollector(manager.GetCache(), metricsNamespace))
	metrics.Registry.MustRegister(observability.NewRunRequestCollector(manager.GetCache(), metricsNamespace))
	observer := &observability.Observer{Metrics: observability.NewMetrics(metrics.Registry), Recorder: manager.GetEventRecorderFor("iacstack-controller")}
	windows, _ := controller.CompileWindows(config.Windows)
	r := &controller.Reconciler{Windows: windows, Observer: observer, Client: manager.GetClient(), Reader: manager.GetAPIReader(), StackNamespace: stackNS, WatchAllNamespaces: watchAll, Engines: engines, DefaultWorkflow: defaultWorkflow}
	provider, e := observability.NewTraceProvider(context.Background(), os.Getenv("IACSTACK_OTLP_TRACES_ENDPOINT"))
	if e != nil {
		logger.Error(e, "tracing configuration")
		os.Exit(1)
	}
	var tracer trace.Tracer
	if provider != nil {
		tracer = provider.Tracer("iacstack/controller")
	}
	if e = r.SetupWithManager(manager, workers, argo.WorkflowObject(), argo.WatchHandlerForScope(stackNS, watchAll, watchedNamespaces, localWorkflows), tracer); e != nil {
		logger.Error(e, "controller")
		os.Exit(1)
	}
	if e = manager.AddHealthzCheck("healthz", healthz.Ping); e != nil {
		logger.Error(e, "healthz")
		os.Exit(1)
	}
	if e = manager.AddReadyzCheck("readyz", healthz.Ping); e != nil {
		logger.Error(e, "readyz")
		os.Exit(1)
	}
	logger.Info("controller configured", "event", "controller.configured", "stackNamespace", stackNS, "watchAllNamespaces", watchAll, "defaultWorkflow", defaultWorkflow, "integrations", len(integrations), "workers", workers, "leaderElection", leader)
	e = manager.Start(ctrl.SetupSignalHandler())
	if provider != nil {
		ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		if err := provider.Shutdown(ctx); err != nil {
			logger.Info("trace exporter did not drain before shutdown", "event", "tracing.shutdown_incomplete")
		}
		cancel()
	}
	if e != nil {
		logger.Error(e, "manager encerrado")
		os.Exit(1)
	}
}
