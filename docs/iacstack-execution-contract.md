# Execution Contract do IaCStack

[Arquitetura](architecture.md) · [Instalação de desenvolvimento](getting-started.md)

O contrato liga o controller, o motor (Argo ou Tekton) e o workflow pela Kubernetes API. O adapter envia uma solicitação JSON e normaliza os parâmetros globais de saída. O Platform Team registra uma ou mais integrações autorizadas, com nomes de transporte, ServiceAccount, template e capacidade de autorização. Uma pipeline alternativa organiza seus steps livremente, sem tipos predefinidos, e cumpre as garantias do contrato configurado.

A [CLI de execução](iacstack-execution-cli.md) é o cliente de referência nos runners de exemplo. Ela preserva este formato de transporte e o workflow mantém a governança e a lógica de infraestrutura.

## Motores e perfis da v0.8.5

Argo é o motor padrão. O Tekton requer um perfil explícito. Confira os [sinais do contrato](https://iacstack.io/pt-br/docs/reference/execution-contract/) e os [papéis das tarefas](https://iacstack.io/pt-br/docs/reference/tekton-roles/). Os RFCs registram o histórico de implementação.

### Capacidades observadas e retenção

Com GET da stack, leia `status.capabilities` ou `capabilities` de `kubectl iacstack status STACK -n NS -o json`. O objeto versionado representa o alias selecionado para a definição. Exemplo abreviado:

```json
{"capabilities":{"version":"v1","generation":3,"alias":"managed","engine":"argo","claimProtocol":"ControllerClaimV1","managedApproval":true,"reviewDigest":true,"retry":true,"check":false}}
```

`Disabled`, `LegacyPatch` e `ControllerClaimV1` descrevem o handshake técnico. As flags são declarações configuradas, independentes de disponibilidade, elegibilidade e permissão. Um campo ausente indica informação desconhecida. Argo declara managedApproval pelo mapeamento do gate. Tekton sem indicação explícita pode omitir a capacidade. `reviewDigest` indica exigência de preview íntegro para aprovação. `check` depende do perfil isolado e `retry` exige handshake. O hash de integração cobre o perfil de check. O hash de intenção cobre a revisão e o alvo. O hash de resolução aparece quando há binding e referência observados. Os hashes servem para comparar snapshots e nunca substituem a verificação pelo controller. Prefira `execution.integration` ao identificar uma execução existente. O alias desejado pode ter mudado. A projeção de capacidades omite contas de serviço e credenciais. A permissão Kubernetes de ler uma stack dá acesso ao objeto inteiro. Proteja os inputs na origem.

O [sinal de outputs v1 e a operação Check](design/rfc-008-dependency-impact.md) são opcionais. A [integridade do preview](managed-approval.md) mantém o planID do plano salvo. Preserve o executor nativo, donos e filhos, decisões, claims, pedidos, logs e artefatos privados pelo menos durante a operação, a investigação de falhas e a janela de auditoria da organização. Correlacione namespace, UID da stack, geração, revisão, sequência, UID do pedido, GVK e UID nativo. Uma repetição de nome não recupera a identidade. A stack mantém o snapshot atual e recibos limitados. Retenção e GC do motor, pods, PVCs e repositório de artefatos podem tornar a investigação parcial. Não inferir sucesso, ausência de drift ou elegibilidade a partir de lacunas. Não há novo histórico persistente.

## Perfis autorizados na v0.8.5

O perfil por namespace fixa motor, destino e ServiceAccount. O alias estático tem precedência mesmo quando falha. O nome de uma definição nativa não permite escolher outra identidade. Proteja a publicação de templates, referências externas, imagens e volumes por RBAC e admissão. [Perfis e precedência](adr/0020-authorized-execution-profiles.md).

O [perfil Tekton](design/rfc-010-tekton-task-roles.md) identifica os produtores por `iacstack-contract-role` no spec verificado. O parâmetro string `intent` leva o envelope JSON uma vez. Um sinal Allow ainda exige grant e claim para escrever. RequireApproval exige o CustomRun legítimo e entrega da decisão no prazo. O controller só concede o grant após observar a TaskRun de apply em execução nesse perfil. Uma notificação posterior não pode substituir a evidência do efeito. Se o pai falhar após o claim, investigue o resultado antes de recuperar.

## Solicitação

O adapter publica um parâmetro global de entrada chamado `intent` na pipeline de referência. Seu conteúdo tem esta estrutura.

```json
{
  "workflow": "simulator-network-95fa9fa945dd3c0c-2",
  "intentHash": "95fa9fa945dd3c0c4f674a88710607e76d171ba334688eaec85bf63d125ce151",
  "intent": {
    "stack": "simulator-network",
    "namespace": "platform-system",
    "uid": "123",
    "generation": 2,
    "revisionAnnotation": "a8d6be1284360d87e2546a9c2bacf84757623817",
    "deleting": false,
    "sourceRef": {
      "repository": "https://github.com/DavidFerreira21/platform-engineering-poc.git",
      "path": "foundation/stacks/simulator",
      "version": "latest"
    },
    "inputs": {"entity": "entity-a", "environment": "simulator"},
    "operation": "apply"
  },
  "pinnedReference": "a8d6be1284360d87e2546a9c2bacf84757623817",
  "binding": "simulator-binding-01"
}
```

`workflow` e `intentHash` identificam a tentativa e sua intenção. O hash cobre a representação canônica da intenção, incluindo fonte, inputs, UID, generation, anotação de revisão e operação. Quando presente, `intent.workflowRef.name` integra o hash da intenção e identifica o alias solicitado. Quando ausente, o controller seleciona a integração padrão e fixa o alias resolvido no status da tentativa. O controller retira o finalizer para `retain`. As demais operações encaminhadas são `apply` e `destroy`.

`pinnedReference` e `binding` são opcionais. O executor devolve a referência imutável e o vínculo efetivo do destino. O controller fixa a referência usada na tentativa anterior nos próximos retries e checagens periódicas. Para destroy, fixa a referência conhecida. O vínculo acompanha as próximas solicitações da stack. A pipeline verifica seu significado e recusa deriva de backend ou destino.

Ao agendar, o controller monta o nome do Workflow a partir do nome do CR, de um trecho do hash da intenção e da sequência. Substitui pontos por hífens e encurta o prefixo quando necessário para respeitar o limite de 63 caracteres da label dos Pods. As tentativas já registradas são acompanhadas pelo nome persistido em `status.execution.workflow`.

### Inputs JSON da tentativa

A v0.8.5 envia um único objeto JSON em `intent.inputs` no Argo e no Tekton. Se a stack omitir inputs, o runner recebe `{}`. O texto existente continua como texto. Um RunRequest substitui os valores permitidos no primeiro nível antes da execução. Preserve o envelope original, a identidade da tentativa e o digest para o claim e o resultado.

O contrato `iacstack.io/v1alpha1` aceita strings, números, booleanos, listas e objetos. Recuse `null` em qualquer nível. Use até 32 nomes no primeiro nível, 256 caracteres Unicode por string, oito níveis e 32 KiB no JSON canônico. A profundidade de cada valor inicial é 1. Inteiros devem estar entre −9007199254740991 e 9007199254740991. Frações usam binary64 finito no mesmo intervalo. Evite zero negativo. `1` e `1.0` são equivalentes. A ordem das chaves de um objeto é indiferente e a ordem dos elementos de uma lista importa. Os overrides exigem o tipo da base. O limite dos overrides é de 8192 bytes. Some os bytes UTF-8 de cada nome do primeiro nível e os da string literal sem aspas. Nos demais tipos, conte o nome e os bytes do valor em JSON canônico. Para valores que não são strings, use `enum` exato, sem mesclagem. O limite de 32 KiB admite uma exceção para mapas legados compostos apenas por strings após escape JSON, desde que a solicitação inteira caiba em 64 KiB.

Estes trechos exemplificam o contrato de um único módulo. Execute com Bash e jq em um diretório privado novo, após verificar a origem e o alvo. O runner recebe `INTENT`. Neste exemplo, aceite apenas `enabled` booleano e `replicas` igual ao número 1 ou 2. Um campo ausente ou inesperado interrompe a etapa.

```bash
set -euo pipefail
umask 077
iacstack intent read | jq -e '
  .intent.inputs
  | select(type == "object")
  | select(keys == ["enabled", "replicas"])
  | select((.enabled | type) == "boolean")
  | select(.replicas == 1 or .replicas == 2)
' > inputs.tfvars.json
```

Em um módulo inicializado, escolha um comando de plano. Proteja a saída. Antes de qualquer mutação, siga o protocolo de plano salvo, aprovação e claim do workflow.

```bash
terraform plan -var-file=inputs.tfvars.json
```

```bash
tofu plan -var-file=inputs.tfvars.json
```

Para Ansible, use inventário e playbook de confiança que leiam `deployment.enabled` e `deployment.replicas`. Agrupe os valores validados sob uma chave fixa. Recuse variáveis extras arbitrárias, opções de conexão e caminhos de inventário fornecidos pelo pedido. Revise o comportamento de cada tarefa em modo de checagem antes de executar.

Este trecho de um script Python passa as variáveis à API do Ansible Runner. No [exemplo do Kind](../scripts/ansible/runner.py), o projeto usa a chave `inputs` e o callback registra os eventos de cada fase.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import ansible_runner

project = Path.cwd()
with TemporaryDirectory() as private:
    run = ansible_runner.run(
        private_data_dir=private,
        project_dir=str(project),
        inventory=str(project / "inventory.ini"),
        playbook="deploy.yml",
        extravars={"deployment": json.loads((project / "inputs.tfvars.json").read_text())},
        cmdline="--check",
        quiet=True,
        suppress_env_files=True,
    )
    if run.rc != 0 or run.status != "successful":
        raise SystemExit(1)
```

Mantenha os arquivos privados e remova-os após o uso. Nunca avalie inputs como código de shell. Obtenha segredos com a identidade autorizada do runner. O controller delega ao workflow a criação desses arquivos e a validação do domínio da ferramenta.

[ADR 0018](adr/0018-native-json-inputs.md) · [RunRequest](run-request-api.md#typed-replacements)

### Solicitação individual

Uma tentativa de `IaCStackRunRequest` inclui opcionalmente `intent.runRequest`
com `name`, `uid`, `baseIntentHash` e `overridesHash`. O hash da intenção efetiva
inclui esse vínculo e os inputs congelados; a configuração base fica separada
no status. Isso não concede aprovação ou autorização. Envelopes legados omitem
o campo e preservam seu formato.

O runner de uma solicitação individual precisa de CLI compatível com o envelope e define
`IACSTACK_WORKFLOW_UID` com o UID real do Argo (`{{workflow.uid}}`) antes de
`authorization claim`. O claim confere esse UID, o vínculo do pedido e o
snapshot base, além dos controles existentes. Uma execução com UID substituído
não pode completar a tentativa anterior; a reserva fica bloqueada para
investigação quando seu encerramento é desconhecido. Não há bypass por um
pedido aceito. Essa rota exige integração com `contract.authorization: true`, em ambos os modos; o contrato sem handshake abaixo continua disponível apenas para a reconciliação legada.

O snapshot registra base e inputs efetivos separadamente. Retry usa a mesma identidade/inputs; novo pedido usa seus próprios overrides ou a base. O sucesso individual é `RunSucceeded` na tentativa/condição Idle, com resultado específico no pedido. Não promove os campos globais `resolvedSource`, `lastCheckTime`, `lastDriftTime`, `lastSuccessTime` ou `driftPending`, nem declara convergência de toda a stack. A resolução observada permanece em `status.execution.resolvedSource`; esse campo JSON real não é um alias de configuração.

Consulte [o contrato dos pedidos](run-request-api.md).

## Saídas globais

As saídas são strings JSON com `workflow` e `intentHash` iguais aos da solicitação. Na pipeline de referência, os nomes têm este mapeamento.

| Nome | Campos específicos | Semântica |
| --- | --- | --- |
| `execution-binding` | `reference`, `binding` | Identificadores imutáveis e opacos. Publicar antes de progresso, pedido de autorização ou sucesso |
| `execution-progress` | `phase` (`Running` ou `Waiting`), `driftDetected` opcional, diagnósticos | Sinaliza atividade ou espera por condição externa e informa drift detectado |
| `authorization-request` | `token` | Valor opaco que identifica a alteração autorizada pela pipeline; somente quando `contract.authorization: true` |
| `execution-result` | `outcome`, diagnósticos | Resultado funcional terminal da tentativa |

Exemplo de publicação depois que o gate da pipeline libera uma alteração.

```json
{
  "workflow": "simulator-network-95fa9fa945dd3c0c-2",
  "intentHash": "95fa9fa945dd3c0c4f674a88710607e76d171ba334688eaec85bf63d125ce151",
  "token": "plan-version-42"
}
```

O resultado aceita `NoChanges` sem alteração para `apply`, `Verified` após alteração verificada (com claim correspondente quando a autorização está habilitada), `Blocked` para recusa funcional sem autorização e `Cancelled` para execução que terminou sem iniciar a alteração. `Verified` aplicado a `destroy` encerra a stack em `Destroyed`. `NoChanges` e `Verified` exigem fase nativa `Succeeded`. Falha nativa sem resultado funcional vira falha operacional e pode habilitar retry. Sucesso nativo sem resultado válido bloqueia a execução. O executor pode publicar `Blocked` antes da resolução para sinalizar uma recusa na entrada.

Os diagnósticos opcionais são `reason`, `message` e `details` como mapa curto de strings. Códigos técnicos, hashes adequados para consulta e mensagens curtas são aceitos. Mantenha segredos, planos, state e configuração sensível fora dos parâmetros e do status. A lógica de autorização usa os campos tipados. O adapter recusa envelopes incompatíveis, duplicados, maiores que 4 KiB, de identidade divergente ou com resultados contraditórios.

Configure os papéis de saída do registro com as chaves abaixo.

| Chave de saída do alias | `globalName` de referência no Argo |
| --- | --- |
| `executionBinding` | `execution-binding` |
| `executionProgress` | `execution-progress` |
| `authorizationRequest` | `authorization-request` |
| `executionResult` | `execution-result` |

O nome configurado deve corresponder ao `globalName` do WorkflowTemplate. `parameters.input.intent`, `parameters.output.approvalRequest`, os envelopes JSON e os campos de status permanecem com sua semântica implementada. Formatos de registro de versões anteriores continuam sendo uma questão de compatibilidade do binário, sem alterar os exemplos atuais.

## Estados, autorização e claim

Com `contract.authorization` ausente ou `true`, o controller registra `Pending` no agendamento e observa `Running`, `Waiting` e `AuthorizationRequested` pelo adapter. Confere identidade, intenção vigente, dependências, suspensão e cancelamento antes de gravar `status.execution.authorization`. No protocolo `ControllerClaimV1`, `status.execution.grant` registra o identificador da concessão e a expiração. A CLI verifica o token, a intenção e o UID da execução. Ela envia `spec.grantID` e `spec.workflowUID` na `IaCStackClaim` e confere o aceite em `status.claim` antes de liberar a alteração.

Trecho mínimo de `status` com os campos comuns aos dois protocolos de claim.

```yaml
status:
  claim:
    workflow: simulator-network-95fa9fa945dd3c0c-2
    intentHash: 95fa9fa945dd3c0c4f674a88710607e76d171ba334688eaec85bf63d125ce151
    authorization: plan-version-42
```

Com `ControllerClaimV1`, o runner cria uma `IaCStackClaim` e aguarda a confirmação da concessão pelo controller. Somente `LegacyPatch` usa JSON Patch do executor com teste do `metadata.resourceVersion`. O controller também usa `resourceVersion` na atualização de status. Se o cancelamento vencer, a autorização é revogada antes de terminar o Workflow. Se o claim vencer, o controller registra `Applying` e acompanha o término daquela alteração antes de prosseguir com outra intenção. A política de admissão do Hub limita o executor a registrar o claim autorizado e vigente.

Ao terminar, o adapter e o controller distinguem `Succeeded`, `Failed`, `Blocked` e `Cancelled`. O status do CR registra a condição da reconciliação, a resolução observada e o diagnóstico. A autorização de negócio, a verificação do plano e a política são implementadas pela pipeline confiável. A exclusividade por CR vale para toda a tentativa, com ou sem handshake, e independe do lock de state. Não é configurável. CRs independentes podem avançar em paralelo.

### Execução sem handshake de autorização

O Platform Team pode configurar `contract.authorization: false` para uma integração cuja implementação não solicita autorização nem registra claim. Não existe um tipo de pipeline associado a essa opção. Aprovação humana e política continuam independentes. Não publique pedido de autorização nesse contrato; o mapeamento do output pode ser omitido. O controller aceita `Verified` com resolução válida, fase nativa `Succeeded` e sem autorização/claim. `NoChanges`, `Blocked` e `Cancelled` preservam suas semânticas. O executor continua responsável por verificar o destino e o binding **antes** de modificar infraestrutura, pela integridade de suas operações e pelo locking de state.

Sem o claim, o controller não consegue identificar atomicamente o início do apply. Por isso não infere a fase `Applying` nem interrompe um Workflow ativo por mudança de intenção, suspensão, dependência ou erro de contrato; observa seu término antes de reconciliar outra intenção. Uma violação do contrato observada durante a execução invalida o resultado. Nesse modo, o controller grava `status.execution.launchAttempted` com CAS antes de submeter o Workflow. Se o Workflow não puder ser encontrado após esse registro, mantém a tentativa sem reenvio automático e publica a condição `Failed` com reason `ExecutionMissing`, inclusive se a intenção mudar. A investigação deve verificar Pods, state/lock e resultado antes de qualquer recuperação administrativa. A perda de disponibilidade é intencional para evitar duas alterações concorrentes.

## Configuração

Os nomes estão em [controller-config.yaml](../config/controller/controller-config.yaml). A lista `workflows` aceita aliases únicos; o CR usa `spec.workflowRef.name` ou o default. Uma instalação com um único Workflow continua suficiente. O controller guarda o alias resolvido e o snapshot dessa configuração durante a tentativa. O progresso é opcional e seu mapeamento pode ser omitido; resolução e resultado são necessários para sucesso. O hash da intenção não incorpora automaticamente o snapshot da integração. Drene os Workflows ao mudar default, template, namespace, ServiceAccount, mapeamento ou capacidade de autorização. Se a integração ativa for removida ou seu snapshot divergir, restaure a configuração anterior para acompanhar a tentativa. Garanta que apenas identidades autorizadas criem o Workflow e editem seus outputs e que o executor obtenha somente os acessos requeridos. [Instalação e atualização do runtime](getting-started.md)

## Observabilidade e limites do contrato

O controller deriva sua telemetria das transições de reconciliação e do status persistido. `status.execution.scheduledAt`, `status.lastSuccessTime` e `status.driftPending` são mantidos pelo controller e não são novos outputs do executor. `driftDetected` continua opcional: sua ausência não significa que o executor comprovou ausência de drift. A pipeline mantém seus diagnósticos próprios; o controller não interpreta ferramentas, steps ou mensagens livres. Não copie parâmetros, tokens, planos ou state para logs, Events ou labels de métricas. [Operação e catálogo de métricas](operations.md#observabilidade-operacional).

## Diagnóstico opcional de política

O workflow pode publicar a decisão nos campos existentes de progresso ou
resultado. Exemplo de trecho de um resultado de recusa, além da identidade
obrigatória do envelope:

```json
{
  "outcome": "Blocked",
  "reason": "PolicyDenied",
  "details": {
    "policyDecision": "Deny",
    "policyWorkflowUID": "b755dd3f-4349-4f05-969e-5558566bfd1a",
    "policyReportRef": "policy-report"
  }
}
```

Use o UID real do Workflow (por exemplo, `{{workflow.uid}}` no Argo) e o nome
de um artefato de revisão publicável. Nunca envie URL assinada, credenciais,
token, plano integral ou state. A referência é opcional e segue a validação
de nome do comando `artifacts` e os limites de `details`. A decisão pode ser
`Deny`, `RequireApproval` ou `AutoApply`. A pipeline define a política e
publica um código curto em `reason`. Ao atualizar a decisão, publique o
diagnóstico completo, pois os detalhes do resultado complementam o progresso.

O adapter valida a identidade dos envelopes. O controller limpa `status.result`
ao reservar a próxima tentativa. A consulta `status -o json` só projeta
`execution.policy` quando o UID declarado coincide com o Workflow identificado
na execução exibida. Sem essa evidência, a decisão fica ausente. O motivo da
condição da stack continua independente do motivo de política. Uma decisão de
A nunca constitui decisão sobre um pedido B pendente. Cron, retry e pedido
manual preservam as verificações de aprovação humana e autorização técnica.

## Compatibilidade operacional

- A API continua em `iacstack.io/v1alpha1`. O diagnóstico derivado pertence à
  CLI. A ausência de campos antigos de status deixa os respectivos fatos
  desconhecidos, inclusive drift e identidade do Workflow.
- Os quatro papéis atuais do registro preservam os envelopes e a normalização de configurações compatíveis de versões anteriores.
- Preserve a integração registrada na tentativa em andamento, inclusive
  namespace e ServiceAccount. Uma instalação com namespace fixo e uma
  integração local à stack seguem o mesmo contrato. Observar várias stacks
  não concede novas permissões aos respectivos Workflows.
- Atualizações compatíveis preservam os aliases e as tentativas reservadas.
  Documente a migração antes de descontinuar uma interface. Os envelopes legados não
  precisam de migração. O recurso individual requer atualização
  explícita dos CRDs e runner compatível, como descrito acima.

## Outputs nativos e dados de execução opcionais (0.8.5)

Stack produtora:

```yaml
spec:
  outputs: [vpc_id, private_subnet_ids]
  executionData: [ENVIRONMENT, FINDINGS_COUNT]
```

Stack consumidora (mesmo namespace, integração ControllerClaimV1 registrada):

```yaml
spec:
  dependsOn:
    - name: network
  inputRefs:
    vpc_id:
      stack: network
      output: vpc_id
```

O workflow não precisa conhecer o módulo. Com Terraform/OpenTofu:

```sh
terraform output -json | iacstack execution result --outcome Verified --collect-outputs
```

Use NoChanges quando não houve alteração verificada. A CLI seleciona apenas
nomes declarados, marcados como não sensíveis, e preserva os tipos JSON.
Outros executores podem usar `--output-values-file selected.json` com o mapa
público já selecionado. Sem declaração não há recibo de valores, e o
fingerprint existente continua separado.

Para metadados explicitamente declarados de qualquer workflow,
`iacstack execution result --outcome Verified --collect-execution-data`. O parâmetro
opcional `--execution-data-json` interpreta valores presentes como JSON
somente quando todos foram intencionalmente formatados como JSON. Sem ele,
preserva strings exatas. Variáveis ausentes são omitidas; strings vazias
são preservadas. Os dados são apenas informativos: não são inputs nem
decisões de governança. Alterar somente a lista não dispara Apply; a próxima
tentativa normal usa a nova lista.

Uma falha na coleta opcional gera evidência indisponível sem alterar o
resultado funcional. Declare somente dados públicos, não sensíveis; o status
e os parâmetros nativos são visíveis aos leitores existentes. Não registre
JSON bruto em logs. Os mapas selecionados têm limite de 2 KiB cada, o
envelope total permanece em 4 KiB, e stdin de outputs é limitado a 64 KiB.


Quando as duas coletas públicas são explicitamente declaradas na intenção e o workflow já verificou a aplicação real, o mesmo resultado pode coletar ambas:

```sh
terraform output -json | iacstack execution result --outcome Verified --collect-outputs --collect-execution-data
```
