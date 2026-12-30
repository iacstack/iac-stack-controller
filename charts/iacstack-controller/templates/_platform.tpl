{{/* Never infer an actor from the submitted resource. */}}
{{- define "iacstack.granted" -}}
{{- $test := list "false" -}}
{{- range $source := .root.Values.composition.sources -}}
{{- range $e := $source.entries -}}
{{- $grant := required "composition grant is missing" (get $.root.Values.composition.grants $e.consumeGrant) -}}
{{- $subjects := get $grant $.action | default dict -}}
{{- $users := $subjects.users | default list -}}
{{- $groups := $subjects.groups | default list -}}
{{- if and (or $users $groups) (or (ne $.action "destroy") $e.allowDestroy) -}}
{{- $ref := printf "%s.spec.templateRef" $.resource -}}
{{- $test = append $test (printf "(request.namespace == %s && %s.name == %s && %s.version == %s && %s.digest == %s && (request.userInfo.username in %s || request.userInfo.groups.exists(g, g in %s)))" ($e.namespace | toJson) $ref ($e.name | toJson) $ref ($e.version | toJson) $ref ($e.digest | toJson) ($users | toJson) ($groups | toJson)) -}}
{{- end -}}
{{- end -}}
{{- end -}}
({{ join " || " $test }})
{{- end -}}

{{- define "iacstack.policy" -}}
{{- $manager := printf "system:serviceaccount:%s:%s" .Release.Namespace (include "iacstack.serviceAccount" .) -}}
{{- $ns := list -}}
{{- range .Values.composition.sources -}}{{- range .entries -}}{{- $ns = append $ns .namespace -}}{{- end -}}{{- end -}}
failurePolicy: Fail
matchConstraints:
  matchPolicy: Equivalent
  namespaceSelector: {}
  objectSelector: {}
  resourceRules:
    - apiGroups: [iacstack.io]
      apiVersions: [v1alpha1, v1beta1]
      operations: [CREATE, UPDATE, DELETE]
      resources: [iacstackcompositions, iacstackcompositions/status, iacstacks, iacstacks/status, iacstackcheckrequests]
      scope: Namespaced
variables:
  - name: manager
    expression: 'request.userInfo.username == {{ $manager | toJson }}'
  - name: authorizedNamespace
    expression: 'request.namespace in {{ $ns | uniq | toJson }}'
  - name: protected
    expression: >-
      (object != null && (object.metadata.name.startsWith("iacsc-") ||
      (has(object.metadata.annotations) && object.metadata.annotations.exists(k,k.startsWith("iacstack.io/composition-"))))) ||
      (oldObject != null && (oldObject.metadata.name.startsWith("iacsc-") ||
      (has(oldObject.metadata.annotations) && oldObject.metadata.annotations.exists(k,k.startsWith("iacstack.io/composition-")))))
validations:
  - message: Composition identity or scope denied.
    reason: Forbidden
    expression: >-
      request.resource.resource != "iacstackcompositions" ||
      (variables.authorizedNamespace && request.name != "" &&
      (object == null || !has(object.metadata.ownerReferences) || size(object.metadata.ownerReferences) == 0) &&
      (variables.manager ?
        (request.operation == "UPDATE" && object.spec == oldObject.spec) :
        ((!has(request.subResource) || request.subResource == "") &&
         (request.operation == "DELETE" ||
          (request.operation == "CREATE" ? !has(object.metadata.finalizers) :
            (has(object.metadata.finalizers) == has(oldObject.metadata.finalizers) &&
             (!has(object.metadata.finalizers) || object.metadata.finalizers == oldObject.metadata.finalizers)))))))
  - message: No grant for this operation and immutable offering.
    reason: Forbidden
    expression: >-
      request.resource.resource != "iacstackcompositions" || variables.manager ||
      (request.operation == "CREATE" ?
        (!has(object.spec.teardown) && {{ include "iacstack.granted" (dict "root" . "resource" "object" "action" "create") }}) :
       request.operation == "DELETE" ?
        ((!has(oldObject.spec.teardown) || (has(oldObject.status) && oldObject.status.phase == "Destroyed")) &&
        {{ include "iacstack.granted" (dict "root" . "resource" "oldObject" "action" "delete") }}) :
       (!has(oldObject.spec.teardown) &&
        (has(object.spec.teardown) ?
          (object.spec.templateRef == oldObject.spec.templateRef && object.spec.parameters == oldObject.spec.parameters &&
           object.spec.suspend == oldObject.spec.suspend && !object.spec.suspend &&
           object.spec.teardown.parentUID == oldObject.metadata.uid && has(oldObject.status) &&
           oldObject.status.phase == "Ready" && oldObject.status.observedGeneration == oldObject.metadata.generation &&
           object.spec.teardown.renderDigest == oldObject.status.renderDigest &&
           {{ include "iacstack.granted" (dict "root" . "resource" "object" "action" "destroy") }}) :
          (object.spec.templateRef == oldObject.spec.templateRef ?
           {{ include "iacstack.granted" (dict "root" . "resource" "object" "action" "update") }} :
           ({{ include "iacstack.granted" (dict "root" . "resource" "object" "action" "upgrade") }} &&
            {{ include "iacstack.granted" (dict "root" . "resource" "oldObject" "action" "upgrade") }})))))
  - message: Reserved child identity or ownership.
    reason: Forbidden
    expression: >-
      request.resource.resource != "iacstacks" ||
      (!variables.protected ?
       !(variables.manager && request.operation == "CREATE") :
       (variables.manager && variables.authorizedNamespace && request.operation != "DELETE" &&
        object.metadata.name.startsWith("iacsc-") && has(object.metadata.annotations) &&
        "iacstack.io/composition-uid" in object.metadata.annotations &&
        (!has(object.metadata.ownerReferences) || size(object.metadata.ownerReferences) == 0) &&
        (request.operation == "CREATE" ?
         (object.spec.suspend && !object.spec.lifecycle.destroy) :
         (["uid","name","childID"].all(k, oldObject.metadata.annotations["iacstack.io/composition-"+k] == object.metadata.annotations["iacstack.io/composition-"+k]) &&
          ((!has(request.subResource) || request.subResource == "") || object.spec == oldObject.spec)))))
  - message: Automatic impact checks are controller-owned.
    reason: Forbidden
    expression: >-
      request.resource.resource != "iacstackcheckrequests" ||
      (!request.name.startsWith("impact-") || (variables.manager && request.operation == "CREATE"))
{{- end -}}
