---
title: Crie seu próprio workflow
description: Construa um WorkflowTemplate do Argo com plan, aprovação e apply.
weight: 65
---

Você vai criar um workflow com três fases: **Plan → Aprovação → Apply**. O **Argo** executa o grafo, o **IaC Stack** envia a intenção e acompanha o contrato e a autorização, e o **runner** implementa a lógica dos passos.

## 1. Monte o WorkflowTemplate

Para acompanhar o exemplo, use um cluster Kind com Argo Workflows e IaC Stack instalados ([guia de instalação]({{< relref "/docs/getting-started/quickstart" >}})). O [template direto do Quickstart](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/quickstart/workflow.yaml) é uma referência para ver o formato básico. Baixe o exemplo manual para uma pasta no seu próprio repositório:

```bash
mkdir -p my-workflows
BASE=https://raw.githubusercontent.com/iacstack/iac-stack-controller/main/website/static/examples/workflow-authoring
for file in workflow.yaml claim-rbac.yaml kustomization.yaml alias.yaml stack.yaml; do
  curl -fSL "$BASE/$file" -o "my-workflows/$file" || exit 1
done
```

Abra o [workflow.yaml]({{< site-asset "examples/workflow-authoring/workflow.yaml" >}}). `apiVersion` e `kind` selecionam a API do Argo; `metadata` dá nome e namespace ao WorkflowTemplate. Na `spec`, `entrypoint: main` referencia o template local `main`, que contém o grafo. Não é um parâmetro nem a branch Git. Em `steps`, grupos rodam em ordem e passos no mesmo grupo podem rodar em paralelo. `arguments` declara entradas; `serviceAccountName` dá identidade aos Pods. Cada `container` escolhe a imagem, o comando e como passa os dados por `args` e `env`. `securityContext` mantém os Pods sem root e dá um grupo comum para gravar no volume.

{{< workflow-authoring-yaml "YAML completo do WorkflowTemplate (com as saídas)" >}}

### Acompanhe a execução no YAML

| Passo no Argo | O que faz e por que existe |
|---|---|
| `prepare` | Lê a `main` dos **scripts** uma vez por execução, registra o SHA em `scripts-revision` e grava um tar no PVC privado `workspace`. O helper de shell confere `scripts-digest` antes de extrair e executar o script de cada etapa; o Apply não consulta o Git de novo. |
| `validate` | Lê a intenção, busca o commit exato do **módulo de IaC** e valida formato e configuração sem abrir o backend. Separar essa checagem evita planejar uma origem inválida. |
| `plan` | Abre o backend da stack, publica `resolved-source` (**contrato**) e salva o plano binário no PVC. `plan-id` é o identificador passado às etapas seguintes. Exporta `plan-exit`: `0` segue para `no-changes`, que chama `report-result` com `NoChanges`; `2` chama `review`. Outros códigos falham, não vão para aprovação. |
| `review` → `mark-waiting` → `approval` | `mark-waiting` publica `execution-state` (**progresso opcional**) para o controller mostrar que está aguardando. `approval` suspende no Argo e recebe a decisão do revisor. Rejeição ou timeout seguem para `rejected`, que chama `report-result` com `Blocked`, sem executar Apply. |
| `authorize` → `apply` | Só `Approve` entra nesse caminho. `authorize` emite `authorization-request` (**contrato com autorização**) para o `plan-id` revisado. `apply` confere a revisão e o identificador, reivindica o grant, aplica o plano salvo e roda outro plan para confirmar que não restam mudanças. Se verificar com sucesso, emite o `execution-result` (**contrato**) com `Verified`. |

O PVC leva **scripts e plano**, não o state permanente: neste lab o state fica no backend Kubernetes, e o Argo remove o PVC ao fim do Workflow. O plano é revisado pelos logs de teste; o exemplo não publica artefatos de revisão. Em outro ambiente, você pode publicar uma evidência privada, sem expor state ou plano binário em parâmetros.

Em outro workflow, o grafo e o runner são escolhas suas; preserve os pontos do contrato abaixo. A URL pública de scripts é ilustrativa e pode mudar sem aviso: aponte `scripts-repository` e `scripts-path` para o repositório da sua organização, com `main` protegida e revisada. A próxima execução lê a revisão nova; um commit não dispara a stack por si só. Veja [WorkflowTemplate](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-templates/), [campos do Argo](https://argo-workflows.readthedocs.io/en/release-3.7/fields/) e [Suspend](https://argo-workflows.readthedocs.io/en/release-3.7/intermediate-inputs/).

```bash
kubectl apply -k my-workflows
```

## 2. Mantenha o contrato e registre o alias

**O mínimo:** receba a intenção e informe a origem resolvida e o resultado. Se o alias exige autorização, peça e reivindique o grant para o plano certo antes de aplicar. As etapas do exemplo não são exigências do controller.

| Campo | Quem usa |
|---|---|
| `intent` | O controller envia operação, origem e inputs da stack ao workflow. |
| `resolved-source` | Se a intenção pede o módulo `infra/s3` em `main`, o runner devolve o commit efetivo do módulo e o vínculo de state usados no plano. Não é o SHA dos scripts. |
| `execution-state` | Andamento opcional informado pelo workflow, como espera por aprovação. Não é o state do Terraform nem o resultado final. |
| `execution-result` | O workflow devolve o resultado funcional, como `Verified`, `NoChanges` ou `Blocked`. |
| `authorization-request` | Com `contract.authorization: true`, o workflow pede a autorização do plano revisado e o runner reivindica o grant antes de aplicar. A aprovação decide **se** aplicar; o grant confirma **qual tentativa** ainda pode aplicar. |

O Argo lê os arquivos declarados em `outputs.parameters.valueFrom.path` e publica no Workflow os que têm `globalName`. Os nomes no Argo são livres; as chaves e o formato do contrato, não. Exemplo: use `output.resolvedSource: source-info` no alias e `globalName: source-info` no Argo. `output.result` mapeia o nome do output, não valores como `Verified`. Com autorização desligada em uma integração confiável, retire o pedido, o mapeamento `output.authorization` e a reivindicação do grant; mantenha os três sinais mínimos. Veja o [contrato completo]({{< relref "/docs/reference/execution-contract" >}}).

O runner do exemplo já inclui a [CLI de execução `iacstack`]({{< relref "/docs/reference/execution-cli" >}}). Os scripts usam o binário para preparar as respostas do contrato. Por exemplo, a etapa `report-result` chama `iacstack result --outcome NoChanges --reason NoChanges`: a CLI escreve a resposta em `/tmp/execution-result`, e o Argo a publica para o controller ler.

Para registrar o alias, atualize a configuração de inicialização do controller. Com as execuções em andamento concluídas, copie a configuração atual:

```bash
NS=platform-system
DEPLOY=iacstack-controller
PREVIOUS_CM="$(kubectl -n "$NS" get deploy "$DEPLOY" \
  -o jsonpath='{.spec.template.spec.volumes[?(@.name=="controller-config")].configMap.name}')"
kubectl -n "$NS" get cm "$PREVIOUS_CM" \
  -o jsonpath='{.data.controller-config\.yaml}' > my-workflows/controller-config.yaml
```

Acrescente o item de `my-workflows/alias.yaml` **dentro de `workflows:`**, mantendo o default e os aliases anteriores. Por convenção, use o mesmo nome para o alias e para o `WorkflowTemplate`. Monte um ConfigMap separado para o registry, sem editar o ConfigMap gerado pelo Helm:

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
