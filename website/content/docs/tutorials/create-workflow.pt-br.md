---
title: Crie seu próprio workflow
description: Crie um WorkflowTemplate do Argo com plan, aprovação e apply e conecte-o a uma IaCStack.
weight: 65
---

Você vai criar um WorkflowTemplate do Argo com três fases: **Plan → Aprovação → Apply**. Primeiro, o workflow prepara um plano. Depois, espera a decisão de quem revisa. Se a mudança for aprovada, aplica o mesmo plano e verifica o resultado.

## 1. Separe as responsabilidades

- **Argo Workflows** executa o grafo. Você define as etapas, a ordem, as condições e a pausa de aprovação no WorkflowTemplate.
- **IaC Stack** recebe a intenção, chama o workflow associado e acompanha os sinais do contrato. Quando configurado, concede autorização técnica à tentativa que ainda pode aplicar a mudança revisada.
- **Runner** implementa a lógica de cada etapa: resolve a origem, roda o engine, guarda o plano, aplica e comunica o resultado. Aqui ele usa OpenTofu num Kind descartável, sem credenciais de nuvem.

## 2. Leia o template de cima para baixo

Comece pelo cabeçalho. O YAML completo vem do template manual de referência; estes trechos são comentados e não substituem o arquivo.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: my-manual
  namespace: argo-workflows
spec:
  entrypoint: pipeline
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
      - name: runner-image
        value: ghcr.io/iacstack/iacstack-runner-opentofu:v0.2.0
      - name: approval-mode
        value: native
```

- `apiVersion` e `kind` declaram um **WorkflowTemplate do Argo**, não uma IaCStack. `metadata` dá nome e namespace ao objeto reutilizável. O nome não precisa ser igual ao alias.
- `spec.entrypoint: pipeline` aponta para o template inicial em `spec.templates`. Dentro dele, `steps` e `when` definem ordem e condições; não é o controller quem decide a sequência. **Plan** valida a origem, fixa a revisão e grava um plano binário. Plano sem mudanças retorna `NoChanges`. Se houver mudança, **Aprovação** pausa no nó Argo `approval`; rejeição ou timeout não chega ao apply. Em **Apply**, o workflow solicita autorização técnica, verifica e reivindica a permissão do plano exato, aplica o plano salvo e checa o resultado. As três fases incluem passos auxiliares explícitos no YAML.
- `spec.serviceAccountName` é a identidade dos Pods de execução. O alias é administrado pela plataforma e vincula a identidade permitida; quem cria a IaCStack não escolhe uma ServiceAccount privilegiada no CR.
- `spec.arguments.parameters` declara entradas do workflow. `intent` é o JSON entregue pelo controller. `runner-image`, `approval-mode` e os demais argumentos deste exemplo pertencem ao template, não ao contrato obrigatório.

O Argo transforma o `WorkflowTemplate` em um `Workflow` a cada execução. Cada lista externa de `steps` é um grupo sequencial; itens na mesma lista interna podem rodar em paralelo. Aqui o plano precisa terminar antes da decisão. O branch de apply só roda se o nó `approval` devolver `Approve`. Veja [parâmetros em etapas suspensas no Argo](https://argo-workflows.readthedocs.io/en/release-3.7/intermediate-inputs/).

```yaml
# Trecho do template review; consulte o arquivo completo para as demais condições.
steps:
  - - name: approval
      template: approval
  - - name: apply-approved
      template: apply-approved
      when: '{{steps.approval.outputs.parameters.approval}} == Approve'
```

Veja o trecho do template `plan` para entender como o Pod executa e devolve dados:

```yaml
      container:
        image: '{{workflow.parameters.runner-image}}'
        command: [bash]
        args: [/lab/scripts/plan.sh]
        env:
          - name: INTENT
            value: '{{workflow.parameters.intent}}'
        envFrom:
          - configMapRef: {name: iacstack-compose-settings}
        volumeMounts:
          - {name: lab-scripts, mountPath: /lab/scripts, readOnly: true}
          - {name: workspace, mountPath: /workspace}
      outputs:
        parameters:
          - name: resolved-source
            globalName: resolved-source
            valueFrom: {path: /tmp/resolved-source}
