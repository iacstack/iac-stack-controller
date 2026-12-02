---
title: Integração Amazon EKS
description: Use o mesmo controller Kubernetes-native com integrações AWS no runner.
weight: 30
---

**Primeira execução de Terraform na AWS:** [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs" >}}) → [1. Apply direto de Security Group]({{< relref "/docs/eks-labs/direct-apply" >}}) → [2. Apply com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}) → [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}}).

EKS é um possível ambiente de execução, não uma dependência do controller. Comece pela [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) num EKS existente isolado e execute primeiro o exemplo de ConfigMap. O chart, CRD IaCStack, WorkflowTemplate e CLI são os mesmos. O lab ConfigMap usa backend Kubernetes e não precisa de role AWS no runner.

## O que muda para gerenciar infraestrutura AWS?

| Aspecto | Exemplo EKS |
| --- | --- |
| Controller | Mesmo Helm Chart e RBAC Kubernetes |
| Identidade de execução | ServiceAccount dedicada ao workflow associada a IAM role de menor privilégio por EKS Pod Identity ou IRSA |
| State | Backend S3 existente configurado pelo workflow, com locking suportado e acesso restrito à chave |
| Workspace e artifacts | Artifact repository Argo em S3; workspace temporário local ao Pod |
| Conectividade | Git, registries de imagens/providers, API Kubernetes e endpoints AWS necessários |
| Governança | Mesmo contrato de plan, política, aprovação, claim e verificação |

Para a integração AWS, prefira S3 tanto para state persistente quanto para artifacts entre steps; não é necessário PVC compartilhado. O tutorial genérico ConfigMap/PVC continua disponível em sandbox Kubernetes compatível, mas não é a arquitetura de referência para EKS.

## Exemplo: atribua identidade a um runner AWS

Ilustração de integração para EKS e IAM role existentes, não lab completo de provisionamento AWS. Use ServiceAccount dedicada no namespace de workflow, não a do controller. Configure previamente EKS Pod Identity Agent (quando necessário), trust e permissões da role. Substitua placeholders pelo seu sandbox e role aprovada.

```bash
aws eks update-kubeconfig --name YOUR_SANDBOX_CLUSTER --region YOUR_REGION
kubectl config current-context
kubectl -n argo-workflows create serviceaccount iacstack-aws
aws eks create-pod-identity-association \
  --cluster-name YOUR_SANDBOX_CLUSTER --region YOUR_REGION \
  --namespace argo-workflows --service-account iacstack-aws \
  --role-arn YOUR_APPROVED_ROLE_ARN
```

Registre alias que selecione WorkflowTemplate AWS confiável e essa ServiceAccount. Forneça RBAC de task results do Argo, leitura e claim restritos da stack quando habilitado e runner com suporte compatível do SDK/provider AWS. Não copie sem ajustes a allowlist de alvo ou backend Kubernetes do lab ConfigMap. Resolva conta, região e binding de backend reais, configure locking S3 e confira identidade antes de mutar. O runner oficial não inclui AWS CLI; adicione-a se os scripts precisarem.

## Arquitetura de referência de storage: S3

Use **dois buckets separados** (ou prefixes com governança independente), com permissões e políticas de retenção distintas. Os trechos assumem buckets existentes e credenciais do runner pela cadeia padrão do AWS SDK.

### State IaC persistente

```hcl
terraform {
  backend "s3" {
    bucket       = "YOUR_STATE_BUCKET"
    key          = "states/sandbox/example/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

Use chave exclusiva por stack, confira binding de conta/região/backend antes da execução, habilite versionamento e criptografia, bloqueie acesso público e restrinja IAM à chave do state e objeto de lock. O engine selecionado deve suportar locking nativo S3; não desabilite locking para contornar erros. Nunca aplique a expiração de artifacts ao state ativo.

### Artifacts efêmeros do workflow

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: iacstack-artifact-repositories
  namespace: argo-workflows
data:
  aws-s3: |
    s3:
      bucket: YOUR_ARTIFACT_BUCKET
      endpoint: s3.amazonaws.com
      region: us-east-1
      useSDKCreds: true
```

```yaml
# In the AWS WorkflowTemplate spec:
artifactRepositoryRef:
  configMap: iacstack-artifact-repositories
  key: aws-s3
```

```yaml
# Plan template output (within templates):
outputs:
  artifacts:
    - name: workspace
      path: /workspace
      s3:
        key: "artifacts/{{workflow.uid}}/workspace.tgz"

# Apply template input (within templates):
inputs:
  artifacts:
    - name: workspace
      path: /workspace

# Apply step arguments:
arguments:
  artifacts:
    - name: workspace
      from: "{{steps.plan.outputs.artifacts.workspace}}"
```

São fragmentos de configuração, não workflow independente pronto para deploy. O plan publica workspace com chave exclusiva; os steps seguintes restauram o plano exato revisado no mesmo caminho, verificam hash e binding do alvo e obtêm claim antes de mutar. Preserve fonte, lock file de providers e metadados necessários à execução, mas exclua state, credenciais e arquivos não relacionados. Configure permissões de artifacts do executor pela identidade aprovada da ServiceAccount; valide upload e download separadamente. Use criptografia, acesso privado e expiração adequada à janela de aprovação e auditoria. Não expire um artifact com aprovação pendente.

Consulte [Workspace e artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}). O controller não lê nem armazena state ou plano binário.

## Aceite antes de aplicar

Use conta sandbox e chave de state isolada. Confira principal/conta AWS efetivos, região, locking, conectividade do provider, plan e política. Teste criação, atualização, no-change, drift externo e teardown de recurso pequeno aprovado, verificando exclusão e custos. Esse ciclo de vida AWS ainda não foi executado no aceite da release. O exemplo não certifica integração EKS.

[AWS EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html) · [Associação IAM role](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) · [Artifact repository S3 do Argo](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/) · [Backend S3 Terraform](https://developer.hashicorp.com/terraform/language/backend/s3) · [Backend S3 OpenTofu](https://opentofu.org/docs/language/settings/backends/s3/) · [Runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) · [CLI de execução]({{< relref "/docs/reference/execution-cli" >}})
