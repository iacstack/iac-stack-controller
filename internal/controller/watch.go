package controller

import (
	"context"
	"slices"

	execengine "github.com/iacstack/iac-stack-controller/internal/execution"
	"github.com/iacstack/iac-stack-controller/internal/observability"
	"go.opentelemetry.io/otel/trace"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	ctrl "sigs.k8s.io/controller-runtime"
	"sigs.k8s.io/controller-runtime/pkg/builder"
	"sigs.k8s.io/controller-runtime/pkg/client"
	crcontroller "sigs.k8s.io/controller-runtime/pkg/controller"
	"sigs.k8s.io/controller-runtime/pkg/event"
	"sigs.k8s.io/controller-runtime/pkg/handler"
	"sigs.k8s.io/controller-runtime/pkg/log"
	"sigs.k8s.io/controller-runtime/pkg/predicate"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

const dependencyIndex = "iacstack.dependsOn"

func (r *Reconciler) watchesNamespace(namespace string) bool {
	return namespace != "" && (r.WatchAllNamespaces || namespace == r.StackNamespace)
}

type EngineWatch struct {
	Object  client.Object
	Handler handler.EventHandler
}

func (r *Reconciler) SetupWithManager(m ctrl.Manager, workers int, watches []EngineWatch, tracer trace.Tracer) error {
	ctx := context.Background()
	if r.Platform.enabled() {
		r.registerPlatformMetrics()
		if err := m.Add(&platformPublisher{r, m}); err != nil {
			return err
		}
		if r.Platform.Composition.Enabled {
			if err := r.setupComposition(m); err != nil {
				return err
			}
		}
	}
	if e := m.GetFieldIndexer().IndexField(ctx, stackObject(), dependencyIndex, func(o client.Object) []string {
		s, e := specOf(o.(*unstructured.Unstructured))
		if e != nil {
			return nil
		}
		names := []string{}
		for _, d := range s.DependsOn {
			names = append(names, d.Name)
		}
		return names
	}); e != nil {
		return e
	}
	// Eventos de dependências acionam também os pais (teardown reverso).
	neighbors := handler.EnqueueRequestsFromMapFunc(func(ctx context.Context, o client.Object) []reconcile.Request {
		if !r.watchesNamespace(o.GetNamespace()) {
			return nil
		}
		// O índice de dependências pertence ao cache, inclusive para objetos unstructured.
		list := stackList()
		if e := m.GetCache().List(ctx, list, client.InNamespace(o.GetNamespace()), client.MatchingFields{dependencyIndex: o.GetName()}); e != nil {
			log.FromContext(ctx).Error(e, "index de dependências")
			return nil
		}
		names := []string{}
		for _, item := range list.Items {
			names = append(names, item.GetName())
		}
		s, e := specOf(o.(*unstructured.Unstructured))
		if e == nil {
			for _, d := range s.DependsOn {
				if !slices.Contains(names, d.Name) {
					names = append(names, d.Name)
				}
			}
		}
		reqs := []reconcile.Request{}
		for _, name := range names {
			reqs = append(reqs, reconcile.Request{NamespacedName: client.ObjectKey{Namespace: o.GetNamespace(), Name: name}})
		}
		return reqs
	})
	// Status do runner, geração, anotação Git e exclusão precisam gerar eventos.
	// Atualizações sem alteração efetiva de conteúdo não disparam a fila.
	changed := predicate.Funcs{UpdateFunc: func(e event.UpdateEvent) bool {
		return e.ObjectOld.GetResourceVersion() != e.ObjectNew.GetResourceVersion()
	}}
	requests := handler.EnqueueRequestsFromMapFunc(func(_ context.Context, o client.Object) []reconcile.Request {
		if !r.watchesNamespace(o.GetNamespace()) {
			return nil
		}
		return []reconcile.Request{{NamespacedName: client.ObjectKeyFromObject(o)}}
	})
	individualRequests := handler.EnqueueRequestsFromMapFunc(func(_ context.Context, o client.Object) []reconcile.Request {
		if !r.watchesNamespace(o.GetNamespace()) {
			return nil
		}
		raw := o.(*unstructured.Unstructured)
		name := str(obj(obj(raw.Object["spec"])["stackRef"])["name"])
		if name == "" {
			return nil
		}
		return []reconcile.Request{{NamespacedName: client.ObjectKey{Namespace: o.GetNamespace(), Name: name}}}
	})
	if err := ctrl.NewControllerManagedBy(m).Named("iacstack-check-request").For(checkObject()).Complete(checkReconciler{r}); err != nil {
		return err
	}
	if err := ctrl.NewControllerManagedBy(m).Named("iacstack-retry-request").For(retryObject()).Complete(retryProjection{r}); err != nil {
		return err
	}
	if err := ctrl.NewControllerManagedBy(m).Named("iacstack-run-request").For(RunRequestObject(), builder.WithPredicates(changed)).WithOptions(crcontroller.Options{MaxConcurrentReconciles: workers}).Complete(&RunRequestReconciler{Parent: r}); err != nil {
		return err
	}
	b := ctrl.NewControllerManagedBy(m).Named("iacstack").
		For(stackObject(), builder.WithPredicates(changed)).
		Watches(stackObject(), neighbors, builder.WithPredicates(changed)).
		Watches(ReconcileRequestObject(), requests, builder.WithPredicates(changed)).
		Watches(execengine.Object("IaCStackClaim"), individualRequests, builder.WithPredicates(changed)).
		Watches(execengine.Object("IaCStackRetryRequest"), individualRequests, builder.WithPredicates(changed)).
		Watches(checkObject(), individualRequests, builder.WithPredicates(changed)).
		Watches(RunRequestObject(), individualRequests, builder.WithPredicates(changed)).
		WithOptions(crcontroller.Options{MaxConcurrentReconciles: workers})
	if len(r.Native) > 0 {
		const refIndex = "iacstack.workflowRef"
		if err := m.GetFieldIndexer().IndexField(ctx, stackObject(), refIndex, func(o client.Object) []string {
			name := stackReference(o.(*unstructured.Unstructured))
			if name == "" {
				return nil
			}
			return []string{name}
		}); err != nil {
			return err
		}
		seen := map[string]bool{}
		for _, profile := range r.Native {
			kind := profile.Object().GetKind()
			if seen[kind] {
				continue
			}
			seen[kind] = true
			b.Watches(profile.Object(), handler.EnqueueRequestsFromMapFunc(func(ctx context.Context, template client.Object) []reconcile.Request {
				if _, static := r.Engines[template.GetName()]; static {
					return nil
				}
				var targets []reconcile.Request
				for ns, p := range r.Native {
					if p.Object().GetKind() != kind || p.Namespace != template.GetNamespace() {
						continue
					}
					list := stackList()
					scope := ns
					if ns == "*" {
						scope = ""
						if !r.WatchAllNamespaces {
							scope = r.StackNamespace
						}
					}
					if err := m.GetCache().List(ctx, list, client.InNamespace(scope), client.MatchingFields{refIndex: template.GetName()}); err != nil {
						log.FromContext(ctx).Error(err, "native reference index")
						continue
					}
					for i := range list.Items {
						effective, ok := r.nativeProfile(list.Items[i].GetNamespace())
						if !ok || effective.StackNamespace != ns {
							continue
						}
						targets = append(targets, reconcile.Request{NamespacedName: client.ObjectKeyFromObject(&list.Items[i])})
					}
				}
				return targets
			}), builder.WithPredicates(changed))
		}
	}
	for _, w := range watches {
		b.Watches(w.Object, w.Handler, builder.WithPredicates(changed))
	}
	return b.Complete(observability.TraceReconciler(r, tracer))
}