```

`spec.volumes` (`lab-scripts`) lê o ConfigMap de scripts. O Kustomize empacota os arquivos de `scripts/` nele e monta uma cópia somente leitura em `/lab/scripts`. O ConfigMap de `settings.env` alimenta `envFrom` com opções do lab, como o engine e o backend. O PVC `workspace`, declarado no workflow, é outra coisa: ele transporta a revisão e o plano salvo de um Pod ao outro. Use armazenamento compatível no seu ambiente; não coloque state, credenciais ou o plano inteiro em parâmetros do Argo.

O `container` é o runner. `image` aponta para o runner de referência, `command` e `args` escolhem um script, e `env` liga valores do Argo às variáveis que o script lê. Você pode usar seu próprio runner, comandos e variáveis, desde que mantenha o contrato. O `outputs.parameters.valueFrom.path` lê um arquivo do Pod. Se o output deve ser visto pelo controller no Workflow, o exemplo o publica com `globalName`; `plan-exit` e `plan-token` sem `globalName` servem à lógica interna dos passos.

Este é **um** desenho, não uma exigência do IaC Stack. Você pode usar `steps` ou um DAG, adicionar verificações e políticas, trocar a imagem e os scripts do runner, definir seus próprios parâmetros, variáveis e artefatos. O Argo oferece essas opções; o IaC Stack só precisa receber os sinais do contrato e, quando configurada, a autorização técnica precisa ser respeitada. As escolhas de identidade, permissões e armazenamento continuam sujeitas às regras da plataforma. Para explorar as opções, veja [WorkflowTemplate](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-templates/), [referência de campos](https://argo-workflows.readthedocs.io/en/release-3.7/fields/) e [DAGs](https://argo-workflows.readthedocs.io/en/release-3.7/walk-through/dag/) do Argo.

### Três ConfigMaps, três papéis

| ConfigMap | Quem usa e para quê |
|---|---|
| Registry (`controller-config.yaml`) | O **IaC Stack Controller** lê na inicialização. Diz **qual** WorkflowTemplate chamar para cada alias. |
| Scripts (`iacstack-compose-scripts`) | O **Argo** monta os scripts como arquivos no Pod. Eles dizem **como** o runner executa o exemplo. Nem o ConfigMap nem esses nomes de scripts são contrato; você pode embutir os scripts na imagem e remover esse volume. |
| Configurações (`iacstack-compose-settings`) | O Pod recebe por `envFrom` as opções de execução do lab, como engine e backend. Não registra aliases e não é um lugar para credenciais. |

### O que é contrato e o que é do exemplo?

| Sinal | Responsabilidade |
|---|---|
| `intent` | **Controller → workflow.** JSON com operação, origem desejada, inputs e identidade da tentativa. O runner de referência lê com `iacstack intent read`. |
| `resolved-source` | **Workflow → controller.** Origem realmente resolvida e vínculo com o destino/state, emitidos por `iacstack resolve`. É parte do contrato, não o retorno do comando de plan. |
| `execution-result` | **Workflow → controller.** Resultado funcional, como `Verified`, `NoChanges` ou `Blocked`, emitido por `iacstack result`. Um Pod com exit code zero, sozinho, não substitui esse sinal. |
| `authorization-request` | **Workflow → controller com autorização habilitada.** O token identifica a mudança revisada. O controller só concede para a tentativa válida; o runner aguarda e reivindica o grant antes de aplicar. |
| `execution-state` e `approval-request` | Sinais adicionais. O primeiro expõe progresso, por exemplo espera de aprovação. O segundo é para aprovação **gerenciada pelo IaC Stack**; a pausa Argo nativa deste guia não exige esse envelope. |

Mantenha `contract.authorization: true` neste guia. **Aprovação humana** responde “aceito esta mudança?”; **autorização técnica** responde “esta tentativa ainda pode executar esta mudança exata?”. Uma não substitui a outra. Se uma integração confiável usar `false`, retire o pedido de autorização, o mapeamento `output.authorization` e a reivindicação do grant no runner (neste exemplo, mude também `AUTHORIZATION_ENABLED`). Não retire `intent`, `resolved-source` nem `execution-result` e não apague a aprovação humana só por dispensar o grant. Veja o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}).

## 3. Crie o template no seu repositório

Para começar com um exemplo conhecido, compare o [template direto do Quickstart](https://github.com/iacstack/iac-stack-controller/blob/v0.2.0/website/static/examples/quickstart/workflow.yaml) com o [template manual completo](https://github.com/iacstack/iac-stack-controller/blob/v0.2.0/examples/composable-pipeline/manual/workflow.yaml). Copie o manual para uma pasta do seu repositório. As etapas auxiliares já separam a revisão e conservam o plano entre Pods.

Prepare um cluster descartável seguindo o [Quickstart em Kind]({{< relref "/docs/getting-started/quickstart" >}}). Na etapa de versões, use `CHART_VERSION=0.2.0` e `APP_VERSION=v0.2.0` antes de instalar. Se o seu Kind descartável já roda outra versão, prepare um novo com essas versões. Mantenha o controller em `platform-system`, o Argo em `argo-workflows` e o alvo do exemplo em `iacstack-quickstart`. Você vai usar Git, Python 3, `kubectl` e a CLI `argo`. Nos comandos abaixo, a pasta de destino é `my-workflows/`.

Os comandos copiam o template **junto com os scripts e as configurações de suporte**. A lista `resources` é reduzida ao cenário manual e o RBAC técnico fica restrito à nova stack.

```bash
LAB_REF=v0.2.0
REF_DIR="$(mktemp -d)"
git clone --depth 1 --branch "$LAB_REF" https://github.com/iacstack/iac-stack-controller.git "$REF_DIR"
mkdir my-workflows
cp -R "$REF_DIR/examples/composable-pipeline/." my-workflows/
SOURCE_SHA="$(git -C "$REF_DIR" rev-parse HEAD)"

