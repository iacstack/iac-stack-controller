---
title: CLI do operador
description: Acompanhe stacks, revise planos e consulte logs pelo kubectl.
weight: 24
---

A CLI do operador usa o contexto Kubernetes autorizado. Ela é distinta da [CLI interna do runner]({{< relref "/docs/reference/execution-cli" >}}).

## Instalação e pré-requisitos {#install}

**Candidata v0.7.0. Aguarde os pacotes homologados.** Escolha o pacote da sua plataforma nas [releases oficiais](https://github.com/iacstack/iac-stack-controller/releases). A v0.6.0 não inclui o ZIP independente. Consulte as [opções de instalação com Krew]({{< relref "/docs/getting-started/krew" >}}) para conferir o estado do índice.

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
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl iacstack artifacts hello-stack -n platform-system
```

## Referência de comandos

| Comando | Finalidade |
| --- | --- |
| list | Listar stacks; aceita -A, -l SELECTOR, --state STATE e -o json. |
| workflows list / workflows describe NAME | Descobrir definições visíveis no namespace de execução com -n NS e --engine argo ou --engine tekton. |
| history STACK | Listar execuções retidas para o UID atual com -o json opcional. |
| status STACK | Consultar status; aceita -o json. |
| steps STACK | Listar nós da execução atual. |
| logs STACK | Consultar logs com --step STEP ou --node ID; --container NAME é opcional. |
| artifacts STACK | Listar saídas; selecionar --step STEP ou --node ID e --artifact NAME. |
| plan STACK | Recuperar o artefato exato da aprovação pendente. |
| approve STACK | Aprovar com --plan-id ID e campos --field KEY=VALUE quando exigidos. |
| reject STACK | Rejeitar com --plan-id ID e campos exigidos. |
| run STACK --name REQUEST | Enviar um pedido. `--input KEY=VALUE` usa texto. `--input-json KEY=JSON` conserva o tipo na [candidata v0.7]({{< relref "/docs/reference/run-requests#typed-replacements" >}}). |
| request REQUEST / requests | Consultar uma solicitação ou listar as visíveis. |
| impact STACK | Listar possíveis impactos no namespace. |
| check STACK --name REQUEST | Solicitar uma checagem sem apply para um alias compatível. |
| retry STACK --execution-uid UID | Solicitar nova tentativa da execução elegível. |

A descoberta mostra os WorkflowTemplates do Argo ou as Pipelines do Tekton visíveis pelo RBAC. O controller verifica separadamente se a definição pode ser executada.

## Investigue uma execução anterior {#history}

Use `steps` para ver etapas observadas. `steps --verbose` mostra também nomes completos, tipo e `NODE_ID`. A CLI expande automaticamente nomes ambíguos no Argo. Em loops ou retries, selecione `--node ID` em vez de um nome repetido.

Escolha um número listado por `history`. O exemplo usa a sequência 2 e a etapa `plan`.

```bash
kubectl iacstack history hello-stack -n platform-system
kubectl iacstack status hello-stack -n platform-system --sequence 2 -o json
kubectl iacstack steps hello-stack -n platform-system --sequence 2 --verbose
kubectl iacstack logs hello-stack -n platform-system --sequence 2 --step plan --raw
kubectl iacstack artifacts hello-stack -n platform-system --sequence 2
```

`history` e `status --sequence` mostram evidência do motor, com a mesma estrutura JSON e `items` filtrado por sequência no segundo caso. `nativeState` descreve o Workflow ou a condição Succeeded da PipelineRun. A CLI não reconstrói Ready, aprovação ou estado da infraestrutura. `status` sem seletor mantém o JSON da stack atual. Os comandos de decisão e retry não aceitam `--sequence`.

É necessário poder ler a stack e listar Workflows ou PipelineRuns no namespace de execução registrado. A lista do Tekton pode incluir outras stacks antes da filtragem local. Restrinja o acesso ao namespace, pois esses recursos podem incluir parâmetros. A consulta confere o UID atual da stack, namespace, sequência, identidade e vínculo da execução. Uma colisão ou identidade inválida interrompe a consulta. A escrita no motor deve ser restrita a componentes confiáveis.

O histórico cobre somente o motor e namespace registrados atualmente. Mudanças de configuração incompatíveis, retenção, exclusão de pods e descarregamento dos nós do Argo podem impedir a consulta. Não há arquivo permanente. No Tekton, permita também ler as TaskRuns e CustomRuns vinculadas e o pod selecionado. O download da revisão requer leitura do Secret imutável específico. Um CustomRun de aprovação não tem logs de pod.

`logs` usa `main` por padrão no Argo. No Tekton, `--step plan` e `--step apply` selecionam o papel mesmo se a tarefa tiver outro nome. Os nomes `plan`, `approval` e `apply` sempre selecionam papéis. Use `steps --verbose` para obter o UID da TaskRun em `NODE_ID`. Se houver vários passos, informe `--node ID --container step-NOME` com o nome de um contêiner dessa TaskRun. Os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) identificam evidência mesmo com nomes de tarefas diferentes. Para uma TaskRun auxiliar, use `logs STACK --step preflight` com o nome real da tarefa. Para uma matriz, informe o nome completo da TaskRun obtido por `kubectl get taskruns` no namespace de execução. A consulta de logs auxiliares busca somente o filho selecionado. A CLI não infere falha de apply a partir de um auxiliar. Por padrão, `logs` omite linhas vazias e o rodapé exato de sucesso do executor Argo. `--raw` preserva os bytes retornados por kubectl. Proteja logs e artefatos.

## Revisão e permissões

- `status` lê recursos do IaC Stack. `steps` e `artifacts` leem o Workflow no Argo. Para logs, permita também listar pods e ler `pods/log` no namespace da execução.
- No [Kind]({{< relref "/docs/getting-started/quickstart" >}}#review) e no [EKS com PVC]({{< relref "/docs/eks-labs" >}}#review), `plan` lê o texto incluído no Workflow. Quem puder ler o Workflow verá o texto. Use dados de exemplo.
- No [laboratório avançado com S3]({{< relref "/docs/eks-labs/s3" >}}#review), o plano é externo. Para baixar o artefato e aprovar, configure `IACSTACK_ARGO_URL` com HTTPS confiável e `IACSTACK_ARGO_TOKEN` com um token de curta duração. A listagem de artefatos não faz download.
- Estes guias usam `IaCStackApproval`. O revisor precisa de permissão para criar a decisão. Confira a execução e o ID exato do plano antes de decidir. A CLI verifica o digest da prévia ao ler e aprovar o plano desses exemplos. Se a leitura falhar ou a identidade mudar, pare e refaça a revisão. A autorização técnica e o claim continuam obrigatórios antes da alteração.

Veja [aprovação]({{< relref "/docs/operations/approval" >}}), [RBAC]({{< relref "/docs/operations/rbac-identity" >}}) e [diagnóstico]({{< relref "/docs/operations/troubleshooting" >}}#stack-status).

## Entenda a tentativa na v0.7

`EXECUTION_SEQUENCE` conta as execuções reservadas para a stack. `ATTEMPT` começa em zero e aumenta a cada retry automático. `READ_ONLY_CHECK` indica a operação separada de leitura. Uma execução agendada com `DriftCheck` ainda pode chegar ao apply pelos controles normais do workflow.

`RUN_REQUEST` e `RUN_REQUEST_UID` identificam a operação individual. Confira o recibo com `kubectl iacstack request NOME -n NS`. É normal não haver pedido de reconciliação no slot. O JSON mantém essa informação. Quando a falha pode ser associada à execução, o status pode mostrar etapa, nó, código de saída e o comando para consultar logs. Se não houver evidência, use `steps`. Ler logs exige permissão separada.
