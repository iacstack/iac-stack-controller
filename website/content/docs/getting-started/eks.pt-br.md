---
title: Exemplo de integração Amazon EKS
description: Use o mesmo controller Kubernetes-native com integrações AWS no runner.
weight: 20
---

EKS é um possível ambiente de execução, não uma dependência do controller. Comece pela [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}) num EKS existente isolado e execute primeiro o exemplo de ConfigMap. O chart, CRD IaCStack, WorkflowTemplate e CLI são os mesmos. O lab ConfigMap usa backend Kubernetes e não precisa de role AWS no runner.

## O que muda para gerenciar infraestrutura AWS?

| Aspecto | Exemplo EKS |
| --- | --- |
| Controller | Mesmo Helm Chart e RBAC Kubernetes |
| Identidade de execução | ServiceAccount dedicada ao workflow associada a IAM role de menor privilégio por EKS Pod Identity ou IRSA |
| State | Backend S3 existente configurado pelo workflow, com locking suportado e acesso restrito à chave |
| Workspace | StorageClass apropriada (por exemplo EBS CSI) ou artifacts Argo em S3 configurados |
| Conectividade | Git, registries de imagens/providers, API Kubernetes e endpoints AWS necessários |
| Governança | Mesmo contrato de plan, política, aprovação, claim e verificação |

Para o lab com PVC, confirme StorageClass dinâmica padrão e capacidade suficiente. EKS Auto Mode e EBS CSI padrão usam provisioners diferentes; siga o setup de storage adequado ao cluster. PVC pode gerar custos AWS.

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

## Aceite antes de aplicar

Use conta sandbox e chave de state isolada. Confira principal/conta AWS efetivos, região, locking, conectividade do provider, plan e política. Teste criação, atualização, no-change, drift externo e teardown de recurso pequeno aprovado, verificando exclusão e custos. Esse ciclo de vida AWS ainda não foi executado no aceite da release. O exemplo não certifica integração EKS.

[AWS EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html) · [Associação IAM role](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) · [Storage EBS CSI](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html) · [Runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}) · [CLI de execução]({{< relref "/docs/reference/execution-cli" >}})
