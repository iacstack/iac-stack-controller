---
title: Área de trabalho e artefatos
description: Transporte planos entre Pods isolados de workflow.
weight: 90
---

O checkout de um Pod só fica disponível em outro se o workflow compartilhar o armazenamento. Nos [exemplos de referência]({{< relref "/docs/tutorials/create-workflow" >}}), o runner baixa os scripts de plataforma uma vez por execução. A intenção aponta para o projeto em outra pasta.

| Conteúdo | Argo Workflows | Tekton Pipelines |
| --- | --- | --- |
| Scripts e código do projeto | PVC temporário por Workflow | Workspace `work` em PVC por PipelineRun |
| Plano binário do Terraform | `/workspace/change.plan` | `/workspace/work/change.plan` |
| Texto para revisão | Artefato `plan-review-text` no Workflow | Secret imutável `review-<PipelineRun>` |
| Sinais de execução | Parâmetros globais | Resultados das TaskRuns |
| Aprovação | `suspend` | CustomRun do gate |
| Estado Terraform | PVC no Kind ou S3 no EKS | PVC no Kind ou S3 no EKS |
| Conteúdo do site Ansible | PVC `ansible-site` | PVC `ansible-site` |

Os adaptadores do laboratório limitam a prévia a menos de 12.000 caracteres no Argo e até 512 KiB no Tekton. Publique apenas o resumo necessário. O acesso de leitura ao Workflow ou Secret expõe o texto. Se o plano exceder o limite, reveja o tamanho do exemplo ou implemente uma prévia sanitizada vinculada à mudança completa. Não corte o plano silenciosamente.

## Escolha o transporte

Use `emptyDir` para containers do mesmo Pod. Para Pods diferentes, compartilhe um PVC ou transporte os arquivos por um repositório de artefatos privado. Preserve a revisão, o plano aprovado e os arquivos de lock. Revalide o alvo antes de gravar. Uma aprovação do Ansible cobre o resumo do check e exige nova verificação. O exemplo Terraform aplica o binário salvo.

O PVC temporário pode ser removido ao final da execução. Guarde o estado e seus backups separadamente. Defina a retenção dos Workflows e Secrets de revisão e confira os UIDs antes da remoção. O storage é responsabilidade do workflow e da plataforma.

[CLI]({{< relref "/docs/reference/execution-cli" >}}) · [RBAC]({{< relref "/docs/operations/rbac-identity" >}})
