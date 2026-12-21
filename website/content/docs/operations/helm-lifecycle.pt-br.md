---
title: Atualização e desinstalação com Helm
description: Atualize ou reverta o controller e preserve as IaCStacks e o state.
weight: 17
---

Use o [guia de instalação]({{< relref "/docs/getting-started/helm" >}}) para instalar o controller. Versione os valores da release. O chart gera um ConfigMap imutável a partir desses valores e recria os Pods do controller quando a configuração muda.

## Atualize o controller e os CRDs

A [política de compatibilidade](https://github.com/iacstack/iac-stack-controller/blob/main/RELEASE_PROCESS.md#contract-compatibility-policy) explica qual caminho de upgrade é testado a cada release e como o projeto avisa sobre mudanças incompatíveis.

Da v0.3.0 para a v0.4.0, o schema dos CRDs não muda. Numa instalação v0.3.0 íntegra, preserve os CRDs, os valores Helm, os namespaces e o state; rode `helm upgrade` para o chart `0.4.0` e confirme uma stack existente. Se pinou a imagem do controller nos valores, atualize esse pin separadamente. Não habilite novos namespaces como efeito colateral da atualização.

Para atualizar da alpha.2 para a v0.1.0, siga a [migração específica das CRDs em Troubleshooting]({{< relref "/docs/operations/troubleshooting#upgrade-alpha2-alpha3" >}}).

Na atualização da v0.1.0 para a v0.1.1, as CRDs do chart não mudaram. Pule a atualização manual das CRDs e siga direto para o `helm upgrade` com seus valores. Os [testes de upgrade em Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/49851679971) passaram com Terraform e OpenTofu e confirmaram a preservação das stacks e do state do backend.

1. Inspecione as stacks e os workflows ativos. Deixe as tentativas em andamento terminarem antes de mudar aliases, WorkflowTemplates, ServiceAccounts ou o contrato. Guarde a versão do chart, os valores e a revisão atual do CRD para recuperação.
2. Leia as notas da release de destino e guarde as definições das stacks e o state existente. Se o schema do CRD mudar, revise a compatibilidade e aplique o manifesto da versão de destino explicitamente. Em GitOps, deixe a aplicação responsável pelo CRD sincronizá-lo primeiro.
3. Atualize o chart com a versão escolhida e seus valores. Confira o rollout e as condições de uma stack existente.

Na v0.3.0, instale ou atualize os três CRDs (`IaCStack`, `IaCStackApproval` e `IaCStackReconcileRequest`) do chart selecionado antes de atualizar o controller. Atualize os CRDs existentes no lugar; não apague nem recrie nenhum. Preserve o namespace das stacks e o state do backend. Se o GitOps já gerencia os CRDs, atualize por ele e espere que sejam estabelecidos, sem aplicar com outro gerenciador.

Para atualizar para a v0.4.0, use o `values.yaml` salvo para atualizar manualmente em `platform-system`:

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.4.0
```

Execute este bloco antes de `helm upgrade` somente se a instalação antiga precisar atualizar os CRDs. Se já existe um gerenciador dos CRDs, aplique os mesmos manifestos por ele. Não force conflitos de propriedade.

```bash
helm show crds "$CHART" --version "$CHART_VERSION" > iacstack-crd.yaml
kubectl apply --server-side -f iacstack-crd.yaml
kubectl wait --for=condition=Established --timeout=60s \
  crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io \
  crd/iacstackreconcilerequests.iacstack.io
```

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values values.yaml --wait --timeout 4m
kubectl -n platform-system get iacstack
```

Numa instalação nova, o Helm instala os CRDs incluídos no chart selecionado e mantém os CRDs que já existem. Se outra aplicação gerencia os CRDs, deixe que ela aplique primeiro todos os CRDs incluídos na versão selecionada. Depois, use `--skip-crds` na instalação com Helm. [Ciclo de vida de CRDs no Helm](https://helm.sh/docs/topics/charts/#limitations-on-crds)

Ao atualizar da v0.2.0 para a v0.3.0, defina `controller.watchAllNamespaces: false` explicitamente se quer manter o escopo anterior. Preserve `controller.stackNamespace`, aliases com `namespace` fixo, templates, ServiceAccounts e o state. Não deixe dois controllers observarem a mesma stack. Para adotar execução por domínio depois, instale os pré-requisitos do [guia de instalação]({{< relref "/docs/getting-started/helm" >}}) em cada namespace e valide uma stack de teste antes de migrar aliases. Não mova o CR nem troque o backend só para ativar o modo cluster.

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
