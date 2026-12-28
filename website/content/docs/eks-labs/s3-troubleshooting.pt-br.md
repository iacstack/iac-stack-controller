---
title: Lab avançado com S3 – Diagnostique o laboratório manual do EKS
description: Localize falhas e confira acesso ao claim, integridade do plano e identidade.
weight: 34
---

Comece pela execução atual. Confira a coluna `STEP` antes de consultar logs. Use `--node` com o `NODE_ID` exato se os nomes se repetirem. Mantenha toda a saída privada.

```bash
kubectl iacstack list -n platform-system
kubectl iacstack status manual-approval-security-group -n platform-system
kubectl iacstack steps manual-approval-security-group -n platform-system
kubectl iacstack artifacts manual-approval-security-group -n platform-system
kubectl iacstack logs manual-approval-security-group -n platform-system --step plan
```

## Se algo falhar

| Sintoma | O que conferir |
|---|---|
| HTTP 500 ao ler `review.txt` | Confira a [Pod Identity no Argo Server]({{< relref "/docs/eks-labs/s3-setup" >}}#eks-reader-role) após associação e rollout. Repita a leitura da mesma revisão pendente. |
| `ExecutionFailed` | Use `steps` e `logs --step` na execução que falhou. Confira o primeiro erro do pod. |
| `AccessDenied` | Identifique a ação, a role e a chave. Confira `terraform.tfstate`, `terraform.tfstate.tflock` com `use_lockfile=true`, artefatos e tags do grupo separadamente. |
| `plan` retorna 401, 403 ou erro TLS | Confira validade do token, RBAC, certificado e acesso do servidor a `review.txt`. |
| `managedApproval: false` ou `approval gate does not match the recorded Workflow` | Confira o alias e o template. Pare se a execução usa o gate legado. Não altere o nó do Argo manualmente. |
| Falha no claim | Confira a RoleBinding `iacstack-sg-claim` em `platform-system`. Ela deve apontar para `argo-workflows/iacstack-aws-sg`. |
| Intenção inválida | Alinhe runner, plugin e chart à mesma release aprovada. Confira o suporte a `intent.runRequest`. |

Para CA privada, defina `CURL_CA_BUNDLE` com o caminho do certificado confiável. Mantenha a verificação TLS. Apenas a role dedicada do Argo Server deve buscar `review.txt` para revisores. Evite expor o plano no status do Workflow ou nos logs. Se o digest falhar, pare e refaça a [revisão]({{< relref "/docs/eks-labs/s3" >}}#review) só após corrigir a divergência.

## Limites de permissão e homologação {#least-privilege}

A [política do runner](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-s3.json) pressupõe bucket novo e privado com SSE-S3, uma stack e o workspace padrão do Terraform. Compartilhar a role expõe todas as execuções deste lab. Restrinja quem pode enviar Workflows e usar a ServiceAccount.

- O [Terraform](https://developer.hashicorp.com/terraform/language/backend/s3) lê e grava `states/manual-approval-security-group/terraform.tfstate`. Só o arquivo `.tflock` permite exclusão. Nunca remova manualmente um lock ativo.
- O [Argo](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/) usa região fixa e mantém os artefatos. O runner lê e grava `validated-source.tgz`, `workspace.tgz`, `plan.txt` e `review.txt` em `artifacts/aws-sg/<UID do workflow>/`. A role do servidor só lê revisões.
- A [listagem do S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/amazon-s3-policy-keys.html) é limitada por prefixo. Um [403 no HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) pode ocultar um objeto ausente. Confira a chave e a role antes de alterar permissões. Outro tipo de criptografia exige revisão separada da chave e das permissões.

O lab no EKS confirmou criação, revisão pela CLI, aprovação, correção da tag e destroy. Contenção de lock, rejeição e negativas fora dos prefixos, da VPC e das tags permitidas ainda exigem testes com recursos descartáveis. Nunca teste no estado de produção.