# Use only the manual WorkflowTemplate; leave the original examples untouched.
python3 - <<'PY'
from pathlib import Path
root = Path("my-workflows")
k = root / "kustomization.yaml"
yaml = k.read_text()
start, end = yaml.index("resources:\n"), yaml.index("configurations:\n")
k.write_text(yaml[:start] + "resources:\n- claim-rbac.yaml\n- manual/workflow.yaml\n" + yaml[end:])
workflow = root / "manual/workflow.yaml"
workflow.write_text(workflow.read_text()
    .replace("name: iacstack-compose-manual", "name: my-manual")
    .replace("iacstack-runner-opentofu:compose-dev", "ghcr.io/iacstack/iacstack-runner-opentofu:v0.2.0"))
rbac = root / "claim-rbac.yaml"
rbac.write_text(rbac.read_text().replace("iacstack-compose-claim", "my-manual-claim")
    .replace("  - compose-manual\n  - compose-opa\n  - compose-checkov\n  - compose-combined", "  - compose-my-manual"))
PY

kubectl kustomize my-workflows > /tmp/my-workflow-rendered.yaml
kubectl apply --dry-run=server -f /tmp/my-workflow-rendered.yaml
kubectl apply -f /tmp/my-workflow-rendered.yaml
kubectl -n argo-workflows get workflowtemplate my-manual
```

## 4. Registre um alias sem reinstalar o controller

**Editar etapas de um template já registrado** é operação do Argo: publique o YAML do WorkflowTemplate no GitOps do time. Não precisa reiniciar o controller se alias e vínculo não mudarem. Preserve os arquivos e ConfigMaps que as execuções ainda usam. **Adicionar outro alias** é operação da plataforma: o controller v0.2.0 lê o registry na inicialização. Não existe API dinâmica de registro nem hot reload. Mantenha a configuração junto ao deployment da plataforma, separada dos YAMLs dos times.

Neste lab, um administrador copia a configuração efetiva para um **novo ConfigMap gerenciado pela plataforma**. Não edite o ConfigMap gerado por Helm. Preserve `controller`, `defaultWorkflow` e todos os itens já registrados:

```bash
NS=platform-system
DEPLOY=iacstack-controller
PREVIOUS_CM="$(kubectl -n "$NS" get deploy "$DEPLOY" \
  -o jsonpath='{.spec.template.spec.volumes[?(@.name=="controller-config")].configMap.name}')"
test -n "$PREVIOUS_CM"
kubectl -n "$NS" get cm "$PREVIOUS_CM" \
  -o jsonpath='{.data.controller-config\.yaml}' > my-workflows/controller-config.yaml
```

No arquivo, acrescente o seguinte item **dentro da lista `workflows:`**. Para adicionar mais workflows, repita o padrão com nomes únicos. O default e os aliases antigos continuam válidos.

```yaml
- name: my-manual
  namespace: argo-workflows
  templateRef: {name: my-manual}
  serviceAccountName: iacstack-quickstart
  contract: {authorization: true}
  parameters:
    input: {intent: intent}
    output:
      resolvedSource: resolved-source
      result: execution-result
      state: execution-state
      authorization: authorization-request
