---
title: Crie seu próprio workflow
description: Conecte um WorkflowTemplate do Argo a uma IaCStack.
weight: 65
---

A IaCStack escolhe um alias. O alias aponta para um WorkflowTemplate do Argo, que inicia o pod do runner. Veja [Como funciona]({{< relref "/docs/how-it-works" >}}) para acompanhar o caminho completo.

## 1. Clone um WorkflowTemplate que já funciona

Depois do [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}), continue no mesmo diretório `quickstart` e no mesmo terminal. Com `jq` instalado, crie uma cópia separada que usa o mesmo runner publicado:

```bash
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct -o json |
  jq '{apiVersion, kind, metadata: {name: "my-direct", namespace: .metadata.namespace}, spec}' |
  kubectl create --dry-run=client -f - -o yaml > my-workflow.yaml
kubectl apply --dry-run=server -f my-workflow.yaml && kubectl apply -f my-workflow.yaml
```

Abra `my-workflow.yaml`. O trecho abaixo mostra os campos que ligam as peças. Ele não substitui o clone completo.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: my-direct
  namespace: argo-workflows
spec:
  entrypoint: direct
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
  templates:
    - name: direct
      volumes:
        - name: lab-scripts
          configMap:
            name: iacstack-lab-direct-script
      container:
        image: ghcr.io/iacstack/iacstack-runner-opentofu:v0.1.0-alpha.2
        command: [bash]
        args: ["/lab/scripts/validate-plan-apply.sh"]
        env:
          - {name: INTENT, value: "{{workflow.parameters.intent}}"}
          - {name: WORKFLOW, value: "{{workflow.name}}"}
          - {name: IAC_ENGINE, value: tofu}
        volumeMounts:
          - {name: lab-scripts, mountPath: /lab/scripts, readOnly: true}
      outputs:
        parameters:
          - name: resolved-source
            globalName: resolved-source
            valueFrom: {path: /tmp/resolved-source, default: ""}
          - name: execution-result
            globalName: execution-result
            valueFrom: {path: /tmp/execution-result, default: ""}
```

**Você decide:** nomes do template e das etapas, ordem, imagem do runner e comandos. **Preserve o contrato:** aceite o parâmetro mapeado de `intent`. O runner usa `iacstack intent read` e publica os outputs mapeados de `resolved-source` e `execution-result`. Se renomear esses parâmetros, ajuste o workflow e o mapeamento do alias. Consulte o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) antes de habilitar a autorização ou trocar a implementação do runner.

## 2. Registre o alias

Rode `helm get values iacstack-controller -n platform-system -o yaml > custom-values.yaml`. Acrescente o item abaixo à lista `workflows` existente, sem remover os outros aliases. Aplique quando não houver tentativas em execução.

```yaml
  - name: my-direct
    namespace: argo-workflows
    templateRef: {name: my-direct}
    serviceAccountName: iacstack-quickstart
    contract: {authorization: false}
    parameters:
      input: {intent: intent}
      output: {resolvedSource: resolved-source, result: execution-result}
```

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  -n platform-system -f custom-values.yaml --wait
```

A autorização fica desabilitada apenas neste exemplo isolado de apply direto. Mantenha a ServiceAccount restrita ao lab.

## 3. Use o alias na IaCStack

Salve o manifesto abaixo como `custom-stack.yaml` para ter um ConfigMap e um state separados. No manifesto, `spec.workflowRef.name` seleciona `my-direct`, `sourceRef` continua apontando para o módulo de IaC e `spec.inputs.message` carrega o novo valor.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: custom-stack
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: main
  workflowRef:
    name: my-direct
  inputs:
    message: Hello from custom workflow
  lifecycle:
    deletionPolicy: Retain
```

```bash
kubectl apply -f custom-stack.yaml
kubectl -n platform-system get iacstack custom-stack -w
```

Depois da reconciliação, confira o ConfigMap: `kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}'`. O valor esperado é `Hello from custom workflow`. Guarde `my-workflow.yaml` se quiser [testar um runner próprio]({{< relref "/docs/tutorials/custom-runner" >}}) depois.
