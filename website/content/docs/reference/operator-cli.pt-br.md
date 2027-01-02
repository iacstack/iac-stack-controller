---
title: CLI do operador
description: Acompanhe stacks, revise planos e consulte logs pelo kubectl.
weight: 24
---

A CLI do operador usa o contexto Kubernetes autorizado. Ela é distinta da [CLI interna do runner]({{< relref "/docs/reference/execution-cli" >}}).

## Como ler o estado operacional na v0.9.2 {#operational-status}

Use a [CLI v0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) com o Controller da mesma versão. O exemplo abaixo usa uma Stack chamada `web-stack`. Para acompanhar duas filhas, siga o [Quickstart de Composition]({{< relref "/docs/getting-started/composition-kind" >}}).

```bash
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack describe web-stack -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart -o json
kubectl iacstack status web-stack -n iacstack-quickstart --legacy
```

```text
NAME       STATUS                  APPROVAL  DRIFT    NEXT ACTION  AGE
web-stack  Awaiting authorization  Approved  Unknown  Wait         5m
```

**Preciso aprovar de novo?** Não. Na linha acima, a pessoa já aprovou o plano. O workflow ainda aguarda autorização técnica para escrever. Compare as duas colunas:

| STATUS | APPROVAL | O que fazer |
| --- | --- | --- |
| Awaiting approval | Pending | Revise o plano atual antes de decidir. |
| Awaiting authorization | Approved | Aguarde a autorização de escrita. Não envie outro voto. |
| Applying | Approved | Acompanhe a execução. A aprovação ainda não comprova o resultado. |

Em `describe`, **Decision delivery** informa se a decisão chegou ao workflow. **Write authorization** mostra a autorização técnica. Confira **Closure** e **Effect** separadamente: uma execução encerrada pode ter falhado. Se o efeito for incerto, verifique o recurso antes de tentar de novo. **Allowed** indica permissão da política. **Scheduled** indica que o Controller já agendou outra tentativa.

### Como identificar a Stack com drift

Se aparecer `Detected`, liste as Stacks afetadas. Para uma Composition, substitua `NOME` pelo nome do pedido e confira as filhas, as contagens e a próxima ação.

```bash
kubectl iacstack list --state drift -n iacstack-quickstart
kubectl iacstack composition describe NOME -n iacstack-quickstart -o json
```

Uma aprovação pendente ou um bloqueio pode ter prioridade sobre `DriftDetected` na fase da Composition. Para confirmar a recuperação, procure uma observação atual `In sync` na Stack.

### O que vale como evidência

- `AGE` mede a idade da Stack. `CONDITION_AGE_SECONDS` em `list` mede a idade da condição. Consulte a fase técnica em `kubectl get iacstacks -o wide`.
- Leia `.summary` no JSON da CLI ou `.status.summary` na API. Dados ausentes ou antigos deixam o campo afetado como `Unknown`. Um traço indica que o campo não se aplica ou que não há ação.
- Um pedido aceito reserva trabalho. Consulte `requests` para acompanhar o pedido e `history` para examinar a evidência retida pelo motor.

A tabela padrão também vale em pipes. Migre automações para `-o json` ou use `--legacy` para as chaves de suporte. Preserve o workflow e o processo de aprovação existentes. O [guia de campos e migração](https://github.com/iacstack/iac-stack-controller/blob/v0.9.2/docs/operational-status-v0.9.1.md#migration-and-rollback) cobre versões mistas, reversão e testes para consumidores.

## Instalação e pré-requisitos {#install}

[CLI v0.9.2]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) · [Atualização do Controller]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}})

[Instale a CLI v0.9.0 para Linux, Windows ou macOS]({{< relref "/docs/platform-090/installation#cli" >}})

[Controller v0.9.0 · Impacto das saídas e evidência após a coleta]({{< relref "/docs/platform-090/impact" >}})

