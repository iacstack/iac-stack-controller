package main

import (
	"context"
	"flag"
	"os"
	"time"

	"github.com/iacstack/iac-stack-controller/internal/controller"
	"github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/execution/argo"
	"github.com/iacstack/iac-stack-controller/internal/execution/tekton"
	"github.com/iacstack/iac-stack-controller/internal/observability"
	"go.opentelemetry.io/otel/trace"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/handler"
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
	hasArgo, hasTekton, localTekton := false, false, false
	tektonNamespaces := map[string]cache.Config{}
	workflowNamespaces := map[string]cache.Config{}
	watchedNamespaces := map[string]bool{}
	localWorkflows := false
	nativeScopes := map[string]controller.NativeProfile{}
	nativeWatch := map[string]map[string]cache.Config{}
	placements := make([]controller.NamedWorkflow, 0, len(integrations)+len(config.NativeWorkflows))
	for _, w := range integrations {
		placements = append(placements, w)
	}
	for _, p := range config.NativeWorkflows {
		nativeScopes[p.StackNamespace] = p
		kind := p.Object().GetKind()
		if nativeWatch[kind] == nil {
			nativeWatch[kind] = map[string]cache.Config{}
		}
		nativeWatch[kind][p.Namespace] = cache.Config{}
		w := controller.NamedWorkflow{Engine: p.Engine}
		w.Namespace = p.Namespace
		placements = append(placements, w)
	}
	for _, integration := range placements {
		if integration.Engine == "tekton" {
			hasTekton = true
			if integration.UsesStackNamespace() {
				localTekton = true
				tektonNamespaces[stackNS] = cache.Config{}
			} else {
				tektonNamespaces[integration.Namespace] = cache.Config{}
			}
			continue
		}
		hasArgo = true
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
	objects := map[client.Object]cache.ByObject{
		controller.StackObject():                 {Namespaces: stackNamespaces},
		controller.ReconcileRequestObject():      {Namespaces: stackNamespaces},
		execution.Object("IaCStackCheckRequest"): {Namespaces: stackNamespaces},
		execution.Object("IaCStackClaim"):        {Namespaces: stackNamespaces},
		execution.Object("IaCStackRetryRequest"): {Namespaces: stackNamespaces},
		controller.RunRequestObject():            {Namespaces: stackNamespaces},
	}
	if config.Platform.Composition.Enabled {
		selected := map[string]cache.Config{}
		for _, source := range config.Platform.Composition.Sources {
			for _, entry := range source.Entries {
				selected[entry.Namespace] = cache.Config{}
			}
		}
		objects[controller.CompositionObject()] = cache.ByObject{Namespaces: selected}
	}
	for kind, namespaces := range nativeWatch {
		var def client.Object
		for _, p := range config.NativeWorkflows {
			if p.Object().GetKind() == kind {
				def = p.Object()
				break
			}
		}
		objects[def] = cache.ByObject{Namespaces: namespaces}
	}
	if hasArgo {
		objects[argo.WorkflowObject()] = cache.ByObject{Namespaces: workflowNamespaces}
	}
	if hasTekton {
		if localTekton && watchAll {
			tektonNamespaces = nil
		}
		for _, kind := range []string{"PipelineRun", "TaskRun", "CustomRun"} {
			objects[tekton.Native(kind)] = cache.ByObject{Namespaces: tektonNamespaces}
		}
	}
	manager, e := ctrl.NewManager(ctrl.GetConfigOrDie(), ctrl.Options{Cache: cache.Options{ByObject: objects},
		LeaderElection: leader, LeaderElectionID: "iacstack-controller.iacstack.io", LeaderElectionNamespace: stackNS, LeaseDuration: &lease, RenewDeadline: &renew, RetryPeriod: &retry,
		Metrics: metricsserver.Options{BindAddress: ":8080"}, HealthProbeBindAddress: ":8081",
	})
	if e != nil {
		logger.Error(e, "manager")
		os.Exit(1)
	}
	engines := make(map[string]execution.Engine, len(integrations))
	checks := map[string]controller.CheckProfile{}
	for name, integration := range integrations {
		if integration.Check != nil {
			checks[name] = *integration.Check
		}
		if integration.Engine == "tekton" {
			engines[name] = &tekton.Adapter{Client: manager.GetClient(), Reader: manager.GetAPIReader(), Config: integration.Tekton()}
		} else {
			engines[name] = &argo.Adapter{Client: manager.GetClient(), Reader: manager.GetAPIReader(), Config: integration.WorkflowConfig}
		}
	}
	metricsNamespace := stackNS
	if watchAll {
		metricsNamespace = ""
	}
	health := observability.NewHealthCollector(manager.GetCache(), metricsNamespace)
	health.DriftConfigured = controller.DriftMonitoringConfigured
	metrics.Registry.MustRegister(health, observability.NewCheckRequestCollector(manager.GetCache(), metricsNamespace))
	metrics.Registry.MustRegister(observability.NewRunRequestCollector(manager.GetCache(), metricsNamespace))
	observer := &observability.Observer{Metrics: observability.NewMetrics(metrics.Registry), Recorder: manager.GetEventRecorderFor("iacstack-controller")}
	windows, _ := controller.CompileWindows(config.Windows)
	r := &controller.Reconciler{Platform: config.Platform, Native: nativeScopes, NativeCache: manager.GetCache(), Checks: checks, Windows: windows, Observer: observer, Client: manager.GetClient(), Reader: manager.GetAPIReader(), StackNamespace: stackNS, WatchAllNamespaces: watchAll, Engines: engines, DefaultWorkflow: defaultWorkflow}
	provider, e := observability.NewTraceProvider(context.Background(), os.Getenv("IACSTACK_OTLP_TRACES_ENDPOINT"))
	if e != nil {
		logger.Error(e, "tracing configuration")
		os.Exit(1)
	}
	var tracer trace.Tracer
	if provider != nil {
		tracer = provider.Tracer("iacstack/controller")
	}
	var watches []controller.EngineWatch
	if hasArgo {
		watches = append(watches, controller.EngineWatch{Object: argo.WorkflowObject(), Handler: argo.WatchHandlerForScope(stackNS, watchAll, watchedNamespaces, localWorkflows)})
	}
	if hasTekton {
		scope := func(ns string) bool { return ns != "" && (watchAll || ns == stackNS) }
		reader := manager.GetAPIReader()
		gate := tekton.GateReconciler{Reader: reader, Watches: scope, Restore: func(ctx context.Context, name, ns string, snapshot controller.M) (*tekton.Adapter, error) {
			engine, err := r.RestoreNative(ctx, name, ns, snapshot)
			a, _ := engine.(*tekton.Adapter)
			return a, err
		}, Resolve: func(alias, ns string) (*tekton.Adapter, error) {
			a, ok := engines[alias].(*tekton.Adapter)
			if !ok {
				return nil, nil
			}
			resolved, err := a.ForStackNamespace(ns)
			if err != nil {
				return nil, err
			}
			return resolved.(*tekton.Adapter), nil
		}}
		if e = ctrl.NewControllerManagedBy(manager).Named("iacstack-customrun").For(tekton.Native("CustomRun")).Complete(gate); e != nil {
			logger.Error(e, "CustomRun")
			os.Exit(1)
		}
		events := handler.EnqueueRequestsFromMapFunc(func(ctx context.Context, o client.Object) []ctrl.Request {
			if o.GetObjectKind().GroupVersionKind().Kind != "PipelineRun" {
				owner := metav1.GetControllerOf(o)
				if owner == nil || owner.Kind != "PipelineRun" {
					return nil
				}
				parent := tekton.Native("PipelineRun")
				if reader.Get(ctx, client.ObjectKey{Namespace: o.GetNamespace(), Name: owner.Name}, parent) != nil || parent.GetUID() != owner.UID {
					return nil
				}
				o = parent
			}
			ns, name := o.GetAnnotations()["iacstack.io/namespace"], o.GetAnnotations()["iacstack.io/stack"]
			if !scope(ns) || name == "" {
				return nil
			}
			return []ctrl.Request{{NamespacedName: client.ObjectKey{Namespace: ns, Name: name}}}
		})
		for _, kind := range []string{"PipelineRun", "TaskRun", "CustomRun"} {
			watches = append(watches, controller.EngineWatch{Object: tekton.Native(kind), Handler: events})
		}
	}
	if e = r.SetupWithManager(manager, workers, watches, tracer); e != nil {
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
