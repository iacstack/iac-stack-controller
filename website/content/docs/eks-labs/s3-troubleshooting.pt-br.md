---
title: Lab avançado com S3 – Diagnostique o laboratório manual do EKS
description: Localize falhas e confira acesso ao claim, integridade do plano e identidade.
weight: 34
---

Comece pela execução atual. Confira a coluna `STEP` antes de consultar logs. Use `--node` com o `NODE_ID` exato se os nomes se repetirem. Mantenha toda a saída privada.

```bash
kubectl iacstack list -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack artifacts "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

## Se algo falhar

| Sintoma | O que conferir |
|---|---|
| `ExecutionFailed` | Use `steps` e `logs --step` na execução que falhou. Confira o primeiro erro do pod. |
| `AccessDenied` | Identifique a ação, a role e a chave. Confira `terraform.tfstate`, `terraform.tfstate.tflock` com `use_lockfile=true`, artefatos e tags do grupo separadamente. |
| `plan` retorna 401, 403 ou erro TLS | Confira validade do token, RBAC, certificado e acesso do servidor a `review.txt`. |
| `managedApproval: false` ou `approval gate does not match the recorded Workflow` | Confira o alias e o template. Pare se a execução usa o gate legado. Não altere o nó do Argo manualmente. |
| Falha no claim | Confira a RoleBinding `iacstack-sg-claim` em `platform-system`. Ela deve apontar para `argo-workflows/iacstack-aws-sg`. |
| Intenção inválida | Alinhe runner, plugin e chart à mesma release aprovada. O runner v0.4 não lê `intent.runRequest`. |

Para CA privada, defina `CURL_CA_BUNDLE` com o caminho do certificado confiável. Mantenha a verificação TLS. Apenas a role dedicada do Argo Server deve buscar `review.txt` para revisores. Evite expor o plano no status do Workflow ou nos logs. Se o digest falhar, pare e refaça a [revisão]({{< relref "/docs/eks-labs/s3" >}}#review) só após corrigir a divergência.

## Privilégio mínimo para produção {#least-privilege}

Restrinja a role do runner aos recursos usados pela stack. O [exemplo de política](https://github.com/iacstack/iac-stack-controller/blob/86a2dcd60cee34e6fb7acea61059d04a92992c97/website/static/examples/eks-lab/sg-permissions.json) cobre vários laboratórios e precisa de ajustes e validação no EKS. Retire as permissões de Direct. Limite a listagem do S3 aos prefixos necessários, leitura e escrita do state à chave da stack, exclusão ao arquivo `.tflock` e acesso aos artefatos a `artifacts/aws-sg/`. O leitor do Argo Server só precisa do texto de revisão. Desassocie as duas políticas FullAccess antes de validar o escopo reduzido.

Teste com uma role restrita e separada. Valide a chave de state, contenção e liberação do lock, gravação e leitura de artefatos, tags de EC2 e limpeza. Confirme negativas fora dos caminhos, da VPC e das tags previstas. Revise a reutilização de tags em outros grupos e restrinja eventual acesso ao KMS à chave necessária. [Boas práticas do IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
