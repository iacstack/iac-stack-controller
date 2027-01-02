---
title: Atualização e desinstalação com Helm
description: Atualize ou reverta o controller e preserve as IaCStacks e o state.
weight: 17
---

## Antes de atualizar para a 0.9.2 {#upgrade-092}

Em instalações novas, os sete recursos básicos e Composition opcional usam `v1beta1` para gravação. O Helm não atualiza CRDs existentes automaticamente. Confira `status.storedVersions`, clientes e políticas de admissão antes de planejar a mudança. O novo padrão não converte objetos antigos. Preserve as duas versões servidas e o histórico. Não reinstale CRDs somente alpha sobre dados beta. [Decisão e limites](https://github.com/iacstack/iac-stack-controller/blob/v0.9.2/docs/adr/0043-beta-new-installations.md).

Os procedimentos abaixo são históricos.

## Da v0.9.0 para a v0.9.1 {#upgrade-091}

1. **Atualize primeiro a [CLI v0.9.1]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) e os outros leitores.** A CLI nova reconhece as duas versões. Em scripts, use `kubectl iacstack status NOME -n NAMESPACE -o json`. A tabela padrão mudou mesmo com pipes. Para consultar as chaves antigas, use `--legacy`.
2. **Atualize os CRDs antes do Controller.** Use os [schemas da v0.9.1](https://github.com/iacstack/iac-stack-controller/tree/v0.9.1/config/crd) e confira separadamente o CRD opcional se usa Composition. O Helm não atualiza automaticamente CRDs já instalados a partir de `crds/`.
3. **Atualize o Controller** com o chart e a imagem publicados, preservando os valores revisados. Confira o contexto, o namespace e o resultado de `kubectl iacstack version`. Esse comando confirma a CLI, não a imagem em execução no cluster.
4. **Confira uma Stack existente.** [Leia os status da v0.9.1]({{< relref "/docs/reference/operator-cli#operational-status" >}}). Se o resumo estiver ausente, não inicie outra execução só para preenchê-lo. Confira a geração observada e as evidências no [guia de migração e rollback](https://github.com/iacstack/iac-stack-controller/blob/v0.9.1/docs/operational-status-v0.9.1.md#migration-and-rollback).

Os passos abaixo são para instalações anteriores.

[Controller v0.9.0 · Retorno protegido à 0.8.7]({{< relref "/docs/platform-090/installation" >}})

**v0.8.5** Use a mesma versão para o controller, o chart, o plugin e o runner. Para instalações novas, use o [guia de instalação]({{< relref "/docs/getting-started/helm" >}}).

## Atualize da v0.8.0 para a v0.8.5

Mantenha os workflows existentes até verificar a atualização. Para compor stacks, aplique os CRDs da 0.8.5 e atualize o controller antes de habilitar `outputs`, `inputRefs` ou `executionData`. Use um runner compatível e fixe a revisão dos scripts que coletam os resultados. A coleta de dados de execução exige ativação explícita no workflow.

Teste a reversão antes de ativar a composição. A versão 0.8.0 não resolve referências entre stacks. Se já houver referências ou execuções que dependam dos novos campos, interrompa novas tentativas e mantenha o leitor compatível até concluir a migração. O rollback do Helm não reverte os CRDs nem o state.

As duas versões usam **sete** recursos com escopo de namespace. Atualize os schemas no lugar antes do Helm. O catálogo dispensa outro CRD. Comece com as integrações estáticas atuais e o mesmo escopo de observação. Habilite perfis nativos e checagens periódicas somente leitura separadamente após a migração.

### 1. Confira a release e interrompa novas solicitações

Defina `NAMESPACE` e `RELEASE_NAME` de acordo com a instalação. Em `CHART_PACKAGE`, informe o arquivo local do chart verificado. Em `REVIEWED_VALUES`, informe o arquivo completo de valores revisados. Confira cluster, revisão, digest da imagem, escopo e autorização. Guarde valores atuais e state do backend em local privado.

```bash
kubectl config current-context
helm history "$RELEASE_NAME" -n "$NAMESPACE"
helm show chart "$CHART_PACKAGE"
```

Aguarde o encerramento de tentativas, decisões e claims. Registre UIDs das stacks, vínculos das execuções, IDs dos recursos, chaves e linhagem do state. Mantenha template e runner atuais até encerrar a última tentativa. Nunca permita que dois controllers controlem a mesma stack.

Conserve os inputs existentes entre aspas quando forem strings. Mantenha restrições de escrita para que somente strings sejam enviadas enquanto houver componentes antigos. Libere [valores JSON nativos]({{< relref "/docs/reference/iacstack-api#json-inputs" >}}) só após conferir CRDs, controller, clientes, integrações e runners. Alterar o tipo pode mudar a identidade da intenção.

### 2. Confira os sete CRDs

O `helm show crds` do Helm 3.19 pode concatenar definições sem separadores. Extraia os arquivos individuais do chart verificado. Guarde os nomes e UIDs atuais para comparação.

```bash
STAGE="$(mktemp -d)"
tar -xzf "$CHART_PACKAGE" -C "$STAGE" iacstack-controller/crds
CRD_DIR="$STAGE/iacstack-controller/crds"
kubectl get -f "$CRD_DIR" -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
kubectl diff --server-side -f "$CRD_DIR"
```

O código 1 do diff indica diferenças. Pare em caso de erro ou conflito de propriedade. O responsável atual pelos CRDs deve aplicar os arquivos revisados no lugar com o gerenciador habitual. Nunca force a transferência nem apague e recrie CRDs. O upgrade do Helm ignora CRDs existentes.

Uma instalação pelo Helm 3 pode ter gravado a lista `spec.versions` inteira por atualização. Nesse caso, o apply no servidor pode encontrar conflito mesmo com a inclusão de um único campo. Confira `kubectl get crd iacstacks.iacstack.io --show-managed-fields -o yaml`. O responsável autorizado pode revisar a atualização da lista completa no próprio CRD usando UID e resourceVersion atuais como precondições. Antes de gravar, compare a simulação no servidor com o schema atual. Pare se houver mudanças alheias ao upgrade, edição concorrente ou responsável inesperado. Em um rollback compatível da aplicação, mantenha o schema atualizado.

```bash
kubectl wait --for=condition=Established --timeout=120s -f "$CRD_DIR"
kubectl get -f "$CRD_DIR" -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
kubectl explain iacstack.spec.reconciliation.driftCheckMode
```

Exija os UIDs originais e o schema atualizado. O novo campo opcional aceita `Reconcile` ou `ReadOnly`. Omiti-lo preserva o workflow normal com governança. A checagem periódica `ReadOnly` exige uma integração isolada de checagem. Sem essa capacidade a checagem fica bloqueada.

### 3. Atualize e confira

Preserve `workflows`, `defaultWorkflow`, ServiceAccounts e locais de armazenamento do state. O Helm substitui listas inteiras mesmo com `--reuse-values`. Alinhe qualquer digest de imagem explícito à release escolhida. O padrão é de duas réplicas e observação de todo o cluster.

```bash
helm upgrade "$RELEASE_NAME" "$CHART_PACKAGE" -n "$NAMESPACE" \
  --values "$REVIEWED_VALUES" --wait --timeout 5m
kubectl rollout status deployment/"$RELEASE_NAME" -n "$NAMESPACE"
```

Confirme imagem, UIDs das stacks, linhagem do state e recursos antes de reabrir as solicitações. Investigue execuções GitOps inesperadas. Um rollout do Helm sozinho não comprova a convergência da infraestrutura.

## Altere o perfil de execução

[Perfis nativos]({{< relref "/docs/getting-started/helm#rbac-and-namespaces" >}}) permitem a mantenedores confiáveis publicar templates compatíveis em um único namespace de execução por namespace de stacks sem outro upgrade do Helm. Para mudar o perfil ou o catálogo estático, encerre tentativas e revise a atualização do Helm. Um alias estático prevalece sobre o mesmo nome nativo. Evite redirecionamento acidental ao mudar ou remover aliases.

## Reverta apenas se houver compatibilidade

Interrompa novos pedidos e confira todos os namespaces observados. **Não volte à v0.6.0 com referências nativas ou drift somente leitura em uso.** O controller antigo pode iniciar uma reconciliação normal em um horário reservado à detecção. Primeiro restaure os vínculos estáticos compatíveis e suspenda os agendamentos afetados por meio de migração revisada. Se houver dúvida sobre tentativa, concessão, aprovação, backend ou schema, corrija com uma versão compatível mais nova.

Antes de publicar Pipelines com [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}), confira se o nome reservado `iacstack-contract-role` já aparece em definições antigas. Atualize controller e leitores antes dos produtores. Para reverter, drene tentativas e restaure Pipelines literais compatíveis e seus digests. Preserve os vínculos e o histórico necessário. Uma execução marcada não pode ser reinterpretada pelo perfil anterior.

### Confira os inputs persistidos antes do rollback {#legacy-inputs}

Após encerrar as tentativas, **congele todas as gravações**, inclusive GitOps, clientes da API, produtores de pedidos e controllers. Faça um backup protegido e restaurável dos CRs com status, CRDs, valores da release e state. Mantenha o bloqueio durante a verificação e a transição. A lista de vários tipos de recurso não é um snapshot atômico.

Execute da árvore de código revisada da v0.8.5 com Python 3 e permissão para listar os dois tipos em todos os namespaces. O verificador lê a lista JSON localmente. Mantenha os dados brutos fora do terminal e dos logs de CI. Se a evidência estiver incompleta ou indisponível, pare.

```bash
set -eo pipefail
kubectl get iacstacks,iacstackrunrequests -A -o json | python3 tests/acceptance/check_legacy_inputs.py
```

O teste inclui `spec.inputs`, enums, `spec.runtimeOverrides`, `status.execution.intent`, `status.execution.baseIntent` e `status.deletionIntent`. Confira o inventário por namespace e UID. O verificador não comprova a abrangência do RBAC do leitor.

Pare se houver erro ou qualquer valor que não seja string nos inputs, nas opções de enum, nos overrides de RunRequest ou nos snapshots retidos, inclusive em status e pedidos encerrados. Alterar a spec atual não torna snapshots antigos legíveis. Preserve status, pedidos imutáveis e evidências. Não converta dados em texto para passar no teste. Se a versão anterior não conseguir ler os recursos, corrija com uma versão compatível mais nova. O teste só cobre inputs. Mantenha os schemas atualizados e bloqueie novas gravações incompatíveis enquanto houver leitores antigos.

Escolha a revisão compatível exata em `helm history`. Mantenha os sete CRDs com os schemas atualizados. O Helm restaura a configuração do controller. Esse rollback preserva os efeitos no provedor e o state.

```bash
helm history "$RELEASE_NAME" -n "$NAMESPACE"
read -rp 'Revision: ' REVISION
helm rollback "$RELEASE_NAME" "$REVISION" -n "$NAMESPACE" --wait --timeout 5m
kubectl get -f "$CRD_DIR" -o custom-columns=NAME:.metadata.name,UID:.metadata.uid
```

Repita as verificações de identidade, vínculo e state. Confirme a compatibilidade de novo antes de restaurar a release mais nova.

## Desinstalação e retenção

Conclua os destroys com governança e confira seus efeitos enquanto controller e runners estão disponíveis. Preserve evidências do motor, logs e artefatos antes de expirar a retenção. `Retain` mantém a infraestrutura gerenciada. Os custos podem continuar.

```bash
helm uninstall "$RELEASE_NAME" -n "$NAMESPACE" --wait
kubectl get crd iacstacks.iacstack.io
```

Preserve os CRDs, os namespaces de stacks e os volumes de state de stacks que possam ser retomadas.
