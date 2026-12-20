package argo

import (
	"context"

	"k8s.io/apimachinery/pkg/util/validation"

	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/handler"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

func stackName(o client.Object) string {
	if name := o.GetLabels()[stackNameKey]; name != "" {
		return name
	}
	return o.GetAnnotations()[stackNameKey]
}

func (a *Adapter) WatchHandler(stackNamespace string) handler.EventHandler {
	return WatchHandlerForNamespaces(stackNamespace, map[string]bool{a.Config.Namespace: true})
}

// WatchHandlerForNamespaces preserves the fixed-namespace watch contract.
func WatchHandlerForNamespaces(stackNamespace string, namespaces map[string]bool) handler.EventHandler {
	return WatchHandlerForScope(stackNamespace, false, namespaces, false)
}

// WatchHandlerForScope maps validated workflow metadata to a namespaced queue key.
// This only wakes reconciliation; the adapter independently verifies execution identity.
func WatchHandlerForScope(legacyStackNamespace string, watchAll bool, fixed map[string]bool, local bool) handler.EventHandler {
	return handler.EnqueueRequestsFromMapFunc(func(_ context.Context, o client.Object) []reconcile.Request {
		if key, ok := workflowStackKey(o, legacyStackNamespace, watchAll, fixed, local); ok {
			return []reconcile.Request{{NamespacedName: key}}
		}
		return nil
	})
}

func workflowStackKey(o client.Object, legacyStackNamespace string, watchAll bool, fixed map[string]bool, local bool) (client.ObjectKey, bool) {
	labels := o.GetLabels()
	if labels[workflowLabel] != workflowLabelValue {
		return client.ObjectKey{}, false
	}
	name, namespace := stackName(o), labels[stackNamespaceKey]
	if namespace == "" && fixed[o.GetNamespace()] {
		namespace = legacyStackNamespace
	}
	if len(validation.IsDNS1123Subdomain(name)) != 0 || len(validation.IsDNS1123Label(namespace)) != 0 ||
		(!watchAll && namespace != legacyStackNamespace) || (!fixed[o.GetNamespace()] && (!local || o.GetNamespace() != namespace)) {
		return client.ObjectKey{}, false
	}
	return client.ObjectKey{Namespace: namespace, Name: name}, true
}
