---
title: API da IaCStack
weight: 10
---

## Sete recursos por namespace na candidata v0.6.0

Todos usam `iacstack.io/v1alpha1`. Aplique os CRDs correspondentes antes de atualizar o controller. Conceda somente os verbos e namespaces necessários para cada tipo de recurso.

| Recurso | Quando usar |
| --- | --- |
| `IaCStack` | Declara intenção persistente, alias e ciclo de vida. Consulte observações e condições em status. |
| `IaCStackReconcileRequest` | Pede reconciliação no modo contínuo. O mesmo objeto agrupa avanços de `spec.sequence` e se vincula a `spec.stackUID`. |
| `IaCStackRunRequest` | Registra uma operação OnDemand individual imutável, com referência da stack e `runtimeOverrides` validados. Consulte o status do pedido. |
| `IaCStackApproval` | Registra uma decisão para os UIDs da stack e da execução, o nó e o plano exatos. Inclua `reviewDigest` quando a integração exigir. |
| `IaCStackClaim` | O runner confiável solicita autorização técnica vinculada à concessão vigente. Reserve essa permissão à integração. |
| `IaCStackRetryRequest` | Pede nova tentativa de uma falha elegível. O pedido imutável preserva origem, snapshot, identidade da stack e execução anterior. O RunRequest terminal permanece encerrado. |
| `IaCStackCheckRequest` | Fixa revisão e integração para uma checagem somente leitura. Consulte o recibo. Alvo desatualizado ou integração incompatível impedem a checagem, sem iniciar Apply. |

`spec.workflowRef.name` seleciona um alias registrado. Argo é o padrão. Tekton é experimental. Com `spec.dependsOn[].checkOnOutputChange: true` a stack solicita checagem quando muda a evidência verificada e comparável de outputs daquela dependência direta. O primeiro digest estabelece a referência. A consulta de impacto lista descendentes potenciais visíveis no namespace. O grafo sozinho não comprova alteração.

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

No [exemplo de instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}), a stack `hello-stack` escolhe `spec.workflowRef.name: direct`. O [registro do exemplo](https://github.com/iacstack/iac-stack-controller/blob/main/website/static/examples/quickstart/controller-config.yaml) liga `direct` ao `WorkflowTemplate/iacstack-quickstart-direct`. Na sua instalação, `governed` também só funciona se estiver registrado; o template escolhido é que define as políticas e aprovações.


```bash
kubectl iacstack status hello-stack -n platform-system
kubectl get iacstack hello-stack -n platform-system -o yaml
```

Na CLI, espere `STATE ready` e `REASON Verified`. O segundo comando mostra o recurso bruto do Kubernetes. Exemplo abreviado da seção `status` após a primeira execução:

```yaml
status:
  observedGeneration: 1
  execution:
    workflowRef: direct
    phase: Succeeded
  conditions:
    - type: Ready
      status: "True"
      reason: Verified
```

Confira se `observedGeneration` acompanha `metadata.generation`. Em caso de falha, procure a condição verdadeira, como `Failed` com motivo `ExecutionFailed`. Quando presente, `driftPending: true` indica drift reportado e ainda não confirmado como reconciliado; campo ausente significa desconhecido, não “sem drift”. [Consultar status e interpretar falhas]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).

## Declarar a stack

Use `apiVersion: iacstack.io/v1alpha1` e `kind: IaCStack`. No exemplo, o workflow mapeia os inputs diretamente para variáveis do módulo.

```yaml
apiVersion: iacstack.io/v1alpha1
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
    instance_count: "3"
```

## Campos da spec

| Campo | Função |
| --- | --- |
| `sourceRef.repository`, `path` e `version` | Selecionar repositório, caminho e revisão. O workflow resolve e fixa a revisão efetiva. |
| `workflowRef.name` | Selecionar um alias registrado. A configuração define o alias padrão quando o campo é omitido. |
| `inputs` | Informar um mapa de strings ao workflow. Pode conter variáveis diretas ou identificadores de intenção como `entity` e `environment`. |
| `dependsOn` | Declarar stacks pré-requisito no mesmo namespace. |
| `suspend` | Pausar o agendamento de novas tentativas. |
| `reconciliation` | Definir intervalo de drift e política de novas tentativas. |
| `lifecycle` | Solicitar destroy explícito ou escolher retenção ou destruição na exclusão da stack. |

## Exemplo com intenção de plataforma

```yaml
apiVersion: iacstack.io/v1alpha1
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

Em `v1alpha1`, o schema de `spec.inputs` aceita apenas valores string: o controller os encaminha sem presumir tipos de Terraform, OpenTofu ou Ansible. Passe números e booleanos entre aspas. Para listas e mapas, seu workflow pode aceitar uma string com JSON e decodificá-la, ou receber uma referência a um arquivo de configuração versionado. O controller não faz essa conversão. Nunca passe segredos em `inputs`, inclusive dentro de JSON. [Identidade e credenciais do runner]({{< relref "/docs/tutorials/evaluating-adoption#runner-credentials" >}}).

`deletionPolicy: Retain` preserva a infraestrutura quando a stack é removida. `Destroy` solicita teardown ao excluir o recurso. `lifecycle.destroy: true` solicita destruição explícita mantendo a declaração até a conclusão. Os controles de governança continuam no workflow.

[Operação]({{< relref "/docs/operations" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}})

### Namespace e reconciliação

`dependsOn` aponta para stacks no mesmo namespace. O controller pode observá-las no cluster, mas o alias é que define se o Workflow executa no namespace da stack ou num namespace fixo. Namespaces não isolam o backend nem os recursos da nuvem. Para drift, use um intervalo **ou** uma expressão cron com fuso IANA separado. Sistemas externos podem pedir uma checagem pela API `IaCStackReconcileRequest`; não há integração nativa com eventos. [Veja RBAC e exemplos de gatilho](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

## OnDemand e inputs temporários (v0.5.0)

`reconciliation.mode: OnDemand` registra a operação sem execução automática na criação/edição/drift; ausente/Continuous mantém o comportamento acima. Use `lifecycle.deletionPolicy: Retain`, sem agendamento de drift ou destroy. `allowedOverrides` é mapa de nomes de inputs existentes para regras enum/pattern, com maxLength opcional. Valor válido não autoriza o alvo. Consulte a [referência de pedidos individuais]({{< relref "/docs/reference/run-requests" >}}) ou comece por [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}). São capacidades disponíveis na v0.5.0, ausentes na v0.4.0.
