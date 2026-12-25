---
title: Atualização e desinstalação com Helm
description: Atualize ou reverta o controller e preserve as IaCStacks e o state.
weight: 17
---

Use o [guia de instalação]({{< relref "/docs/getting-started/helm" >}}) para instalar o controller. Versione os valores da release. O chart gera um ConfigMap imutável a partir desses valores e recria os Pods do controller quando a configuração muda.

## Registre ou altere um alias de workflow

A lista `workflows` dos values é o catálogo na release atual. Aplicar um WorkflowTemplate não registra um alias. Inclua a entrada revisada no arquivo completo de values versionado, preserve as demais entradas e o default e siga o procedimento de upgrade da versão instalada. Não dependa de `--reuse-values` para mesclar listas. Mudanças na configuração recriam os Pods do controller; conclua execuções ativas antes. Restrinja alterações do catálogo aos mantenedores confiáveis da plataforma. O registro dinâmico separado e opt-in é uma evolução proposta, não um CRD publicado nem um mecanismo disponível de hot reload.

## Atualize da v0.5.0 para a v0.6.0

Use um ambiente isolado. Valide o pacote local do chart, o digest da imagem do controller, o plugin e o runner correspondentes. Defina `CHART_PACKAGE` com o caminho do arquivo e `REVIEWED_VALUES` com os valores revisados completos. Use `NAMESPACE` e `RELEASE_NAME` da instalação atual. Confira o contexto, o histórico da release e quem gerencia os campos dos CRDs. Em cluster novo, instale primeiro o motor escolhido. O Helm pode instalar os sete CRDs na primeira instalação. O chart do controller não instala o motor externo.

Antes de atualizar, interrompa novas escritas, conclua tentativas ativas e salve os valores e o state. Registre UIDs, vínculos e linhagem. Mantenha os quatro CRDs existentes e inclua Claim, RetryRequest e CheckRequest. Inspecione o pacote antes de modificar o cluster.

O Helm 3.19 pode concatenar os CRDs sem separar os documentos no comando `helm show crds`. Preserve os arquivos individuais do pacote verificado.

```bash
: "${CHART_PACKAGE:?}" "${REVIEWED_VALUES:?}" "${RELEASE_NAME:?}" "${NAMESPACE:?}"
helm show chart "$CHART_PACKAGE"
STAGE="$(mktemp -d)"
tar -xzf "$CHART_PACKAGE" -C "$STAGE" iacstack-controller/crds
CRD_DIR="$STAGE/iacstack-controller/crds"
kubectl diff --server-side -f "$CRD_DIR"
```

O código 1 do diff indica diferenças. Investigue erros e conflitos de propriedade antes de continuar. Aplique os sete arquivos de `$CRD_DIR` **no lugar**, com o gerenciador atual de CRDs. Evite transferir propriedade à força. O Helm não atualiza os CRDs durante o upgrade. Verifique os sete antes de atualizar o controller.

```bash
kubectl wait --for=condition=Established --timeout=120s \
  crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io \
  crd/iacstackreconcilerequests.iacstack.io crd/iacstackrunrequests.iacstack.io \
  crd/iacstackclaims.iacstack.io crd/iacstackretryrequests.iacstack.io \
  crd/iacstackcheckrequests.iacstack.io
helm upgrade "$RELEASE_NAME" "$CHART_PACKAGE" --namespace "$NAMESPACE" \
  --values "$REVIEWED_VALUES" --wait --timeout 5m
```

Confira o UID da stack, a chave e a linhagem do state, a identidade dos recursos e o resultado observado antes de liberar novos pedidos. Considere rollback apenas em repouso e com compatibilidade comprovada entre aliases e binário anterior. Mantenha os sete CRDs. O rollback do Helm não desfaz mutações no provedor nem faz a v0.5.0 aplicar controles da v0.6.0. Se houver dependência de claim novo, decisão pendente, janela, checagem ou Tekton, pare e planeje a recuperação com uma versão compatível. [Limites de migração]({{< relref "/docs/reference/qualification-v060" >}}).

## Atualização histórica da v0.4.0 para a v0.5.0

