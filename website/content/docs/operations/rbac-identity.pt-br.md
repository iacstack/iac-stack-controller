---
title: RBAC, identidade e permissões
linkTitle: RBAC e identidade
description: Separe permissões Kubernetes, identidades dos workflows e acessos à infraestrutura e aos artefatos.
keywords: ["governança", "controle de acesso"]
weight: 5
---

O IaC Stack roda no Kubernetes e coordena os workflows registrados. Ele não precisa de credenciais de nuvem para reconciliar uma IaCStack. O workflow precisa da identidade e das permissões da infraestrutura que gerencia, independentemente de onde o cluster está hospedado.

## Permissões dos Quickstarts {#quickstarts}

| Camada | Acesso do runner |
| --- | --- |
| Contrato | `get` em `iacstacks` e `create` em `iacstackclaims`. O ClusterRoleBinding dedicado a cada motor permite escolher o namespace da stack. |
| Argo | `create` e `patch` em `workflowtaskresults` no namespace `argo`. |
| Tekton | `create` de Secrets de revisão em `tekton`. A leitura da revisão pertence ao revisor. |
| Alvo | No Kind com Terraform, o Role de `iacstack-quickstart` cobre Deployments, ConfigMaps e Services e a leitura dos objetos auxiliares. No Kind com Ansible, o alvo é um PVC. No EKS, a role de Pod Identity controla o acesso ao S3 e aos demais recursos AWS. |

Trocar a intenção reutiliza essas permissões. Para outro tipo de objeto ou namespace de destino, ajuste o Role e seu vínculo. Em produção, vincule o ClusterRole aos namespaces autorizados com RoleBindings e limite a criação de stacks, pods e workflows. Os perfis avançados de OPA e adoção podem proteger alvos nomeados.

## Um fluxo, duas fronteiras de permissão

```text
IaCStack (spec.workflowRef.name)
  → alias ou perfil autorizado → WorkflowTemplate ou Pipeline
  → Pod do runner (ServiceAccount Kubernetes)
       ├─ API do Kubernetes → RBAC do Kubernetes
       └─ workload identity / autenticação do provedor
            → backend de state + APIs de infraestrutura
```

A ServiceAccount identifica o Pod, não a pessoa que solicitou a stack. O RBAC do Kubernetes determina quais operações da API do cluster são permitidas. O provedor externo tem identidade e permissões próprias. Uma não concede a outra.

| Fronteira | O que controla | Quem configura |
| --- | --- | --- |
| RBAC Kubernetes | Recursos, namespaces e verbos da API do Kubernetes | Administrador Kubernetes/plataforma |
| Workload identity ou outra autenticação do provedor | Como o runner obtém credenciais para a API externa | Administrador de identidade da plataforma/cloud |
| Permissões do provedor | Quais chaves de state, locks, recursos ou locais de artefatos a identidade pode acessar | Responsável pela conta ou serviço do provedor |

Um token válido autentica uma identidade; a autorização continua dependendo de suas permissões. O workflow deve verificar o alvo e o backend pretendidos antes de realizar alterações.

Com o perfil por namespace, restrinja a criação de Workflows, PipelineRuns, filhos, pods e alterações de status. Admissão externa deve limitar nomes, fontes, imagens e inputs autorizados. Confira também o código de auxiliares, hooks e referências externas. Os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) identificam produtores. Um claim vincula a tentativa à PipelineRun e não autentica uma tarefa específica. O leitor de revisão precisa de `get` no Secret exato. Não conceda listagem de Secrets.

## 1. Separe as identidades

| Identidade | Responsabilidade |
| --- | --- |
| ServiceAccount do IaC Stack Controller | Observar as IaCStacks e coordenar a execução pela API Kubernetes. O chart Helm disponibiliza seu RBAC. Não precisa dos privilégios cloud do runner. |
| ServiceAccount do workflow-controller do Argo | Gerenciar os recursos Workflow e Pods conforme o escopo instalado do Argo. Não é a identidade de infraestrutura do workflow. |
| ServiceAccount do runner | Reportar task results ao Argo; ler a stack ou registrar o claim quando exigido pelo contrato; acessar alvo, state e artefatos apenas conforme o workflow precisa. |
| Argo Server | Exibir a visão autorizada dos Workflows e seus artefatos de revisão. Configure acesso à API Kubernetes e identidade de leitura dos artefatos privados conforme a autenticação do Argo e o repositório configurado. Não precisa ser um provisionador cloud. |
| Solicitante / aprovador / revisor | Identidade humana ou de automação com apenas as permissões relevantes sobre stack/pedido, aprovação gerenciada ou diagnóstico de leitura. |

