---
title: Labs de pipeline componível
description: Cinco workflows do Argo para aprender a editar a pipeline, sem gerador.
weight: 30
draft: true
---

**Prévia de desenvolvimento.** São cinco WorkflowTemplates completos. Abra o `workflow.yaml` do cenário e edite os steps diretamente. O controller não exige os scripts, o HTML, Checkov nem OPA. Uma pipeline própria precisa respeitar o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}).

## 1. Prepare um Kind descartável

Siga o [quickstart de Kind]({{< relref "/docs/getting-started/quickstart" >}}) para preparar o cluster, o Argo e a ServiceAccount `argo-workflows/iacstack-quickstart`. Faça checkout da branch `dev/v0.1.0-alpha.3` e execute da raiz do repositório. O upgrade abaixo substitui os aliases **só no cluster do lab**; não use num ambiente compartilhado. O `kubectl apply -k` empacota scripts e configurações em ConfigMaps versionados e aplica os YAMLs; não gera steps nem escolhe o fluxo.

```bash
KIND_CLUSTER=iacstack-quickstart
docker build --platform linux/amd64 --target controller -t iacstack-controller:compose-dev .
docker build --platform linux/amd64 --target runner-opentofu -t iacstack-runner-opentofu:compose-dev .
kind load docker-image iacstack-controller:compose-dev iacstack-runner-opentofu:compose-dev --name "$KIND_CLUSTER"

kubectl apply -f config/crd/iacstack.yaml
kubectl apply -k examples/composable-pipeline
helm upgrade --install iacstack-controller ./charts/iacstack-controller \
  --namespace platform-system --wait \
  -f examples/composable-pipeline/controller-values.yaml \
  --set image.repository=iacstack-controller --set image.tag=compose-dev
```

Para Terraform, construa o target `runner-terraform`, carregue a imagem no Kind, troque `IAC_ENGINE=terraform` em `settings.env` e ajuste `runner-image` no workflow que vai executar. Verifique se o namespace da stack, a ServiceAccount e o alias correspondem aos manifests.

## 2. Rode o direto, depois escolha o que adicionar

```bash
kubectl apply -f examples/composable-pipeline/direct/stack.yaml
kubectl -n platform-system get iacstack compose-direct -w
```

O esperado é `Ready` com razão `Verified` na primeira aplicação. Leia o resultado com `kubectl -n iacstack-quickstart get configmap compose-direct -o yaml`. Em cada próximo cenário, aplique o `stack.yaml` na mesma pasta do workflow.

| YAML que você edita | O que ele mostra |
| --- | --- |
| [`direct/workflow.yaml`](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/direct/workflow.yaml) | Validate → Plan → Apply, sem pausa. |
| [`manual/workflow.yaml`](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/manual/workflow.yaml) | Plan com mudança → `review` → `suspend`. Só `Approve` chama `apply-approved`. |
| [`opa/workflow.yaml`](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/opa/workflow.yaml) | OPA lê o diff do Plan. `Deny` bloqueia, `RequireApproval` pausa e `AutoApply` segue. |
| [`checkov/workflow.yaml`](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/checkov/workflow.yaml) | Checkov escaneia o HCL. Só `Pass` libera `apply-approved`. |
| [`combined/workflow.yaml`](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/combined/workflow.yaml) | Checkov passa primeiro. A decisão do OPA define o que acontece depois. |

Em todos, `plan-exit == 0` publica `NoChanges`. Com mudança (`== 2`), o fluxo segue pelo caminho do cenário. Os fluxos protegidos usam `apply-approved` para pedir autorização técnica e só então aplicar. O Apply recalcula a identidade, exige o mesmo plano salvo e verifica o resultado.

## 3. Edite o WorkflowTemplate

### Acrescente OPA

Compare [direct/workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/direct/workflow.yaml) e [opa/workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/opa/workflow.yaml). No passo `plan`, troque `profiles: '[]'` (o parâmetro está em `arguments.parameters`) pela lista do seu fluxo:

```yaml
- - name: plan
    template: plan
    arguments:
      parameters:
        - name: profiles
          value: '["baseline","kind"]'
```

O Plan prepara `/workspace/policy-input.json` a partir das mudanças reais. No caminho com mudança, o template `governed-change` executa `opa` antes da autorização. Veja ali os `when` que consomem `steps.opa.outputs.result`. No lab combinado, o caminho até o OPA só abre depois de Checkov retornar `Pass`.

Teste com o input `deny-me`: deve bloquear. Com `review-me`, deve pedir aprovação. O profile vem do workflow; a stack seleciona um alias. Módulos fora do tipo de recurso não votam; erro ou mudança sem cobertura não libera o Apply. Os profiles PCI e não PCI são referências, não certificação. Pra adicionar uma regra, edite o Rego, inclua o módulo no profile e acrescente o arquivo ao ConfigMap e à lista `--data` do step OPA. Reaplique com `kubectl apply -k`; não apague os ConfigMaps usados por execuções pendentes.

### Adicione uma aprovação