Leia as [notas da v0.5.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.5.0) e a [política de compatibilidade](https://github.com/iacstack/iac-stack-controller/blob/main/RELEASE_PROCESS.md#contract-compatibility-policy). O Helm não atualiza CRDs já instalados no cluster. Esta versão usa **quatro CRDs**: IaCStack, IaCStackApproval, IaCStackReconcileRequest e IaCStackRunRequest.

1. Conclua as tentativas ativas antes de mudar controller, aliases, templates ou versões dos runners. Guarde a revisão do chart, os valores, as definições das stacks e o backup do state no backend. Registre a UID de uma stack existente e preserve seu namespace, identidade do backend e chave do state.
2. Aplique os quatro CRDs do **tag v0.5.0 no lugar** e espere que todos estejam Established. Nunca apague/recrie CRD ou stack para atualizar. Se GitOps ou outro gerenciador já é responsável pelos CRDs, deixe esse responsável aplicar primeiro os mesmos manifestos do tag; não force conflitos de propriedade.
3. Atualize o chart reutilizando os valores. Preserve aliases, templates, ServiceAccounts e escopo de watch. Os padrões continuam **duas réplicas** e **controller.watchAllNamespaces: true**; uma instalação intencionalmente restrita mantém seu override explícito.

O exemplo atualiza a release existente em `platform-system`. Troque `hello-stack` por uma stack que você já possui. Mantenha o backup de valores privado e revise-o antes de usar.

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.5.0
STACK=hello-stack
STACK_UID=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.metadata.uid}')
helm get values iacstack-controller -n platform-system -o yaml > values.yaml
```

Este exemplo de CRDs gerenciados pelo Helm também precisa de `jq`. Confirme que `helm` é responsável por `spec.versions` em cada CRD existente; o quarto pode estar ausente na v0.4.0. Se GitOps ou outro gerenciador é responsável por um CRD, pare e use a trilha desse responsável. O nome do field manager registra propriedade, não concede permissão Kubernetes adicional.

```bash
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io \
  iacstackreconcilerequests.iacstack.io iacstackrunrequests.iacstack.io \
  --ignore-not-found --show-managed-fields -o json |
  jq -e '
    [.items[].metadata.name] as $names |
    ($names | index("iacstacks.iacstack.io") != null) and
    ($names | index("iacstackapprovals.iacstack.io") != null) and
    ($names | index("iacstackreconcilerequests.iacstack.io") != null) and
    all(.items[]; any(.metadata.managedFields[]?;
      .manager == "helm" and .fieldsV1["f:spec"]["f:versions"] != null))' || {
    printf '%s\n' 'CRD owner is not verified as helm; use the existing CRD manager.' >&2
    exit 1
  }
```

Aplique os manifestos publicados dos CRDs **antes** do `helm upgrade`:

```bash
CRD_BASE=https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.5.0/charts/iacstack-controller/crds
kubectl apply --server-side --field-manager=helm \
  -f "$CRD_BASE/iacstack.yaml" \
  -f "$CRD_BASE/approval.yaml" \
  -f "$CRD_BASE/reconcile-request.yaml" \
  -f "$CRD_BASE/run-request.yaml"
kubectl wait --for=condition=Established --timeout=120s \
  crd/iacstacks.iacstack.io crd/iacstackapprovals.iacstack.io \
  crd/iacstackreconcilerequests.iacstack.io crd/iacstackrunrequests.iacstack.io
```

O comando abaixo atualiza a imagem do controller para v0.5.0 e limpa um pin antigo de digest. Se sua política exige digest, substitua o valor vazio de `image.digest` pelo digest v0.5.0 verificado na release. Mantenha os demais valores salvos e os cadastros dos aliases.

```bash
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --reuse-values --values values.yaml \
  --set-string image.tag=v0.5.0 --set-string image.digest="" --wait --timeout 4m
test "$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl -n platform-system get iacstack "$STACK"
```

Confira o rollout, o status da stack existente e a mesma identidade/chave do state no backend. As imagens dos runners pertencem aos seus WorkflowTemplates: atualize esses pins separadamente quando necessário, sem editar uma tentativa ativa. Pedidos OnDemand individuais precisam de Controller, CRDs e CLI do runner compatíveis com v0.5.0. A [referência de RunRequest]({{< relref "/docs/reference/run-requests" >}}) descreve esse contrato opt-in.

Numa instalação nova, o Helm instala os CRDs do chart selecionado. Se outra aplicação é responsável por eles, deixe que ela aplique os quatro primeiro e use `--skip-crds` na instalação com Helm. [Ciclo de vida de CRDs no Helm](https://helm.sh/docs/topics/charts/#limitations-on-crds).

### Caminhos anteriores

Os schemas da v0.3.0 → v0.4.0 não mudaram. Os [testes históricos de upgrade v0.1.0 → v0.1.1 em Kind](https://github.com/iacstack/iac-stack-controller/actions/runs/49851679971) verificaram os dois motores e a preservação de stacks e state; eles não substituem o aceite da v0.5.0.

Na v0.2.0 → v0.3.0, defina `controller.watchAllNamespaces: false` explicitamente para manter o escopo antigo. Preserve `controller.stackNamespace`, aliases com namespace fixo e o backend de state. Não deixe dois controllers observarem a mesma stack nem mova stack/backend apenas para habilitar watch de cluster.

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