Observar todos os namespaces no controller não concede permissões ao runner. Em um workflow com namespace fixo, instale a ServiceAccount e o RBAC correspondente nesse escopo; em um alias local à stack, use o namespace da stack. Acesso a outros namespaces, quando necessário, deve ser concedido explicitamente no namespace de destino.

## 2. Registre a identidade do workflow

A plataforma registra o alias do workflow e sua ServiceAccount. Por exemplo:

```yaml
# Trecho dos values do controller (mantenha o restante do contrato do alias).
workflows:
  - name: governed
    namespace: argo-workflows
    templateRef:
      name: terraform-governed
    serviceAccountName: terraform-runner
```

O WorkflowTemplate existente e os Pods efetivamente executados devem usar a identidade pretendida, e todo o mapeamento de entradas e saídas da integração precisa corresponder. A squad seleciona o alias registrado em `spec.workflowRef.name`, em vez de escolher uma role cloud arbitrária. Veja [como criar um workflow]({{< relref "/docs/tutorials/create-workflow" >}}).

Como exemplo mínimo do Kubernetes, um executor que reporta task results no próprio namespace pode usar esta ServiceAccount, Role e RoleBinding. Isso **não** concede permissões sobre alvo, backend, claim ou cloud. Revise o namespace e as permissões antes de aplicar.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: terraform-runner
  namespace: argo-workflows
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: terraform-runner-task-results
  namespace: argo-workflows
