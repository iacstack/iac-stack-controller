---
title: Atualização e desinstalação com Helm
description: Atualize ou reverta o controller e preserve as IaCStacks e o state.
weight: 17
---

Use o [guia de instalação]({{< relref "/docs/getting-started/helm" >}}) para instalar o controller. Versione os valores da release. O chart gera um ConfigMap imutável a partir desses valores e recria os Pods do controller quando a configuração muda.

## Atualize o controller e o CRD

Para atualizar da alpha.2 para a v0.1.0, siga a [migração específica das CRDs em Troubleshooting]({{< relref "/docs/operations/troubleshooting#upgrade-alpha2-alpha3" >}}).

Na atualização da v0.1.0 para a v0.1.1, as CRDs do chart não mudaram. Pule a atualização manual das CRDs e siga direto para o `helm upgrade` com seus valores. Os [testes de upgrade em Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/49851679971) passaram com Terraform e OpenTofu e confirmaram a preservação das stacks e do state do backend.

1. Inspecione as stacks e os workflows ativos. Deixe as tentativas em andamento terminarem antes de mudar aliases, WorkflowTemplates, ServiceAccounts ou o contrato. Guarde a versão do chart, os valores e a revisão atual do CRD para recuperação.
2. Leia as notas da release de destino e guarde as definições das stacks e o state existente. Se o schema do CRD mudar, revise a compatibilidade e aplique o manifesto da versão de destino explicitamente. Em GitOps, deixe a aplicação responsável pelo CRD sincronizá-lo primeiro.
3. Atualize o chart com a versão escolhida e seus valores. Confira o rollout e as condições de uma stack existente.

Depois de escolher a versão e preparar seu `values.yaml`, faça a atualização manual em `platform-system` assim:

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.1.1
```

Execute o bloco abaixo apenas se a release exigir atualização das CRDs.

```bash
helm show crds "$CHART" --version "$CHART_VERSION" > iacstack-crd.yaml
kubectl apply --server-side -f iacstack-crd.yaml
```

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values values.yaml --wait --timeout 4m
kubectl -n platform-system get iacstack
```

O Helm instala o CRD numa instalação nova e preserva um CRD já existente. Se outra aplicação gerencia o CRD, passe `--skip-crds` na instalação. [Ciclo de vida de CRDs no Helm](https://helm.sh/docs/topics/charts/#limitations-on-crds)

## Reverta a release

Use `helm history iacstack-controller -n platform-system` para identificar a revisão anterior compatível. Para restaurar a revisão 1, por exemplo:

```bash
helm rollback iacstack-controller 1 --namespace platform-system --wait --timeout 4m
kubectl -n platform-system get iacstack
```

O rollback do Helm restaura o controller e sua configuração. O schema do CRD e o state do Terraform ou do OpenTofu continuam nas revisões atuais. Confira a compatibilidade do schema antes de reverter o controller. Se o controller foi instalado com Kustomize, planeje a transferência do Deployment e do RBAC para o Helm. Mantenha um único controller ativo para o namespace observado e preserve o CRD, as stacks e o state do backend.

## Desinstale o controller

Conclua os workflows ativos e decida o destino das stacks antes de desinstalar. Se uma stack usa `Destroy`, conclua e verifique a remoção enquanto o controller e o workflow compatíveis ainda estiverem em execução. O comando abaixo remove os componentes da release Helm.

```bash
helm uninstall iacstack-controller --namespace platform-system --wait
kubectl get crd iacstacks.iacstack.io
kubectl -n platform-system get iacstack
```

O CRD, as stacks restantes, o state e os recursos gerenciados pelos workflows são preservados. Mantenha o CRD e o namespace das stacks para retomar ou inspecionar essas stacks mais tarde.