**v0.8.5** Escolha o pacote da sua plataforma nas [releases oficiais](https://github.com/iacstack/iac-stack-controller/releases). Consulte as [opções de instalação com Krew]({{< relref "/docs/getting-started/krew" >}}) para conferir o estado do índice.

No Linux ou WSL x86-64, siga o [guia de instalação]({{< relref "/docs/getting-started/install-cli" >}}) para verificar o SHA-256 e extrair o plugin. Para outros sistemas, escolha somente uma plataforma listada na release. Confira o SHA-256 do ZIP em `kubectl-iacstack-SHA256SUMS` e nas notas da release. Extraia os arquivos numa pasta nova e inclua essa pasta no `PATH`. No Windows, o executável se chama `kubectl-iacstack.exe`.

O plugin precisa do kubectl. Dispensa Go, clone do repositório, wrapper e CLI do Argo. Confira se há apenas um plugin ativo e se a versão coincide com a do guia.

```bash
kubectl plugin list
kubectl iacstack version
kubectl iacstack --help
```

## Acompanhe uma stack

Confirme o contexto antes de usar o exemplo do Kind. Ajuste o nome e o namespace da stack para o seu ambiente.

```bash
kubectl config current-context
kubectl iacstack list -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack steps web-stack -n iacstack-quickstart
kubectl iacstack logs web-stack -n iacstack-quickstart --step plan --container main
kubectl iacstack artifacts web-stack -n iacstack-quickstart
```

Nos Quickstarts, `--container main` seleciona o container principal do Argo e a CLI o traduz para `step-main` no Tekton. Para ver todos os nomes, use `steps --verbose`. Para o EKS, troque `web-stack` por `bucket-stack`. A descoberta usa o namespace do motor.

```bash
kubectl iacstack workflows list -n argo --engine argo
```

Com Tekton, execute o comando equivalente.

```bash
kubectl iacstack workflows list -n tekton --engine tekton
kubectl iacstack logs web-stack -n iacstack-quickstart --step plan --container step-main
```

## Referência de comandos

Use `-n NS` para escolher o namespace da stack ou do pedido. Em `workflows`, use o namespace do motor. Colchetes indicam opções. Substitua os nomes em maiúsculas pelos valores da sua execução.

| Comando | Finalidade |
| --- | --- |
| `generate workflow` | [Gerar um workflow]({{< relref "/docs/getting-started/generate" >}}) |
| `contract validate FILE` / `contract test FILE` | Verifique o contrato offline. Veja `--profile FILE`, `--case C09` e `--output json`. |
| `list [-n NS \| -A] [-l SELECTOR] [--state STATE] [-o json]` | Resuma as stacks visíveis. |
| `workflows list` | Liste definições com `-n NS` e `--engine argo` ou `--engine tekton`. |
| `workflows describe NAME` | Inspecione a definição no namespace do motor. |
| `history STACK [-o json]` | Liste as execuções retidas para o UID atual. |
| `status STACK [--sequence N] [-o json]` | Consulte a tentativa atual ou anterior. |
| `steps STACK [--verbose] [--sequence N]` | Identifique etapas e IDs observados. |
| `logs STACK (--step STEP \| --node ID) [--container NAME] [--sequence N] [--raw]` | Leia logs de um Pod específico. No Tekton com múltiplos passos, selecione o container. |
| `artifacts STACK [--sequence N] [--step STEP \| --node ID] [--artifact NAME]` | Liste saídas ou leia um artefato específico. |
| `plan STACK` | Leia a prévia da aprovação pendente. |
| `approve STACK --plan-id ID [--field KEY=VALUE]` | Aprove a revisão exata. Inclua os campos exigidos. |
| `reject STACK --plan-id ID [--field KEY=VALUE]` | Recuse o plano identificado. |
| `run STACK --name REQUEST [--input KEY=VALUE] [--input-json KEY=JSON] [-o json]` | Envie um pedido imutável. `--input` envia texto. `--input-json` preserva o [tipo]({{< relref "/docs/reference/run-requests#typed-replacements" >}}). |
| `requests [--stack STACK] [--phase PHASE] [-n NS \| -A] [-o json]` | Filtre os pedidos visíveis. |
| `request REQUEST [-o json]` | Leia o recibo pelo nome do pedido. |
| `impact STACK` | Liste possíveis impactos no namespace. |
| `check STACK --name REQUEST [-o json]` | Solicite uma checagem somente leitura para um alias compatível. |
| `retry STACK [--execution-uid UID] [-o json]` | Solicite nova tentativa de uma falha elegível. Informe o UID para identificar a execução exata. |

A descoberta mostra os WorkflowTemplates do Argo ou as Pipelines do Tekton visíveis pelo RBAC. O controller verifica separadamente se a definição pode ser executada.

## Investigue uma execução anterior {#history}

Use `steps` para ver etapas observadas. `steps --verbose` mostra também nomes completos, tipo e `NODE_ID`. A CLI expande automaticamente nomes ambíguos no Argo. Em loops ou retries, selecione `--node ID` em vez de um nome repetido.

Escolha um número listado por `history`. O exemplo usa a sequência 2 e a etapa `plan`.

```bash
kubectl iacstack history web-stack -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart --sequence 2 -o json
kubectl iacstack steps web-stack -n iacstack-quickstart --sequence 2 --verbose
kubectl iacstack logs web-stack -n iacstack-quickstart --sequence 2 --step plan --container main --raw
kubectl iacstack artifacts web-stack -n iacstack-quickstart --sequence 2
```

`history` e `status --sequence` mostram as evidências do motor no mesmo formato JSON. Com `--sequence`, o campo `items` contém apenas a execução selecionada. `nativeState` descreve o Workflow ou a condição Succeeded da PipelineRun. A CLI não reconstrói Ready, aprovação ou estado da infraestrutura. `status -o json` sem seletor retorna a visão da Stack atual. Os comandos de decisão e retry não aceitam `--sequence`.

É necessário poder ler a stack e listar Workflows ou PipelineRuns no namespace de execução registrado. A lista do Tekton pode incluir outras stacks antes da filtragem local. Restrinja o acesso ao namespace, pois esses recursos podem incluir parâmetros. A consulta confere o UID atual da stack, namespace, sequência, identidade e vínculo da execução. Uma colisão ou identidade inválida interrompe a consulta. A escrita no motor deve ser restrita a componentes confiáveis.

O histórico cobre somente o motor e namespace registrados atualmente. Mudanças de configuração incompatíveis, retenção, exclusão de pods e descarregamento dos nós do Argo podem impedir a consulta. Não há arquivo permanente. No Tekton, permita também ler as TaskRuns e CustomRuns vinculadas e o pod selecionado. O download da revisão requer leitura do Secret imutável específico. Um CustomRun de aprovação não tem logs de pod.

`logs` usa `main` por padrão no Argo. No Tekton, `--step plan --container main` e `--step apply` selecionam o papel mesmo se a tarefa tiver outro nome. Os nomes `plan`, `approval` e `apply` sempre selecionam papéis. Use `steps --verbose` para obter o UID da TaskRun em `NODE_ID`. Se houver vários passos, informe `--node ID --container step-NOME` com o nome de um contêiner dessa TaskRun. Os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) identificam evidência mesmo com nomes de tarefas diferentes. Para uma TaskRun auxiliar, use `logs STACK --step preflight` com o nome real da tarefa. Para uma matriz, informe o nome completo da TaskRun obtido por `kubectl get taskruns` no namespace de execução. A consulta de logs auxiliares busca somente o filho selecionado. A CLI não infere falha de apply a partir de um auxiliar. Por padrão, `logs` omite linhas vazias e o rodapé exato de sucesso do executor Argo. `--raw` preserva os bytes retornados por kubectl. Proteja logs e artefatos.

