---
title: API da IaCStack
weight: 10
---

## O que consultar na v0.9.2

| Pergunta | Recurso e campo |
| --- | --- |
| O que está acontecendo com a Stack? | `IaCStack.status.summary`: leia `status`, `owner` e `nextAction` juntos. |
| A aprovação chegou ao workflow? | Compare `approval` (decisão) com `delivery` (entrega). `authorization` e `effect` mostram etapas diferentes. |
| Qual filha precisa de atenção? | Na `IaCStackComposition`, leia `status.phase`, `status.children`, `status.counts` e `status.nextAction`. |
| Quais consumidoras foram afetadas? | Compare `status.outputContractV2` da produtora com `status.dependencyImpactV2` da consumidora. [Veja um exemplo]({{< relref "/docs/platform-090/impact" >}}). |

O resumo serve para leitura. Campos ausentes ou desatualizados não comprovam sucesso. [Leia os status da v0.9.2]({{< relref "/docs/reference/operator-cli#operational-status" >}}).

A [Composition]({{< relref "/docs/getting-started/composition-kind" >}}) usa um [CRD opcional v1beta1](https://github.com/iacstack/iac-stack-controller/blob/v0.9.2/charts/iacstack-controller/optional/iacstackcomposition.yaml), além dos sete recursos básicos. Só habilite esse recurso com catálogo e admissão configurados.

## Manifestos beta na v0.9.2 {#beta}

Instale a [CLI v0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Valide a Stack localmente antes de escolher o cluster. Para aplicar, use o Controller e as CRDs da mesma versão e o workflow correspondente. Mantenha os arquivos alpha nos laboratórios da 0.8.5.

Substitua os valores de exemplo de conta, região, armazenamento e revisão antes de aplicar. A validação local não verifica acesso nem executa um plano.

[NGINX]({{< site-asset "examples/beta/terraform-nginx/stack.yaml" >}}) · [HTTP Echo]({{< site-asset "examples/beta/terraform-http-echo/stack.yaml" >}}) · [Ansible]({{< site-asset "examples/beta/ansible-kind/stack.yaml" >}}) · [EKS S3]({{< site-asset "examples/beta/terraform-eks/stack.yaml" >}}) · [EKS SQS]({{< site-asset "examples/beta/terraform-eks/queue-stack.yaml" >}}) · [Tekton PVC]({{< site-asset "examples/beta/tekton-lab/pvc-stack.yaml" >}}) · [Tekton S3]({{< site-asset "examples/beta/tekton-lab/s3-stack.yaml" >}}) · [Day 2]({{< site-asset "examples/beta/day2-ondemand/stack.yaml" >}})

```bash
curl -fsSL {{% site-asset "examples/beta/terraform-nginx/stack.yaml" "absolute" %}} -o stack.yaml
kubectl iacstack contract validate stack.yaml
```

## Sete recursos por namespace

Os sete recursos básicos e Composition opcional usam `iacstack.io/v1beta1` por padrão. Só beta armazena novas gravações. A API `v1alpha1` continua disponível para compatibilidade. Separe as permissões por recurso e namespace.

| Recurso | Quando usar |
| --- | --- |
| `IaCStack` | Declara intenção persistente, referência de workflow e ciclo de vida. Consulte observações e condições em status. |
| `IaCStackReconcileRequest` | Pede reconciliação no modo contínuo. O mesmo objeto agrupa avanços de `spec.sequence` e se vincula a `spec.stackUID`. |
| `IaCStackRunRequest` | Registra uma operação imutável em `Continuous` ou `OnDemand`, com referência da stack e `runtimeOverrides` validados. Consulte o status do pedido. |
| `IaCStackApproval` | Registra uma decisão para os UIDs da stack e da execução, o nó e o plano exatos. Inclua `reviewDigest` quando a integração exigir. |
| `IaCStackClaim` | O runner confiável solicita autorização técnica vinculada à concessão vigente. Reserve essa permissão à integração. |
| `IaCStackRetryRequest` | Pede nova tentativa de uma falha elegível. O pedido imutável preserva origem, snapshot, identidade da stack e execução anterior. O RunRequest terminal permanece encerrado. |
| `IaCStackCheckRequest` | Fixa revisão e integração para uma checagem somente leitura. Consulte o recibo. Alvo desatualizado ou integração incompatível impedem a checagem, sem iniciar Apply. |

## Campos dos sete CRDs {#fields}

Abra o recurso para consultar caminhos, tipos, valores aceitos e limites. A tabela vem dos schemas v1beta1 da 0.9.2. **Obrigatório** vale dentro do objeto pai, quando presente. `[]` indica um elemento e `[key]` uma chave de mapa. Campos de `status` são observações. Expanda **CEL** para ver as regras de validação entre campos. Em JSON aberto, o controller e o workflow aplicam outras regras. Por exemplo, `spec.inputs` rejeita valores nulos.

Declare a intenção em `IaCStack`. Para aprovar, retentar ou checar, prefira o plugin, que preenche as identidades da tentativa. Reserve `IaCStackClaim` ao runner. A API de execução entre o runner e o motor tem [outro formato]({{< relref "/docs/reference/execution-contract" >}}).

{{< api-fields >}}

### Selecione um workflow

No [Quickstart Kind]({{< relref "/docs/getting-started/quickstart" >}}), `spec.workflowRef.name: terraform-manual` seleciona o alias registrado no Helm. Os valores do motor apontam para um WorkflowTemplate em `argo` ou uma Pipeline em `tekton`. A intenção permanece em `iacstack-quickstart`.

1. Um alias estático correspondente em `workflows` tem precedência. Omitir `workflowRef` exige um padrão estático.
2. Caso contrário, um nome explícito usa o perfil `nativeWorkflows` do namespace da stack. A busca nativa é opcional. Não há CRD de registro nem busca entre namespaces.
3. A resolução nativa compara o template atual com o cache e registra UID e digest do template e UID da conta do runner para a tentativa. Uma definição ausente ou desatualizada bloqueia novo início. Restrinja a autoria de templates via RBAC. Use políticas externas de admissão para limitar nomes, imagens, valores de entrada e repositórios permitidos.

A falha de um alias estático bloqueia a resolução. O nome da stack não autoriza publicar código nem escolher a identidade de execução. Os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) são declarados na Pipeline de confiança. Um input ou override não pode selecionar esses papéis.

### Drift periódico e retenção

Em `spec.reconciliation`, escolha `driftCheckInterval` ou `driftCheckSchedule` com cron de cinco campos e fuso IANA. Use `Continuous` para agendar. `OnDemand` rejeita agendas e `driftCheckMode`.

| `driftCheckMode` | Ao vencer a agenda |
| --- | --- |
| `Reconcile` (padrão) | Executa o fluxo de drift com governança. A janela limita o início da remediação periódica. Continuam valendo as regras de aprovação e claim técnico. |
| `ReadOnly` | Solicita uma checagem isolada por `IaCStackCheckRequest`. Exige base verificada e `status.capabilities.check: true`. Integração incompatível bloqueia com `UnsupportedIntegration`. Não há Apply nem fallback. |

`ReadOnly` afeta apenas o agendamento. Criação, mudanças na infraestrutura declarada e reconciliação explícita mantêm seus comportamentos. `status.check` traz a observação da checagem. `status.lastScheduledCheckTime` controla a cadência, inclusive em ocorrências recusadas. Esse horário não comprova sucesso. `status.capabilities.check: false` pode coexistir com um workflow `DriftCheck` normal.

`Retain` preserva a infraestrutura ao excluir a stack. O histórico depende dos objetos mantidos pelo motor para aquele UID da stack. Logs e artefatos têm permissões e prazos próprios. Preserve as evidências necessárias em local privado antes da limpeza.

### Dependências

Com `spec.dependsOn[].checkOnOutputChange: true` a stack solicita checagem quando muda a evidência verificada e comparável de outputs daquela dependência direta. O primeiro digest estabelece a referência. A consulta de impacto lista descendentes potenciais visíveis no namespace. O grafo sozinho não comprova alteração.

### Outputs públicos e metadados de execução

A stack produtora pode declarar `spec.outputs: [vpc_id]`. Após a confirmação da execução base, confira `status.outputPublication.state` antes de usar `status.outputs.vpc_id`. Uma nova referência exige publicação `Fresh` e produtora em `Ready`, sem suspensão. Um valor `Stale` ainda pode aparecer no status. A confirmação do destroy remove a publicação.

Para consumir o valor, use uma integração `ControllerClaimV1` e inclua a produtora em `spec.dependsOn` no mesmo namespace. O exemplo fornece o valor JSON original ao input `network_id` da consumidora.

```yaml
spec:
  dependsOn:
    - name: network
  inputRefs:
    network_id:
      stack: network
      output: vpc_id
```

Deixe `network_id` fora de `spec.inputs` e `spec.allowedOverrides`. A mudança de um output, por si só, não inicia um Apply. Reconcilie a consumidora para usar o novo valor. O destroy usa os últimos valores aplicados com sucesso.

Use `spec.executionData` para selecionar variáveis de ambiente públicas que o runner pode coletar. Consulte os valores e sua origem em `status.executionData` e `status.executionDataPublication`. Esses campos não influenciam os inputs nem a autorização. Mantenha segredos fora das duas coletas. Veja as [opções do runner e os limites]({{< relref "/docs/reference/execution-contract" >}}).

### Como interpretar o resultado

Compare `metadata.generation` com `status.observedGeneration`. Em `kubectl iacstack status -o json`, leia `execution` e `capabilities` na raiz. No recurso Kubernetes, ambos ficam sob `status`. A CLI apresenta uma seleção dos campos do recurso.

- `execution.workflowUID` identifica a tentativa nativa observada. `closure` pode ser `Active`, `Confirmed` ou `Unknown`. Um pedido bloqueado pode ter encerramento comprovado. Uma execução desaparecida ou um resultado incerto não comprovam encerramento.
- `execution.retryEligible` pode ser verdadeiro, falso ou ausente. Consulte `execution.retryBlockedReason` quando disponível. Confira o UID antes de pedir retry. O RBAC e as precondições atuais continuam valendo.
- `execution.nextAllowedWindow` indica em UTC e RFC 3339 a próxima abertura calculável para remediação periódica. A ausência do campo não permite inferir uma data. Uma negação prevalece. Pedidos explícitos seguem a própria governança.
- `capabilities` descreve o registro observado. Um valor ausente é diferente de falso. A configuração não comprova disponibilidade nem autoriza uma operação.

Comece pelas consultas de leitura.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
kubectl get iacstackcheckrequests,iacstackretryrequests -n team
```

Escolha o pedido que se aplica ao caso. Cada comando cria um recurso. A checagem exige uma integração compatível somente leitura. Para retry, use o UID exato da tentativa com falha e encerramento confirmado.

```sh
kubectl iacstack check consumer --name inspect-42 -n team -o json
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

## Da primeira stack ao resultado

Após a aprovação no Kind, confira a identidade, o resultado e o encerramento da tentativa.

```bash
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o yaml
kubectl explain iacstack.spec.reconciliation
```

## Declarar a stack

Use `apiVersion: iacstack.io/v1beta1` e `kind: IaCStack`. O workflow mapeia os inputs para variáveis do módulo. Os aliases estáticos dos exemplos abaixo precisam existir na sua instalação.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: app-compute
spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: direct
  inputs:
    instance_type: t3.medium
    instance_count: 3
```

## Campos da spec

| Campo | Função |
| --- | --- |
| `sourceRef.repository`, `path` e `version` | Selecionar repositório, caminho e revisão. O workflow resolve e fixa a revisão efetiva. |
| `workflowRef.name` | Selecionar um alias estático ou nome nativo no perfil permitido. Omitir o campo exige padrão estático. |
| `inputs` | Objeto JSON com dados definidos pelo workflow. Omitido, resulta em `{}` no envelope. |
| `inputRefs` | Mapeia uma chave de entrada para `stack` e `output` de uma dependência declarada. |
| `outputs` | Nomes de saídas públicas que o workflow pode coletar na execução base. |
| `executionData` | Nomes de variáveis públicas que o runner pode coletar como metadados. |
| `allowedOverrides` | Restringe substituições de inputs por RunRequest. Use `enum` ou `pattern`. |
| `dependsOn` | Declarar stacks pré-requisito no mesmo namespace. |
| `suspend` | Pausar o agendamento de novas tentativas. |
| `reconciliation` | Definir intervalo de drift e política de novas tentativas. |
| `lifecycle` | Solicitar destroy explícito ou escolher retenção ou destruição na exclusão da stack. |

## Exemplo com intenção de plataforma

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: eks-production

spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/eks
    version: v1.0.0

  workflowRef:
    name: governed

  inputs:
    entity: br
    environment: prod
    region: us-east-1

  dependsOn:
    - name: network-production

  suspend: false

  reconciliation:
    driftCheckInterval: 24h
    retryPolicy:
      strategy: ExponentialBackoff
      interval: 30s
      maxInterval: 10m
      maxRetries: 3

  lifecycle:
    destroy: false
    deletionPolicy: Retain
```

O workflow pode usar `entity`, `environment` e `region` para resolver configuração, alvo e backend. O controller encaminha os valores e o workflow define como validá-los e convertê-los.

## Mapeamento dos inputs

O controller entrega o objeto efetivo em `intent.inputs`. O workflow pode consultar uma configuração por ambiente ou passar as variáveis ao módulo. O exemplo Terraform com PVC grava o objeto em um arquivo JSON de variáveis. O exemplo S3 retira `state_bucket` antes de passá-lo ao módulo. O playbook do Kind recebe `inputs.message` como uma variável do Ansible.

## Inputs JSON nativos {#json-inputs}

Para instalações novas, use `iacstack.io/v1beta1`. Informe um objeto JSON em `spec.inputs`. O workflow recebe o objeto efetivo em `intent.inputs`. Se omitir `inputs`, o workflow recebe `{}`. Este trecho exige um workflow que aceite os cinco nomes.

```yaml
spec:
  inputs:
    replicas: 2
    enabled: true
    zones: [east, west]
    sizing: {cpu: 0.5, memory: 512}
    code: "001"
```

- Use até 32 nomes no primeiro nível, oito níveis de profundidade e 256 caracteres Unicode por valor textual. O valor de cada nome no primeiro nível conta como nível 1. O objeto JSON canônico deve caber em 32 KiB. Nenhum nível aceita `null`. Mapas compostos apenas por strings mantêm a compatibilidade com o limite antigo de 64 KiB para a solicitação completa, inclusive quando o escape JSON aumenta o tamanho.
- Antes da reserva, o controller verifica se a solicitação JSON completa cabe em 65.536 bytes, incluindo identidade, vínculo da solicitação individual, `binding` e `pinnedReference` quando presentes. Com `RequestTooLarge`, reduza os dados e corrija a spec. Nenhuma sequência nova é consumida. Um `IaCStackRunRequest` rejeitado permanece terminal (`NotStarted`). Envie outro pedido com nome novo e geração atual.
- Use inteiros de −9007199254740991 a 9007199254740991 e frações finitas em binary64 no mesmo intervalo. Use zero positivo e evite `-0.0`. `1` e `1.0` são equivalentes. `"1"` continua sendo texto. Use aspas em identificadores e valores decimais que exigem precisão exata.
- A ordem dos elementos de uma lista importa. A ordem das chaves de um objeto é indiferente. O controller preserva texto que contenha JSON sem decodificá-lo.
- Valide nomes, tipos e regras de negócio no workflow de confiança. Mantenha credenciais fora dos inputs, overrides e snapshots. Leitores desses recursos podem ver o conteúdo.

[Variáveis no runner]({{< relref "/docs/reference/execution-contract#json-files" >}}) · [Credenciais]({{< relref "/docs/tutorials/evaluating-adoption#runner-credentials" >}}) · [Upgrade e rollback]({{< relref "/docs/operations/helm-lifecycle" >}})

`deletionPolicy: Retain` preserva a infraestrutura quando a stack é removida. `Destroy` solicita teardown ao excluir o recurso. `lifecycle.destroy: true` solicita destruição explícita mantendo a declaração até a conclusão. Os controles de governança continuam no workflow.

[Operação]({{< relref "/docs/operations" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}})

### Namespace e reconciliação

`dependsOn` aponta para stacks no mesmo namespace. O controller pode observá-las no cluster, e a integração escolhe o namespace de execução. Namespaces não isolam o backend nem os recursos da nuvem. Para drift, use um intervalo **ou** uma expressão cron com fuso IANA separado. Sistemas externos podem pedir uma reconciliação com governança pela API `IaCStackReconcileRequest`; não há integração nativa com eventos. [Veja RBAC e exemplos de gatilho](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

## OnDemand e inputs temporários

`reconciliation.mode: OnDemand` registra a operação sem execução automática na criação/edição/drift; ausente/Continuous mantém o comportamento acima. Use `lifecycle.deletionPolicy: Retain`, sem agendamento de drift ou destroy. `allowedOverrides` permite substituir o valor completo de um nome já declarado, mantendo o tipo. Valores que não são strings exigem `enum` exato. Valor válido não autoriza o alvo. Consulte a [referência de pedidos individuais]({{< relref "/docs/reference/run-requests" >}}) ou comece por [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}).

### Execução e drift são independentes

A partir da 0.8.5, a apresentação humana de `kubectl iacstack status` e
`kubectl iacstack list` mostra execução e drift separadamente. Durante a
aprovação de uma correção, a stack pode reportar:

```text
EXECUTION            Awaiting approval
DRIFT                Outstanding
```

Após reconciliação bem-sucedida e observação corrente confirmada:

```text
EXECUTION            Ready
DRIFT                InSync
```

O controller continua mantendo uma única condição corrente verdadeira.
`DriftDetected=False` histórico significa apenas que essa não é mais a
condição corrente, e não que o desvio foi corrigido. `Outstanding` indica
evidência de drift pendente, incluindo `driftPending: true`. `InSync`
exige evidência corrente confirmada, vinculada à identidade, sem
reconciliação ativa; um indicador ausente ou falso não basta. Evidência
ausente, desatualizada, não vinculada ou incerta resulta em `Unknown`.
A saída JSON e os filtros de estado existentes permanecem inalterados.
