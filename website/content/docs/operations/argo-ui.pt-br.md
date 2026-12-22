---
title: UI do Argo Workflows
description: Acesse a UI do Argo e encontre os logs, parâmetros e artefatos de uma execução.
weight: 10
---

A UI do Argo mostra as etapas da execução associada à sua `IaCStack`. Use o nome em `status.execution.workflow` e o namespace da integração para abrir a tentativa certa. O [guia de troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) mostra como obter esses valores com `kubectl`.

## 1. Abra a UI com acesso local

Se o seu ambiente já oferece uma URL do Argo Workflows, use o acesso configurado pela sua equipe. No lab, confirme que o Argo Server está em execução e encaminhe a porta do serviço para a máquina local.

```bash
WORKFLOW_NS=argo-workflows
kubectl -n "$WORKFLOW_NS" rollout status deployment/argo-workflows-server --timeout=120s
kubectl -n "$WORKFLOW_NS" port-forward svc/argo-workflows-server 2746:2746
```

Abra [http://localhost:2746](http://localhost:2746) com os valores padrão do chart Helm `2.0.20` usado nos [Primeiros passos]({{< relref "/docs/getting-started" >}}). Com `server.secure: true`, como no [lab Kind]({{< relref "/docs/operations/kind-test-suite" >}}), abra [https://localhost:2746](https://localhost:2746). O certificado local pode ser autoassinado.

Se estiver instalando o Argo para o lab e quiser declarar a configuração explicitamente, salve o trecho abaixo como `argo-ui-values.yaml` e acrescente `--values argo-ui-values.yaml` ao comando Helm dos Primeiros passos. Em uma instalação existente, incorpore os ajustes necessários aos valores gerenciados pela equipe.

```yaml
server:
  enabled: true
  serviceType: ClusterIP
  secure: true
  authModes:
    - client
```

[Valores do chart Argo Workflows 2.0.20](https://github.com/argoproj/argo-helm/blob/argo-workflows-2.0.20/charts/argo-workflows/values.yaml)

## 2. Autentique e selecione o Workflow

Em modo `client`, use um token Kubernetes da identidade de leitura. Se o lab ainda não tem uma identidade de leitura, o operador do cluster pode criar esta ServiceAccount e RoleBinding no namespace do workflow.

```bash
kubectl -n "$WORKFLOW_NS" apply -f - <<'YAML'
apiVersion: v1
kind: ServiceAccount
metadata:
  name: argo-workflow-viewer
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: argo-workflow-viewer
rules:
  - apiGroups: ["argoproj.io"]
    resources: ["workflows"]
    verbs: ["get", "list", "watch"]
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get", "list", "watch"]
  - apiGroups: [""]
    resources: ["pods/log"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: argo-workflow-viewer
subjects:
  - kind: ServiceAccount
    name: argo-workflow-viewer
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: argo-workflow-viewer
YAML
```

Com uma identidade autorizada a emitir tokens para a ServiceAccount de leitura, solicite um token temporário.

```bash
kubectl -n "$WORKFLOW_NS" create token argo-workflow-viewer --duration=15m
```

Cole `Bearer ` seguido do token na tela de login. Para inspecionar execuções, a identidade precisa de acesso de leitura a `workflows.argoproj.io`, aos Pods e a `pods/log` no namespace da execução. Se a UI negar acesso, confirme o namespace, a identidade e o RBAC. Em um ambiente compartilhado, siga a configuração de autenticação da equipe, como SSO com RBAC. [Modos de autenticação do Argo](https://argo-workflows.readthedocs.io/en/latest/argo-server-auth-mode/)

Na lista **Workflows**, escolha o namespace e encontre o nome registrado na stack. Abra a execução e selecione a etapa no grafo.

| Onde olhar | O que você encontra |
| --- | --- |
| Grafo da execução | Nós executados, com falha, ignorados ou esperando. Um nó `Suspend` pode representar a aprovação manual. |
| Detalhes do nó | Mensagens, parâmetros de entrada e saída e referências a artefatos publicados pela etapa. |
| Logs do nó | Saída dos contêineres da etapa. No quickstart direto, abra o nó executor para ver as saídas de validação, plano e aplicação. |
| Nó de plano do lab governado | Resumo `plan-summary` e artefato `plan-review`. Confira o plano da mesma tentativa antes de tomar a decisão de aprovação. |

## 3. Publique o que o operador precisa ver

O Argo obtém os logs de stdout e stderr do Pod. Para exibir um resumo estruturado ou disponibilizar um arquivo, a pipeline precisa gravar os dados e o `WorkflowTemplate` precisa declará-los como outputs.

| Saída | Como a pipeline publica |
| --- | --- |
| Resumo curto | Grava um arquivo e o referencia em `outputs.parameters[].valueFrom.path`. Use `globalName` quando o resumo também precisar aparecer em `status.outputs.parameters` do Workflow, como `plan-summary`. |
| Relatório detalhado | Grava o arquivo e o declara em `outputs.artifacts`. Configure o repositório de artefatos e o acesso do Argo para gravar e disponibilizar o arquivo. O lab governado usa isso para `plan-review`. |
| Resultado para o controller | Publica os parâmetros globais definidos no [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}), conforme a integração. O quickstart direto publica `execution-binding` e `execution-result`. |

Este trecho do template do nó de plano ilustra a publicação. Os caminhos devem corresponder aos arquivos produzidos pelo runner.

```yaml
outputs:
  parameters:
    - name: plan-summary
      globalName: plan-summary
      valueFrom:
        path: /tmp/plan-summary
  artifacts:
    - name: plan-review
      path: /state/{{workflow.name}}/plan-review.txt
```

Mantenha planos completos e relatórios com dados sensíveis em armazenamento com acesso e retenção controlados. Para consultar logs depois da remoção dos Pods, configure coleta centralizada ou arquivamento de logs no Argo com um repositório de artefatos. O Workflow Archive preserva o status da execução. [Artefatos](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/) · [Workflow Archive](https://argo-workflows.readthedocs.io/en/latest/workflow-archive/) · [Arquivamento de logs](https://argo-workflows.readthedocs.io/en/latest/configure-archive-logs/)

[Tutorial de aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) · [Observabilidade]({{< relref "/docs/operations/observability" >}})