## Revisão e permissões

- `status` lê recursos do IaC Stack. `steps` e `artifacts` leem o Workflow no Argo. Para logs, permita também listar pods e ler `pods/log` no namespace da execução.
- No Kind e no EKS, `plan` lê a revisão do Workflow no Argo ou do Secret imutável no Tekton. Proteja o acesso a ambos.
- No [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}#review), o S3 guarda o estado. A revisão vem do Workflow no Argo ou de um Secret imutável no Tekton.
- Estes guias usam `IaCStackApproval`. O revisor precisa de permissão para criar a decisão. Confira a execução e o ID exato do plano antes de decidir. A CLI verifica o digest da prévia ao ler e aprovar o plano desses exemplos. Se a leitura falhar ou a identidade mudar, pare e refaça a revisão. A autorização técnica e o claim continuam obrigatórios antes da alteração.

Veja [aprovação]({{< relref "/docs/operations/approval" >}}), [RBAC]({{< relref "/docs/operations/rbac-identity" >}}) e [diagnóstico]({{< relref "/docs/operations/troubleshooting" >}}#stack-status).

## Entenda a tentativa na v0.8.5

`EXECUTION_SEQUENCE` conta as execuções reservadas para a stack. `ATTEMPT` começa em zero e aumenta a cada retry automático. `READ_ONLY_CHECK` indica a operação separada de leitura. Uma execução agendada com `DriftCheck` ainda pode chegar ao apply pelos controles normais do workflow.

`RUN_REQUEST` e `RUN_REQUEST_UID` identificam a operação individual. Confira o recibo com `kubectl iacstack request NOME -n NS`. É normal não haver pedido de reconciliação no slot. O JSON mantém essa informação. Quando a falha pode ser associada à execução, o status pode mostrar etapa, nó, código de saída e o comando para consultar logs. Se não houver evidência, use `steps`. Ler logs exige permissão separada.
