---
title: API da IaCStack
weight: 10
---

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

## OnDemand e inputs temporários (candidata)

`reconciliation.mode: OnDemand` registra a operação sem execução automática na criação/edição/drift; ausente/Continuous mantém o comportamento acima. Use `lifecycle.deletionPolicy: Retain`, sem agendamento de drift ou destroy. `allowedOverrides` é mapa de nomes de inputs existentes para regras enum/pattern, com maxLength opcional. Valor válido não autoriza o alvo. Consulte a [referência de pedidos individuais]({{< relref "/docs/reference/run-requests" >}}) ou comece por [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}). São capacidades da candidata ainda não lançada, ausentes na v0.4.0.
