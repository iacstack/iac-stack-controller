---
title: Crie seu próprio workflow
description: Copie um workflow funcional, registre outro alias e reconcilie uma stack separada.
weight: 65
---

Conclua [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) no cluster isolado (ou comece pelo [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}})). Mantenha o cluster em execução. Execute os comandos no diretório do quickstart com `workflow-release.yaml`, `controller-config.yaml` e `stack.yaml`. Mantenha `CHART`, `CHART_VERSION` e `APP_VERSION` definidos como no quickstart. O laboratório cria outra stack sem alterar o state da primeira.

## 1. Crie um WorkflowTemplate

Copie o manifesto funcional com outro nome de template. O laboratório reutiliza a ServiceAccount existente com escopo restrito e o namespace.

```bash
sed 's/name: iacstack-quickstart-direct/name: my-direct/' workflow-release.yaml > my-workflow.yaml
kubectl apply -f my-workflow.yaml
kubectl -n argo-workflows get workflowtemplate my-direct
```

Abra `my-workflow.yaml`. No template direto, o runner é selecionado por step:

```yaml
script:
  image: ghcr.io/iacstack/iacstack-runner-opentofu:v0.1.0-alpha.2
  imagePullPolicy: IfNotPresent
  command: [bash]
  env:
    - name: INTENT
      value: "{{workflow.parameters.intent}}"
    - name: WORKFLOW
      value: "{{workflow.name}}"
    - name: IAC_ENGINE
      value: tofu
```

Esse trecho faz parte do template existente, não é um manifesto independente. Para Terraform, use a imagem correspondente e o valor `terraform` na variável `IAC_ENGINE`. Para imagem própria, use [o guia de runner]({{< relref "/docs/tutorials/custom-runner" >}}). Em um DAG, cada task pode escolher sua imagem.

## 2. Registre um alias adicional

Salve a configuração completa abaixo como `custom-values.yaml`. O Helm substitui listas de valores: mantenha o alias original junto ao novo. Drene tentativas ativas antes de alterar integrações.

```yaml
controller:
  stackNamespace: platform-system
  workers: 4
  leaderElection: true
defaultWorkflow: direct
workflows:
  - name: direct
    namespace: argo-workflows
    templateRef:
      name: iacstack-quickstart-direct
    serviceAccountName: iacstack-quickstart
    contract:
      authorization: false
    parameters:
      input:
        intent: intent
      output:
        resolvedSource: resolved-source
        result: execution-result
  - name: my-direct
    namespace: argo-workflows
    templateRef:
      name: my-direct
    serviceAccountName: iacstack-quickstart
    contract:
      authorization: false
    parameters:
      input:
        intent: intent
      output:
        resolvedSource: resolved-source
        result: execution-result
```


```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values custom-values.yaml --wait --timeout 4m
```

Alias não é nome de imagem nem nome da execução. É o vínculo entre a stack e um template confiável. Os dois aliases desabilitam deliberadamente o handshake de autorização para este laboratório descartável de apply direto. Não reutilize esse modelo de confiança para mutações arbitrárias em produção.

## 3. Selecione o alias e execute

Use outro nome de stack para manter a chave de backend e o alvo separados do quickstart.

```bash
sed -e 's/name: hello-stack/name: custom-stack/' \
    -e 's/name: direct/name: my-direct/' stack.yaml > custom-stack.yaml
kubectl apply -f custom-stack.yaml
kubectl -n platform-system get iacstack custom-stack -w
```

Encerre o watch ao concluir a tentativa e inspecione o resultado:

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=custom-stack
kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}'
kubectl -n platform-system describe iacstack custom-stack
```

Espere a mensagem `Hello from IaCStack` e uma condição de sucesso na stack. Altere `spec.inputs.message` para disparar nova execução. Em caso de falha, inspecione o workflow e os eventos dos Pods. Consulte [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

## 4. Modifique a pipeline

O template direto completo contém validação de fonte, resolução de revisão, configuração de backend, plan, apply e verificação. Preserve essas garantias ao extrair comandos para scripts próprios. Divida em steps ou DAG quando necessário; transporte o plano salvo e workspace necessário como artifacts protegidos ou em PVC apropriado. Use parâmetros de output apenas para sinais pequenos do contrato.

Para adicionar aprovação, use um step suspend e a configuração com autorização descrita na [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}) e no [tutorial de aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}}). Não habilite autorização simplesmente em um template que não publica pedido nem faz claim.

Próximos passos: [construa um runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) e [traga sua pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}). Exclua o cluster somente se o criou para o quickstart Kind; caso contrário siga o guia de lifecycle Helm.
