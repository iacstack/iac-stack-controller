---
title: EKS · Pré-requisitos de acesso e armazenamento
weight: 31
---

Use este guia com o [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}). Mantenha a mesma sessão Bash. O operador precisa instalar o chart e os CRDs, consultar o cluster e o bucket e ter `eks:CreatePodIdentityAssociation` e `iam:PassRole` para associar a role. Só o exemplo opcional de criação exige gerenciar a role.

## EKS Pod Identity {#eks-identity}

Use EKS Auto Mode ou instale o [Pod Identity Agent](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html) nos nós Linux. Confirme acesso a GitHub, GHCR, registros de imagens e provedores, STS, S3 e, opcionalmente, SQS. Na verificação abaixo, o nome do motor vem do passo 2.

```bash
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" \
  --namespace "$ENGINE_NS" --service-account iacstack-runner \
  --query 'associations[].associationId'
```

Se encontrar uma associação, substitua `EXISTING_ID` e confira a role. Se divergir, pare. Preserve associações preexistentes.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id EXISTING_ID --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## Role do runner {#eks-runner-role}

A [relação de confiança](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html) usa `sts:AssumeRole` e `sts:TagSession` com as tags do ARN do cluster, namespace e ServiceAccount. O [JSON do passo 4]({{< relref "/docs/eks-labs/s3" >}}#step-4) é um modelo. Não substitua a confiança de uma role compartilhada.

- **Estado** — permita listar o bucket e ler e gravar o estado em `states/`. Permita criar, ler e excluir o lock `.tflock`. Para SSE-KMS, confira também a política da chave e as permissões de criptografia, descriptografia e geração de chave de dados.
- **Recursos** — permita criar, consultar e excluir o bucket de exemplo, gerenciar tags e o bloqueio de acesso público. Para o exemplo opcional, permita gerenciar filas SQS e tags. O operador precisa consultar o bucket e alterar as tags para testar o drift.
- **Outros módulos** — ajuste as permissões para os recursos desejados. `PowerUserAccess` é amplo e não garante operações do IAM como `iam:PassRole` para uma EC2 com instance profile. SCPs, limites e políticas dos recursos continuam valendo.

## Bucket de estado {#eks-bucket}

Use a mesma região do cluster. Na consulta de localização, `None` significa `us-east-1`. Confirme `Enabled`, quatro valores `true` e criptografia. Não altere um bucket compartilhado para executar o laboratório.

```bash
aws s3api get-bucket-location --bucket "$STATE_BUCKET" --expected-bucket-owner "$(aws sts get-caller-identity --query Account --output text)"
aws s3api get-bucket-versioning --bucket "$STATE_BUCKET" --query Status
aws s3api get-public-access-block --bucket "$STATE_BUCKET"
aws s3api get-bucket-encryption --bucket "$STATE_BUCKET"
```

## Volume de trabalho {#eks-manifests}

Use uma StorageClass padrão privada, com provisionamento dinâmico de volumes ReadWriteOnce. Confira o CSI e o agendamento na mesma zona. O runner precisa escrever como UID/GID 10001. Para Tekton com EBS, valide `fsGroup: 10001` no pod template da plataforma se o volume não permitir escrita. O volume por execução guarda checkout, provider e plano. O estado durável fica no [backend S3](https://developer.hashicorp.com/terraform/language/backend/s3).
