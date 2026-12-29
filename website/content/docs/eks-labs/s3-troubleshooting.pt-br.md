---
title: EKS · Diagnóstico
weight: 34
---

Confira o contexto, o estado da stack e os pods do motor escolhido no [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}).

```bash
kubectl config current-context
kubectl iacstack status bucket-stack -n iacstack-quickstart
kubectl iacstack steps bucket-stack -n iacstack-quickstart
kubectl get pods,pvc -n "$ENGINE_NS"
```

## Acesso e execução {#least-privilege}

- **Credenciais ausentes** — confira o agente, as tags de sessão e a [associação]({{< relref "/docs/eks-labs/s3-setup" >}}#eks-identity). O Pod Identity injeta `AWS_CONTAINER_CREDENTIALS_FULL_URI` e `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE` em pods novos. Não exponha seus valores.
- **AccessDenied** — confira a role, a política do bucket, a chave KMS e a conta. O runner precisa ler o estado e gerenciar o lock.
- **PVC pendente ou sem escrita** — confira a StorageClass padrão, o CSI e a permissão do UID 10001.
- **Plano indisponível** — verifique o acesso ao Workflow em `argo` ou ao Secret de revisão em `tekton`. Confirme o hash da Pipeline admitida em Tekton v1.20.0.
- **Aplicação incerta** — preserve os volumes, o estado e as versões. Verifique o recurso real antes de repetir a operação.
