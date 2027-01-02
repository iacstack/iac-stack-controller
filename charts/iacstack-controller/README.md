# IaC Stack Controller · Helm

For a fresh cluster, use the matching [CLI and release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.2), Helm 3 and kubectl. The default profile expects Argo Workflows in `argo`. Check your context first. For Tekton or a complete example, start with the [Quickstart](https://iacstack.io/docs/getting-started/quickstart/) instead.

Para um cluster novo, use a CLI da mesma versão, Helm 3 e kubectl. O perfil padrão pressupõe Argo Workflows em `argo`. Confira o contexto. Para Tekton ou um exemplo completo, siga o [Quickstart](https://iacstack.io/pt-br/docs/getting-started/quickstart/).

```bash
VERSION=v0.9.2
kubectl config current-context
kubectl iacstack version
kubectl get pods -n argo
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait
kubectl get pods -n iacstack-system
kubectl get crd iacstacks.iacstack.io
```

Expect ready Controller pods. Helm installs RBAC and seven core CRDs. Supply your own engine, runner permissions, workflow and state. Review [values](values.yaml) before configuring aliases and watch scope.

Espere os pods do Controller ficarem prontos. O Helm instala o RBAC e sete CRDs básicas. Prepare o motor, as permissões do runner, o workflow e o estado. Confira os [valores](values.yaml) para definir aliases e escopo.

## Composition

[English](https://iacstack.io/docs/getting-started/composition-kind/) · [Português](https://iacstack.io/pt-br/docs/getting-started/composition-kind/)

For this optional eighth API, extract the same package in an empty directory **before** enabling Composition. Configure the catalog, admission and grants as shown in the guide.

Para a oitava API opcional, extraia o mesmo pacote em uma pasta vazia **antes** de habilitar Composition. Configure catálogo, admissão e permissões conforme o guia.

```bash
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version "${VERSION#v}" --untar
kubectl create -f iacstack-controller/optional/iacstackcomposition.yaml
kubectl wait --for=condition=Established crd/iacstackcompositions.iacstack.io
```

## Existing clusters · Clusters existentes

All eight kinds use `iacstack.io/v1beta1` for new writes and serve `v1alpha1` for compatibility. Helm does not upgrade CRDs automatically. Review [storage and rollback](../../docs/adr/0043-beta-new-installations.md) before changing an existing cluster.

Os oito tipos gravam em beta e atendem alpha por compatibilidade. O Helm não atualiza as CRDs automaticamente. Confira `status.storedVersions` e preserve o histórico. Não reaplique CRDs somente alpha sobre dados beta.