No [lab manual](https://github.com/iacstack/iac-stack-controller/blob/dev/v0.1.0-alpha.3/examples/composable-pipeline/manual/workflow.yaml), `pipeline.steps` chama `review` quando o Plan tem mudança. No OPA, a chamada é condicional à decisão:

```yaml
- - name: review
    template: review
    when: '{{steps.opa.outputs.result}} == RequireApproval'
    arguments:
      parameters:
        - name: plan-id
          value: '{{inputs.parameters.plan-id}}'
```

No mesmo arquivo, abra os templates `review` e `approval`. O primeiro publica o estado de espera, chama o gate e lê `steps.approval.outputs.parameters.approval`. O segundo é o `suspend` do Argo: `approval-ttl` controla o prazo e `Reject` é o padrão. O YAML publica `Blocked` quando rejeita e chama `apply-approved` quando aprova. Esse template usa a mesma identificação em `authorize` e `apply`.

A pausa nativa do Argo é o padrão. Para aprovar pelo Kubernetes, ative o modo gerenciado que vincula o gate ao plano publicado: [passo a passo pelo terminal]({{< relref "/docs/operations/terminal-approval" >}}).

### Insira uma checagem sua

Por exemplo, copie estes **dois trechos** pro lab direto: o primeiro em `pipeline.steps` antes de Apply; o segundo junto dos templates, não dentro da lista de steps. Essa checagem usa a própria imagem do runner e lê a intenção via CLI.

```yaml
# In direct/workflow.yaml, under pipeline.steps, before the Apply group:
- - name: check-message
    template: check-message
    when: '{{steps.plan.outputs.parameters.plan-exit}} == 2'

# Add this sibling under spec.templates:
- name: check-message
  container:
    image: '{{workflow.parameters.runner-image}}'
    command: [bash, -euc]
    args:
      - 'message="$(iacstack intent get inputs.message)"; test "${#message}" -le 80'
    env:
      - {name: INTENT, value: '{{workflow.parameters.intent}}'}
      - {name: WORKFLOW, value: '{{workflow.name}}'}
```

Reaplique com `kubectl apply -k examples/composable-pipeline`. Crie uma nova revisão da stack alterando `spec.inputs.message` e observe o novo step. Se ele falhar, a sequência não inicia o Apply. Se quiser uma recusa funcional em vez de falha operacional, siga o padrão do Checkov: produza um resultado explícito, reporte `Blocked` e só deixe o `when` do sucesso chegar ao Apply.

## Use S3 para state, se precisar

O padrão é Kubernetes. Num ambiente descartável com bucket privado existente e identidade AWS configurada, ajuste estas chaves em `settings.env` **antes da primeira execução** e reaplique com `kubectl apply -k examples/composable-pipeline`. Ajuste o bucket, região e prefixo primeiro.

```dotenv
IACSTACK_BACKEND=s3
IACSTACK_S3_BUCKET=your-private-state-bucket
IACSTACK_S3_REGION=us-east-1
IACSTACK_S3_PREFIX=labs/composable
```

As cinco opções usam state isolado em `<prefixo>/<stack>/terraform.tfstate`, criptografia no servidor e trava `.tflock`. Use versionamento e bloqueio de acesso público. Restrinja o runner ao seu prefixo e, se aplicável, à chave KMS; só o lock precisa de exclusão. Não troque o backend de uma stack com state existente. Para encadear roles, use `ASSUME_ROLE_FIRST` e opcionalmente `ASSUME_ROLE_SECOND`, com AWS CLI na imagem do runner. Não coloque credenciais no arquivo.

Essa configuração troca só o **backend de state**, não o workspace. Os cinco
templates locais usam um PVC para continuar funcionando no Kind. Na
[referência AWS EKS]({{< relref "/docs/eks-labs" >}}), o workspace entre etapas,
o plano salvo e a evidência de revisão passam pelo S3 privado, sem PVC
compartilhado. Edite os artefatos de entrada e saída diretamente no YAML do Argo
para adotar o padrão. Outros backends ou repositórios são possíveis quando o
workflow os configura; o controller não impõe essa escolha.

S3 de state é independente dos artefatos do Argo. Para HTML opcional, configure o repositório privado do Argo, altere `REPORT_ENABLED` para `"true"` no template `plan` e acrescente a saída:

```yaml
# Add under the existing outputs of the plan template, alongside parameters:
artifacts:
  - name: plan-review
    path: /tmp/plan.html
    archive: {none: {}}
```

{{< plan-report-example >}}. O HTML resume mudanças sem valores brutos. O plano binário não vai nesse artefato. Num workflow próprio, `terraform show -json tfplan | iacstack report plan --output plan.html` também funciona com `tofu show`.

## Onde fica cada peça

| Arquivo | Responsabilidade |
| --- | --- |
| `<lab>/workflow.yaml` | Ordem, inputs, outputs, condições, gate de aprovação e templates dos steps. |
| `<lab>/stack.yaml` | Seleciona o alias e passa a intenção pro controller. |
| `controller-values.yaml` | Associa aliases aos templates do Argo e mapeia o contrato. |
| `kustomization.yaml` | Empacota arquivos e aplica os manifests sem compor steps. |
| `settings.env` | Seleciona o engine e o backend, sem guardar credenciais. |
| `scripts/validate.sh` | Valida o módulo do commit fixado. |
| `scripts/plan.sh` | Salva o plano e, quando habilitado, gera a evidência ou a entrada do OPA. |
| `scripts/apply.sh` | Verifica a identidade do plano, obtém o claim quando exigido e aplica. |
| `scripts/opa.sh` | Avalia o plano conforme os profiles escolhidos no workflow. |
| `scripts/checkov.py` | Escaneia o HCL e publica Pass ou Block. |
| `scripts/authorize.sh` | Pede autorização técnica pro plano salvo; não decide se precisa de aprovação. |
| `scripts/approval-request.sh` | Publica o pedido opcional de aprovação gerenciada. |
| `scripts/helpers/` | Compartilha contexto da execução, backend e autenticação. |

O Kind usa ConfigMaps como recursos de exemplo; não provisiona AWS. Os testes de S3 simulam o serviço e exercitam execução direta e Checkov + OPA. Falta validar as roles reais, state/lock e o repositório de artefatos no EKS.
