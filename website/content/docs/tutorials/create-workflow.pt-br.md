---
title: Crie seu próprio workflow
description: Conecte um WorkflowTemplate do Argo a uma IaCStack.
weight: 65
---

Este guia avançado usa um alias estático para ligar a stack a um WorkflowTemplate do Argo. Veja [Como funciona]({{< relref "/docs/how-it-works" >}}) e a alternativa de [perfil por namespace]({{< relref "/docs/getting-started/helm" >}}) da candidata v0.8.

## 1. Clone um WorkflowTemplate que já funciona

O exemplo requer um cluster isolado com o controller, Argo Workflows e o Direct legado de `website/static/examples/quickstart` já instalados. O Quickstart Manual usa outro template. Mantenha o diretório do exemplo e as variáveis do chart. Confirme o contexto selecionado e adapte nomes e namespaces se sua instalação for diferente. Salve uma cópia do template instalado, sem alterar o original:

```bash
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct -o yaml > my-workflow.yaml
```

Abra `my-workflow.yaml` no editor. Em `metadata`, deixe só `name: my-direct` e `namespace: argo-workflows`. Apague o bloco `status`, se existir. Mantenha o `spec` completo: ali ficam o runner da versão que você instalou, a ServiceAccount e o script. O trecho a seguir é só para orientar a leitura, não para substituir o arquivo.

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
        image: ghcr.io/iacstack/iacstack-runner-opentofu:v0.5.0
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
          - name: execution-binding
            globalName: execution-binding
            valueFrom: {path: /tmp/resolved-source, default: ""}
          - name: execution-result
            globalName: execution-result
            valueFrom: {path: /tmp/execution-result, default: ""}
```

**Você decide:** nomes do template e das etapas, ordem, imagem do runner e comandos. **Preserve o contrato:** aceite o parâmetro mapeado de `intent`. O runner usa `iacstack intent read` e publica os outputs mapeados de `execution-binding` e `execution-result`. Se renomear esses parâmetros, ajuste o workflow e o mapeamento do alias. Consulte o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) antes de habilitar a autorização ou trocar a implementação do runner.

Valide o YAML com o cluster. Se não houver erro, aplique o arquivo e confira o nome do template:

```bash
kubectl apply --dry-run=server -f my-workflow.yaml
```

```bash
kubectl apply -f my-workflow.yaml
kubectl -n argo-workflows get workflowtemplate my-direct
```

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
      output: {executionBinding: execution-binding, executionResult: execution-result}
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

**Veja o resultado que o workflow devolveu.** Primeiro obtenha o nome da execução na stack:

```bash
WORKFLOW=$(kubectl -n platform-system get iacstack custom-stack -o jsonpath='{.status.execution.workflow}')
```

Depois veja os outputs do Argo. O resultado aparece em `execution-result`; o controller o lê e atualiza o status da stack.

```bash
kubectl -n argo-workflows get workflow "$WORKFLOW" -o jsonpath='{.status.outputs.parameters}'
```

Depois da reconciliação, confira o ConfigMap: `kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}'`. O valor esperado é `Hello from custom workflow`. Guarde `my-workflow.yaml` se quiser [testar um runner próprio]({{< relref "/docs/tutorials/custom-runner" >}}) depois.