rules:
  - apiGroups: ["argoproj.io"]
    resources: ["workflowtaskresults"]
    verbs: ["create", "patch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: terraform-runner-task-results
  namespace: argo-workflows
subjects:
  - kind: ServiceAccount
    name: terraform-runner
    namespace: argo-workflows
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: terraform-runner-task-results
```

Adicione somente as permissões que o workflow exige:

- Com `ControllerClaimV1`, conceda ao runner confiável `get` na IaCStack de destino e `create` em `iacstackclaims` no namespace da stack. O controller grava o claim em status. O runner espera a confirmação do UID e da concessão antes de modificar o alvo. O modo anterior `LegacyPatch` requer `patch` de status estritamente restrito à identidade e ao claim permitidos, com controle de admissão. Mantenha as permissões do motor, da infraestrutura e do backend separadas. Não dê escrita em status a clientes operacionais.
- Aprovação gerenciada: o aprovador designado precisa ler a stack e ter `create` em `iacstackapprovals.iacstack.io` no namespace autorizado. Não precisa escrever no Workflow nem no status da stack. Separe grupos de aprovação por namespace ou outra barreira de autorização efetiva.
- Reconciliação e pedidos individuais têm permissões distintas; um solicitante não ganha automaticamente aprovação nem acesso a alvos arbitrários. Veja [gatilhos]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [pedidos individuais]({{< relref "/docs/reference/run-requests" >}}).
- Logs, consulta de Workflows e artefatos retidos têm permissões de leitura próprias. Leitura não implica direito de aprovar ou executar.

Não compartilhe a ServiceAccount de cluster-admin nem a do controller com os runners. Restrinja a identidade de cada runner aos workflows confiáveis ou fronteiras de confiança. Consulte [RBAC do Kubernetes](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) e [ServiceAccounts dos workflows do Argo](https://argo-workflows.readthedocs.io/en/latest/service-accounts/).

## 3. Autentique o runner nas APIs de nuvem

Use workload identity quando o cluster, o destino e as ferramentas forem compatíveis. Em uma configuração de federação, um token projetado da ServiceAccount Kubernetes comprova a identidade do workload ao serviço externo confiável; a federação ou o mecanismo do provedor disponibiliza credenciais temporárias. Dependendo da plataforma, um agente ou serviço de metadados pode entregá-las. O runner usa a cadeia de credenciais suportada pelo SDK, CLI ou provider IaC. O IaC Stack Controller não cria essa associação nem troca tokens pelo runner.

Estes são exemplos do mesmo padrão para cada provedor, não dependências adicionais nem etapas de instalação do IaC Stack:

| Provedor e ambiente | Mecanismo de identidade | Configuração oficial |
| --- | --- | --- |
| AWS / EKS | EKS Pod Identity associa cluster, namespace e ServiceAccount Kubernetes a uma role IAM; IRSA é outro mecanismo suportado pela AWS. | [Associação Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html), [IRSA e Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html) |
| Azure / AKS | Microsoft Entra Workload ID usa uma credencial federada para o workload; anote a ServiceAccount conforme a documentação e inclua `azure.workload.identity/use: "true"` nos Pods efetivos do workflow. | [Microsoft Entra Workload ID](https://learn.microsoft.com/pt-br/azure/aks/workload-identity-overview) |
| Google Cloud / GKE | Workload Identity Federation for GKE concede acesso IAM à identidade Kubernetes do workload ou, opcionalmente, usa impersonação de uma service account IAM. | [Workload Identity Federation for GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/workload-identity) |
| Kubernetes externo ao GKE → Google Cloud | IAM Workload Identity Federation com Kubernetes e emissor OIDC confiável. | [Federação com Kubernetes](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-kubernetes) |

Escolha o mecanismo do seu cluster e destino efetivos; confira pré-requisitos e compatibilidade do provedor, sem presumir que as configurações sejam intercambiáveis. Se uma ferramenta necessária não suportar federação, use o gerenciador de segredos aprovado pela plataforma ou um Secret referenciado; nunca grave credenciais em inputs da stack, Git, status, logs ou imagens do runner. Workload identity não equivale a acesso para baixar imagens privadas; configure o acesso ao registry separadamente quando necessário.

Valide com uma consulta de identidade de leitura **a partir do Pod do runner**, usando a ferramenta aprovada do provedor, e depois confira o acesso ao backend e alvo esperados. Use menor privilégio e mantenha backend, chave, lock e alvo vinculados ao ambiente pretendido. Validar o RBAC do Kubernetes não prova que a identidade cloud funciona.

## 4. Proteja o state, workspace e artefatos de revisão

O backend de state pertence ao motor IaC e à plataforma. O acesso de state do workflow deve cobrir apenas o local pretendido e as operações de lock necessárias. Um namespace não isola o state Terraform por si só.

- **Workspace e plano salvo:** transfira entre steps por workspace isolado por workflow ou repositório privado de artefatos configurado no Argo. Preserve o plano exato revisado e verifique sua integridade antes do apply.
- **Artefatos de revisão:** armazene relatórios HTML/texto/JSON autorizados no repositório privado configurado (por exemplo, Amazon S3 ou storage compatível, Azure Blob Storage ou Google Cloud Storage, quando suportado pelo driver de artefatos do Argo instalado). Autorize o runner a publicar somente seus artefatos e a identidade leitora a acessar somente os relatórios permitidos. O Argo Server pode recuperar e transmitir os arquivos pela identidade configurada; o acesso do revisor deve permanecer restrito pela autenticação/RBAC do Argo e configuração do repositório. Revisores não precisam receber credenciais cloud nem acesso ao state.
- **Segredos e retenção:** evite publicar planos binários, tokens, inputs sensíveis, state ou credenciais como relatórios de revisão ou links públicos. Criptografe o storage e restrinja chaves/prefixos, acesso e retenção. O controller não provisiona nem gerencia o storage de state ou de artefatos.

Consulte [configuração de repositório de artefatos do Argo](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/), [workspace e artefatos]({{< relref "/docs/tutorials/workspace-artifacts" >}}), [permissões de aprovação]({{< relref "/docs/operations/approval" >}}) e [como manter workflows seguros]({{< relref "/docs/tutorials/secure-workflows" >}}).

## Antes da primeira execução

1. Confirme contexto Kubernetes, namespaces, versões compatíveis instaladas e alias registrado.
2. Confirme que o workflow usa a ServiceAccount dedicada e pode reportar task results e registrar claim quando habilitado.
3. Valide workload identity, backend e acesso ao alvo independentemente em um sandbox.
4. Confira que pedido, aprovação e revisão têm permissões distintas. Tente uma operação proibida com identidade de teste para validar a fronteira.
5. Use o [guia de instalação]({{< relref "/docs/getting-started/helm" >}}) e o [guia de workflow]({{< relref "/docs/tutorials/create-workflow" >}}) adequados.

## Verifique o acesso do runner no EKS

No [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}), valide a associação de Pod Identity do namespace e da ServiceAccount do motor escolhido. Confira o prefixo de estado no S3, a aquisição e a liberação do lock do Terraform, o bucket privado de exemplo e, se escolhido, o acesso à fila SQS. A role opcional de Power User é ampla e serve apenas ao sandbox. O revisor usa sua identidade Kubernetes. Acesso a Security Groups e ao repositório externo de artefatos só faz parte dos laboratórios específicos que usam esses recursos.
