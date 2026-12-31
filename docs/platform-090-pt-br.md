# Guia do Controller v0.9.0

[English](platform-090-en.md) · [RFC 013](design/rfc-013-platform-intent.md) · [Amostras versionadas](../tests/contract/conformance/platform-v1/)

As duas extensões começam desligadas. Os sete recursos existentes continuam servidos em alpha e beta com armazenamento alpha. A composição opcional usa somente `iacstack.io/v1alpha1`.

[Release v0.9.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.0) · [Instale a CLI](../website/content/docs/platform-090/installation.pt-br.md) · [Confira o destino](../website/content/docs/platform-090/_index.pt-br.md) · [API](api-reference.md#optional-resources-and-projections-in-v090)

A validação em Kind combinou Argo e Tekton com Terraform e OpenTofu em recursos de teste. EKS e a integração com um portal real ficaram fora do ensaio. O chart no código ainda traz a versão 0.8.6. Confira a imagem e os valores efetivos antes da instalação.

## Preparação do ambiente

1. Salve as declarações atuais. Revise as alterações de schema e permissões antes de aplicar os [sete CRDs](../config/crd/) no destino de teste. Helm não atualiza CRDs existentes no upgrade. Use uma imagem da mesma revisão conferida.
2. Ative `outputContracts.enabled` para impacto granular, de forma independente. Liste em `outputContracts.checkerImages` apenas imagens de checker revisadas por digest. Preserve o isolamento das contas existentes. Reserve o prefixo `impact-` ao manager, proteja o status e mantenha os pedidos imutáveis durante a distribuição. Sem a política de composição, configure proteção equivalente na instalação.
3. Para composição, confirme Kubernetes 1.30+ com ValidatingAdmissionPolicy ativa. Instale separadamente o [CRD opcional](../charts/iacstack-controller/optional/iacstackcomposition.yaml). Confira colisões de nomes `iacsc-`, anotações `iacstack.io/composition-` e pais anteriores. Resolva objetos preexistentes antes de liberar acesso. Mantenha política, binding Deny e controlador até concluir a destinação dos objetos protegidos.
4. Fixe `configRevision` para cada configuração revisada, incluindo grants, projeções e integrações. O [exemplo de valores](../tests/contract/conformance/platform-v1/install.yaml) usa dados fictícios. Configure workflows reais que verifiquem o commit no checkout. Para Git montado, use `composition.volumes` e `composition.mounts` com o mesmo nome e mountPath absoluto. Monte os bytes exatos de `catalog/NOME/VERSÃO/template.yaml` sem links simbólicos. Em HTTPS, a raiz termina no commit completo. Restrinja egress, valide TLS e projete eventual token por origem via `credentialFile`. Mantenha as versões em uso disponíveis.
5. A plataforma publica um ConfigMap protegido por audience no namespace de instalação com o [índice público](../tests/contract/conformance/platform-v1/catalog.json) em `data["catalog.json"]`. Confira revisão, digest, parâmetros, IDs e dependências contra os bytes fixados. Nunca envie segredos como parâmetros. Ative eleição de líder. O líder atualiza `iacstack-capabilities` a cada minuto com validade de 180 segundos.
6. Antes do RBAC de submissão, teste grants positivos e negativos e confira a política viva, seu status e o binding. Cada grant associa `create`, `update`, `upgrade`, `delete` e `destroy` a `users` e/ou `groups`. No upgrade, confira as duas versões. A criação de filhas pelo manager depende de Roles nos namespaces habilitados. Restrinja GET dos ConfigMaps a nomes específicos. Conceda submissão, aprovação e operação por permissões distintas. Na perda da proteção, suspenda a entrada, audite o intervalo e exija readmissão controlada.

## Consulta e envio

Confira o contexto e os namespaces autorizados. Execute um comando por vez em um diretório privado vazio com Python 3 e a CLI correspondente. Pare no primeiro erro. Use um destino de teste já configurado com a oferta autorizada. Os commits e horários do [exemplo](../tests/contract/conformance/platform-v1/) são fictícios.

```sh
kubectl config current-context
export IACSTACK_INSTALLATION_NAMESPACE=platform
kubectl -n platform get configmap iacstack-capabilities -o jsonpath='{.data.capabilities\.json}'
```

Confira `iacstack.io/capabilities/v1`, `controllerVersion=v0.9.0`, revisão, `"history":"disabled"` e `readyUntil` válido nos próximos 180 s. Para o pedido, exija `composition=v1alpha1` e `catalog=v1`. Para o impacto, exija `outputContracts=v2`. Uma ausência, recusa ou expiração suspende o caminho afetado.

```sh
kubectl iacstack catalog list --catalog payments-public -n payments
kubectl iacstack catalog describe relational-database --version 1.0.0 --catalog payments-public -n payments
printf '%s\n' '{"size":"medium","dataClassification":"sensitive"}' > params.json
kubectl iacstack composition generate payments-db --template relational-database --version 1.0.0 --catalog payments-public --parameters-file params.json -n payments -o yaml > request.yaml
kubectl iacstack composition validate -f request.yaml --catalog payments-public -n payments
kubectl iacstack composition preview -f request.yaml --catalog payments-public -n payments -o json
kubectl create --dry-run=server --validate=strict -n payments -f request.yaml
```

A prévia `PublicSchema` verifica o pedido local. Compare `specDigest`, revisão e IDs lógicos com a [prévia esperada](../tests/contract/conformance/platform-v1/preview.json). O dry-run testa a admissão sem gravar. Em GitOps, envie o manifesto ao repositório e confira a revisão entregue e o objeto admitido. **Pule o CREATE direto.**

Somente para um destino direto autorizado, a operação seguinte pode iniciar trabalho real e gerar custos. Faça um único CREATE.

```sh
kubectl create --validate=strict -n payments -f request.yaml -o json > receipt.json
```

Com recibo completo, confira o destino, a spec admitida e a geração. Use o UID autenticado da entrega. Pare se estiver vazio ou divergir.

```sh
PARENT_UID=$(python3 -c 'import json; print(json.load(open("receipt.json"))["metadata"]["uid"])')
kubectl iacstack composition describe payments-db --uid "$PARENT_UID" -n payments -o json
```

Se perder a resposta ou receber 409, execute apenas a consulta abaixo. Mantenha pendente até correlacionar o UID e a spec com a entrega autenticada. Não adote pelo nome, troque de canal ou reenvie.

```sh
kubectl -n payments get iacstackcomposition payments-db -o json
```

`WaitingForRequest` exige um pedido OnDemand autorizado. Em `WaitingForApproval`, o revisor confere UID e plano atual da filha. Em `Partial`, confira quota, UIDs e gerações observadas. Em 403, consulte o operador sobre RBAC e grant. Em incerteza, preserve o recibo e confira o efeito antes de agir. Veja o [roteiro do banco e da cadeia web](../website/content/docs/platform-090/composition.pt-br.md).

## Impacto e consulta nativa

Em um exemplo independente, `network` publica `database_subnets` e `compute_subnets`. Esta parte da spec de `db` declara a dependência e o consumo tipado.

```yaml
dependsOn:
  - name: network
    checkOnOutputChange: true
    checkOutputKeys: [database_subnets]
inputRefs:
  subnets:
    stack: network
    output: database_subnets
```

Consulte a produtora e a projeção da consumidora. A CLI precisa listar stacks no namespace.

```sh
kubectl iacstack impact network --outputs -n payments -o json
kubectl -n payments get iacstack db -o jsonpath='{.status.dependencyImpactV2}'
```

Quando só mudar `database_subnets`, confira `Affected` em `db` e `Unchanged` no consumidor de `compute_subnets`. Um dependente de `db` fica em `Possible`. Confira o pedido exato antes de interpretar `Requested`. Ausência ou resultado parcial não comprova igualdade. [Limites e interpretação](../website/content/docs/platform-090/impact.pt-br.md).

```sh
kubectl iacstack status db -n payments -o json
kubectl iacstack history db -n payments -o json
```

Use `kubectl iacstack status db -n payments --sequence 2 -o json` somente se a sequência 2 estiver disponível. Após a coleta do nativo ou uma leitura negada, trate a evidência como indisponível. Telemetria externa é opcional, pode ter lacunas e não autoriza decisões. CLI e portal não garantem retenção.

## Operação e reversão

- Cada pai aceita 1–16 filhas e até 64 arestas locais. O conjunto nasce suspenso e só é liberado após releitura. Confira `status.nextAction`, geração observada, revisão, UIDs das filhas e condição Ready. Valem as regras de aprovação, execução, claim, locks e verificação de cada filha. OnDemand ainda exige pedido.
- DELETE do pai suspende e retém objetos, infraestrutura e custos. Para destruição explícita, envie uma atualização isolada e revisada com `spec.teardown={mode: Destroy, parentUID: <UID>, renderDigest: <status.renderDigest>}` sobre o pai Ready. Exige `allowDestroy`, todas as filhas Continuous com deletionPolicy Destroy e autorização própria. A operação é irreversível. Valide a resolução, dependentes, integrações e aprovações. A ordem é inversa, uma filha por vez. Em resultado incerto, inspecione. Nunca remova finalizer nem reverta destroy para forçar progresso.
- O filtro exige `checkOnOutputChange: true` e `checkOutputKeys` completo por aresta. A inscrição ampla segue V1. Alteração comprovadamente fora do filtro dispensa Check. Cobertura insuficiente só permite fallback com evento V1 independente e válido. Só consumidores diretos elegíveis recebem Check automático read-only. Descendentes são impactos possíveis.
- A execução vigente, o último desfecho necessário, aprovação, claim, Check e entrega permanecem. Não há janela cumulativa de tentativas. `history` nativo e `status --sequence` dependem de identidade, acesso e retenção do motor. Em capabilities/v1, emitir sempre a string `"disabled"` no campo `history`. Ler as capacidades separadamente.
- Antes de desligar, suspenda submissões, resolva operações e Checks, drene filtros e entregas pendentes e preserve a evidência necessária. Trate filhas retidas sob controle de mudança. Retire permissões e admissão por último. Não execute versão antiga sobre extensões ativas nem exclua CRDs para reverter.

## Migração e retorno suportado

Em instalações experimentais da 0.9, salve a evidência autorizada. Interrompa submissões, drene claims, Checks, cursores e pedidos, desligue o escritor histórico na versão antiga e pare o Controller. Preserve o schema legível até o responsável conferir as duas versões servidas, remover apenas os campos históricos sob autorização com pré-condições de UID e resourceVersion e verificar a ausência de resíduos. Pare em caso de conflito. Preserve execução atual, aprovação, controle de entrega, backend e state. Retire a configuração antiga `history` inclusive de valores herdados. Evite poda implícita, `--reuse-values` e exclusão de CRDs. Em upgrade direto da 0.8.7, aplique os CRDs revisados antes de ativar cada capacidade. A troca por si só não exige Apply.

No retorno suportado para 0.8.7, mantenha os CRDs atualizados e garanta exclusividade até a conclusão. Suspenda GitOps, portal e escritas manuais, resolva as operações e escale o Deployment do Controller a zero. Confirme a parada de todas as réplicas. Confira no inventário confiável o UID de kube-system, o contexto e o release. Use o chart 0.8.7 descompactado, previamente verificado e imutável e valores compatíveis com o mesmo namespace, UIDs, chaves, backend e perfis. Escolha um caminho privado novo fora do chart para o comprovante.

O comando seguinte **executa a troca** apenas se as duas leituras concordarem.

```sh
python3 scripts/downgrade-controller.py --exclusive --context "$CONTEXT" \
  --cluster-uid "$EXPECTED_KUBE_SYSTEM_UID" --namespace "$NAMESPACE" \
  --release "$RELEASE" --chart "$VERIFIED_087_CHART" --receipt "$NEW_PRIVATE_PATH" \
  < reviewed-087-values.yaml
```

O [preflight](../scripts/downgrade-controller.py) exige Deployment com o nome do release e visibilidade integral dos namespaces e versões servidas. Confere storage, identidade, versões de recurso e chart antes do Helm. Pai ativo, filha marcada, finalizer órfão, operação incerta, cursor pendente, estado ou filtro V2, resíduo experimental, erro de leitura ou mudança de revisão impedem a troca. Na recusa, mantenha o escritor compatível e resolva a causa. As leituras não bloqueiam escritores externos e não interceptam invocações independentes do Helm. Sem exclusividade, pare. Confira UIDs, linhagem e ausência de efeitos novos antes de reabrir as submissões. Se a resposta do Helm se perder, verifique o release ao vivo antes de agir.