```

Em Kind, com as tentativas existentes concluídas, monte o novo ConfigMap. Em uso contínuo, declare o ConfigMap e este patch do volume na mesma camada GitOps/Kustomize que gerencia a implantação, por exemplo sobre o Helm renderizado. O patch abaixo é a variante manual para o lab; outro reconciliador ou futuro Helm upgrade pode reapontar o Deployment se a composição não fizer parte da sua fonte de verdade.

```bash
REGISTRY_CM=iacstack-workflow-registry
kubectl -n "$NS" create configmap "$REGISTRY_CM" \
  --from-file=controller-config.yaml=my-workflows/controller-config.yaml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" patch deploy "$DEPLOY" --type=strategic \
  -p "{\"spec\":{\"template\":{\"spec\":{\"volumes\":[{\"name\":\"controller-config\",\"configMap\":{\"name\":\"$REGISTRY_CM\"}}]}}}}"
kubectl -n "$NS" rollout status "deployment/$DEPLOY" --timeout=120s
```

O primeiro patch troca o nome do volume e provoca um rollout. Se depois você alterar o conteúdo mantendo o mesmo nome, o rollout precisa ser explícito (`kubectl -n "$NS" rollout restart deployment/"$DEPLOY"`) ou disparado pela sua composição declarativa. Para voltar no lab, aplique o mesmo patch usando `$PREVIOUS_CM` como nome de origem, aguarde o rollout e só então remova o ConfigMap separado se ele não for mais usado. Faça mudanças de registry em uma janela planejada, não reative uma tentativa alterando seu alias enquanto ela roda.

### Identidades e RBAC

- **Runner:** precisa de permissões do executor Argo para publicar `workflowtaskresults` (normalmente `create`/`patch` no namespace da execução), e apenas o necessário para o backend e o alvo. O Quickstart já provisiona a ServiceAccount do lab: no namespace `iacstack-quickstart`, a Role permite gerenciar o ConfigMap alvo, os Secrets de state e os Leases para lock do backend Kubernetes. Em produção, use a identidade e o backend aprovados para o seu alvo.
- **Autorização do IaC Stack:** a cópia de `claim-rbac.yaml` dá ao runner apenas `get` em `iacstacks` e `patch` em `iacstacks/status` para `compose-my-manual`, no namespace da stack. Isso permite ler e reivindicar o grant, não autoriza alterar o spec ou aprovar em nome de alguém.
- **Controllers e revisor:** a ServiceAccount do Argo observa e executa Workflows; a do IaC Stack observa IaCStacks e submete/acompanha Workflows. Nenhuma delas substitui a identidade do runner. Para aprovar pelo Argo, use uma identidade de revisão com acesso autorizado ao Workflow e à evidência; não conceda ao runner direito de decidir o próprio gate.

## 5. Declare a intenção, aprove e confira

O CR seleciona o **alias**, não o nome de um Pod ou de um workflow em execução. `sourceRef` seleciona o módulo e a revisão imutável; `inputs.message` é um dado desse módulo. O nome `compose-my-manual` coincide com o RBAC restrito e com a regra de nomes do script do lab. Use um nome novo para que recurso e state não sejam compartilhados com o Quickstart.

```bash
cat > my-workflows/stack.yaml <<EOF
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: compose-my-manual
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/iacstack/iac-stack-controller.git
    path: website/static/examples/quickstart/module
    version: "$SOURCE_SHA"
  workflowRef:
    name: my-manual
  inputs:
    message: Hello from my approved workflow
  lifecycle:
    deletionPolicy: Retain
EOF
kubectl apply -f my-workflows/stack.yaml
```

Quando `status.execution.workflow` estiver preenchido, veja as etapas e reveja a proposta de mudança. Os logs do plano deste lab contêm apenas dados de teste; para mudanças reais publique uma evidência privada e autorizada.

```bash
WF="$(kubectl -n platform-system get iacstack compose-my-manual \
  -o jsonpath='{.status.execution.workflow}')"
argo -n argo-workflows get "$WF"
argo -n argo-workflows logs "$WF"
```

No Argo, selecione o nó suspenso `approval`, informe explicitamente `Approve` no parâmetro `approval` e retome aquele nó. Use `Reject` para impedir a alteração; não confunda retomar um Workflow com aprovar. Após aplicar e verificar a mudança, o **resultado do workflow** é `Verified`. Na IaCStack, isso vira `status.execution.result: Ready` e `status.execution.reason: Verified`.

```bash
kubectl -n argo-workflows get workflow "$WF" -o jsonpath='{.status.outputs.parameters}'
kubectl -n iacstack-quickstart get configmap compose-my-manual -o jsonpath='{.data.message}'
```

Acompanhe a reconciliação com `kubectl -n platform-system get iacstack compose-my-manual -w` e confira quando terminar. O ConfigMap deve conter `Hello from my approved workflow`. Para outro fluxo, mantenha o template e o registry como arquivos distintos e reutilize o padrão com identidade e permissões adequadas. Veja também [runner próprio]({{< relref "/docs/tutorials/custom-runner" >}}).


## Alternativa: scripts no seu Git

O exemplo acima continua usando ConfigMap para facilitar a leitura. Em um workflow mantido pelo time, escolha onde guardar o código: **ConfigMap** para scripts pequenos, **volume compartilhado** para transportar arquivos entre Pods, **imagem do runner** quando preferir empacotar e versionar tudo junto ou **Git no passo inicial** quando os scripts forem mantidos em um repositório próprio. Para esse último caso, eu começaria pelo Git: o início de cada execução lê a `main`, registra o commit que encontrou e guarda uma única cópia para Plan e Apply.

O trecho abaixo é uma **variante de implementação**, não um passo do lab acima. Adapte para o seu template. Em `prepare`, configure a URL e a branch `main` **na configuração administrada pela plataforma**, não nos `inputs` da IaCStack. Use um repositório confiável com branch protegida e revisão obrigatória. Use um runner com Git e acesso ao repositório. O fetch parcial não baixa o histórico todo; ao arquivar, o Git materializa os arquivos do diretório de scripts. O exemplo usa um repositório público e não precisa de credenciais.

**Não aponte o workflow real para a `main` pública do IaC Stack.** A URL abaixo é ilustrativa e esse repositório pode mudar sem aviso. Copie os scripts para **o repositório da sua organização** e configure no seu WorkflowTemplate a URL desse repositório e uma `main` protegida, com revisão. Fixar o commit de uma execução protege aquela tentativa, não impede que a próxima pegue uma alteração do repositório público.

```sh
# Run in the initial Argo template, with "workspace" mounted at /workspace.
set -euo pipefail
umask 077
SCRIPTS_URL=https://github.com/iacstack/iac-stack-controller.git # Exemplo; troque pelo seu repositório.
SCRIPTS_REF=refs/heads/main
checkout="$(mktemp -d)"
trap 'rm -rf -- "$checkout"' EXIT

git -C "$checkout" init -q
git -C "$checkout" remote add origin "$SCRIPTS_URL"
git -C "$checkout" config remote.origin.promisor true
git -C "$checkout" config remote.origin.partialclonefilter blob:none
git -C "$checkout" fetch --depth=1 --filter=blob:none origin "$SCRIPTS_REF"
SCRIPTS_SHA="$(git -C "$checkout" rev-parse --verify 'FETCH_HEAD^{commit}')"
printf '%s\n' "$SCRIPTS_SHA" > /tmp/scripts-source-revision
git -C "$checkout" archive --format=tar \
  "$SCRIPTS_SHA:examples/composable-pipeline/scripts" > /workspace/workflow-scripts.tar
sha256sum /workspace/workflow-scripts.tar | cut -d' ' -f1 > /tmp/scripts-sha256
```

Declare `scripts-sha256` como output de `prepare` (`valueFrom.path: /tmp/scripts-sha256`) e passe `{{steps.prepare.outputs.parameters.scripts-sha256}}` para Plan e Apply. Publique também `scripts-source-revision` (`/tmp/scripts-source-revision`) para deixar o commit visível na revisão. Ambos montam o mesmo `workspace`; não permita acesso de outras tentativas. Mantenha o PVC privado vivo enquanto o workflow estiver suspenso (`OnWorkflowCompletion` limpa após a execução). Antes de **cada** etapa que executa scripts, confira o digest original, extraia em um diretório local do Pod e rode o entrypoint esperado:

```sh
set -euo pipefail
# SCRIPT_DIGEST is an input mapped from the Prepare step's output.
[[ "$SCRIPT_DIGEST" =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$SCRIPT_DIGEST" /workspace/workflow-scripts.tar | sha256sum -c -
scripts="$(mktemp -d)"
tar -xf /workspace/workflow-scripts.tar -C "$scripts"
bash "$scripts/plan.sh" # In Apply, use apply.sh instead.
```

A entrada `SCRIPT_DIGEST` vem do output do Argo, não de outro arquivo gravado dentro do mesmo volume. Se a verificação falhar ou a cópia sumir durante a aprovação, pare. O Apply nunca consulta `main` de novo. Uma mudança em `main` só será usada por **uma nova execução**; por si só, o commit não dispara a stack. Esse SHA versiona **os scripts do workflow**. O `resolved-source` continua indicando **o módulo de IaC e o vínculo de state** que o workflow realmente resolveu para a intenção; não use o SHA dos scripts como substituto. O contrato de autorização e o plano salvo não mudam.
