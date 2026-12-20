---
title: Crie seu próprio workflow
description: Construa um WorkflowTemplate do Argo com plan, aprovação e apply.
weight: 65
---

Você vai criar um workflow com três fases: **Plan → Aprovação → Apply**. O **Argo** executa o grafo, o **IaC Stack** envia a intenção e acompanha o contrato e a autorização, e o **runner** implementa a lógica dos passos.

## 1. Monte o WorkflowTemplate

Para acompanhar o exemplo, use um cluster Kind com Argo Workflows e IaC Stack instalados ([guia de instalação]({{< relref "/docs/getting-started/quickstart" >}})). O [template direto do Quickstart](https://github.com/iacstack/iac-stack-controller/blob/v0.2.0/website/static/examples/quickstart/workflow.yaml) é uma referência para ver o formato básico. Baixe o exemplo manual para uma pasta no seu próprio repositório:

```bash
mkdir -p my-workflows
BASE=https://iacstack.io/examples/workflow-authoring
for file in workflow.yaml claim-rbac.yaml kustomization.yaml alias.yaml stack.yaml; do
  curl -fSL "$BASE/$file" -o "my-workflows/$file" || exit 1
done
```

Abra o [workflow.yaml]({{< site-asset "examples/workflow-authoring/workflow.yaml" >}}). No cabeçalho, `apiVersion` e `kind` identificam um WorkflowTemplate do Argo, e `metadata` dá nome e namespace. Na `spec`, procure:

```yaml
spec:
  entrypoint: main
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
  templates:
    - name: main
      steps: # the example defines the graph here
```

`entrypoint: main` diz ao Argo para começar no template local chamado `main`, que contém o grafo. **Não é um parâmetro** nem é o nome da branch Git: você pode renomear o template se atualizar o `entrypoint`. `arguments` declara parâmetros de entrada e `serviceAccountName` é a identidade dos Pods. Dentro de cada template, `container.image`, `command`, `args` e `env` definem o runner e como invocá-lo.

O passo auxiliar `prepare` lê a branch `main` **uma vez por execução**, grava o SHA e guarda só o diretório de scripts no volume privado do Workflow. Plan e Apply conferem o digest e usam aquela mesma cópia, mesmo se `main` mudar durante a aprovação. Uma nova execução pega a nova revisão; o commit sozinho não dispara o workflow. A URL pública do IaC Stack é **só ilustrativa e pode mudar sem aviso**. Copie os scripts para o repositório da sua organização e configure `scripts-repository` e `scripts-path` no template. Use uma `main` protegida, com revisão. Para o lab, a referência pública permite repetir o exemplo sem credenciais.

O Plan resolve o módulo, salva o plano e, sem mudanças, retorna `NoChanges`. Quando há mudança, o Argo pausa em `approval`; só `Approve` leva à autorização técnica e ao apply do plano salvo. Você pode mudar passos, condições, runner, variáveis e artefatos, usar `steps` ou DAG, ou guardar os scripts na imagem, num ConfigMap ou num volume. O desenho não é imposto pelo controller. Veja [WorkflowTemplate](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-templates/), [campos do Argo](https://argo-workflows.readthedocs.io/en/release-3.7/fields/) e [aprovação com Suspend](https://argo-workflows.readthedocs.io/en/release-3.7/intermediate-inputs/).

```bash
kubectl apply -k my-workflows
```

## 2. Mantenha o contrato e registre o alias

| Campo | Quem usa |
|---|---|
| `intent` | O controller envia operação, origem e inputs da stack ao workflow. |
| `resolved-source` | Se a intenção pede o módulo `infra/s3` em `main`, o runner devolve o commit efetivo do módulo e o vínculo de state usados no plano. Não é o SHA dos scripts. |
| `execution-result` | O workflow devolve o resultado funcional, como `Verified`, `NoChanges` ou `Blocked`. |
| `authorization-request` | Com `contract.authorization: true`, o workflow pede a autorização do plano revisado e o runner reivindica o grant antes de aplicar. A aprovação decide **se** aplicar; o grant confirma **qual tentativa** ainda pode aplicar. |

O Argo lê os arquivos declarados em `outputs.parameters.valueFrom.path` e publica no Workflow os que têm `globalName`. Os nomes no Argo são livres; as chaves e o formato do contrato, não. Exemplo: use `output.resolvedSource: source-info` no alias e `globalName: source-info` no Argo. `output.result` mapeia o nome do output, não valores como `Verified`. Com autorização desligada em uma integração confiável, retire pedido e reivindicação do grant, não os outros três sinais. Veja o [contrato completo]({{< relref "/docs/reference/execution-contract" >}}).

**Editar um template existente não exige Helm upgrade ou restart.** Para criar um novo alias, o time de plataforma atualiza o registry do controller. Na v0.2.0, ele é lido na inicialização; não há hot reload. No Kind, com execuções antigas concluídas, copie a configuração efetiva:

```bash
NS=platform-system
DEPLOY=iacstack-controller
PREVIOUS_CM="$(kubectl -n "$NS" get deploy "$DEPLOY" \
  -o jsonpath='{.spec.template.spec.volumes[?(@.name=="controller-config")].configMap.name}')"
kubectl -n "$NS" get cm "$PREVIOUS_CM" \
  -o jsonpath='{.data.controller-config\.yaml}' > my-workflows/controller-config.yaml
```

Acrescente o item de `my-workflows/alias.yaml` **dentro de `workflows:`**, mantendo o default e os aliases anteriores. Por convenção, use o mesmo nome para o alias e para o `WorkflowTemplate`. Eles podem ser diferentes; a convenção só facilita encontrar o template. Monte um ConfigMap separado para o registry, sem editar o ConfigMap gerado pelo Helm:

```bash
REGISTRY_CM=iacstack-workflow-registry
kubectl -n "$NS" create configmap "$REGISTRY_CM" \
  --from-file=controller-config.yaml=my-workflows/controller-config.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" patch deploy "$DEPLOY" --type=strategic \
  -p "{\"spec\":{\"template\":{\"spec\":{\"volumes\":[{\"name\":\"controller-config\",\"configMap\":{\"name\":\"$REGISTRY_CM\"}}]}}}}"
kubectl -n "$NS" rollout status "deployment/$DEPLOY" --timeout=120s
```

Em GitOps, mantenha o ConfigMap e o patch do volume juntos; num update de conteúdo sob o mesmo nome, faça rollout explícito se sua composição não o disparar. Para reverter o patch no lab, use `$PREVIOUS_CM` como nome do ConfigMap de origem.

**RBAC:** o runner do exemplo reutiliza a ServiceAccount do Quickstart: `workflowtaskresults` no Argo e ConfigMaps, Secrets e Leases para alvo/state no namespace do lab. `claim-rbac.yaml` acrescenta `get` na stack e `patch` no status **só de `compose-my-manual`** para reivindicar o grant. O controller e o revisor têm identidades distintas; não delegue ao runner a aprovação do próprio workflow.

## 3. Envie, aprove e confira

O [stack.yaml]({{< site-asset "examples/workflow-authoring/stack.yaml" >}}) aponta para o módulo em `sourceRef`, passa `inputs.message` e seleciona o alias em `workflowRef.name`.

```bash
kubectl apply -f my-workflows/stack.yaml
kubectl -n platform-system get iacstack compose-my-manual
```

Quando o status trouxer o nome do Workflow, abra-o no Argo e confira o plano. Os logs deste lab contêm dados de teste; para mudanças reais, use evidência privada.

```bash
WF="$(kubectl -n platform-system get iacstack compose-my-manual \
  -o jsonpath='{.status.execution.workflow}')"
argo -n argo-workflows get "$WF"
argo -n argo-workflows logs "$WF"
```

No nó suspenso `approval`, informe `Approve` e retome aquele nó. `Reject` bloqueia a mudança. Ao final, a stack fica `Ready` com motivo `Verified`; no Argo, confira o output do workflow e o SHA dos scripts:

```bash
kubectl -n argo-workflows get workflow "$WF" -o jsonpath='{.status.outputs.parameters}'
kubectl -n iacstack-quickstart get configmap compose-my-manual -o jsonpath='{.data.message}'
```

O ConfigMap deve conter `Hello from my approved workflow`.
