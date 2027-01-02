---
title: Contrato de execução e CLI
weight: 20
---

**Motores de workflow.** Os exemplos de transporte abaixo usam Argo. Na v0.9.2, Tekton Pipelines é suportado e exige configuração explícita. O controller observa resultados intermediários das TaskRuns antes de autorizar Apply. Uma CustomRun aguarda a decisão de aprovação existente. Quando exigido, confira o digest do preview sanitizado e valide o plano salvo privado separadamente. O runner deve obter o claim técnico exigido antes da mutação. [Arquitetura]({{< relref "/docs/architecture" >}}) · [API do operador]({{< relref "/docs/reference/iacstack-api" >}})

A plataforma configura um alias estático ou um perfil autorizado por namespace. O controller envia a intenção como JSON. O workflow resolve fonte e alvo efetivos antes de publicar os resultados. Na v0.9.2, os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) identificam os produtores de evidência sem fixar o grafo.

| Sinal | Significado |
| --- | --- |
| `intent` | Entrada enviada pelo controller com a operação, a fonte, os inputs e a identidade da tentativa. |
| `execution-binding` | Revisão efetiva e vínculo com o alvo identificados pelo workflow. |
| `execution-progress` | Progresso, espera e observação de drift quando disponíveis. |
| `approval-request` | Plano, prazo, artefato, campos exigidos e prévia para aprovação gerenciada. |
| `authorization-request` | Token associado à mudança revisada quando a integração usa autorização. |
| `execution-result` | Resultado funcional, como `NoChanges`, `Verified`, `Blocked` ou `Cancelled`. |

## Envelope da execução {#envelope}

Os campos correspondem ao JSON entregue pelo motor. O UID da execução entra separadamente em `IACSTACK_WORKFLOW_UID` nos exemplos. A plataforma escolhe como disponibilizar o envelope e pode usar outra imagem ou outra implementação do protocolo.

| Campos | Uso |
| --- | --- |
| `workflow`, `intentHash` | Identidade repetida nos sinais da tentativa. |
| `pinnedReference`, `binding` | Revisão e vínculo anteriores quando presentes. Confira ambos antes de gravar. |
| `intent.namespace`, `stack`, `uid`, `generation`, `revisionAnnotation` | Identidade da stack no momento da reserva. Os demais nomes desta tabela também são relativos a `intent`. |
| `operation`, `deleting` | Ação `apply` ou `destroy` e indicação de exclusão da stack. |
| `workflowRef`, `sourceRef` | Seleção de workflow, repositório, caminho e versão. |
| `inputs`, `inputRefs`, `inputRefProvenance` | Valores efetivos e procedência de outputs usados como entrada. |
| `outputs`, `executionData` | Nomes públicos selecionados para coleta. |
| `runRequest` | Identidade congelada quando a tentativa atende a um pedido individual. |

O Argo usa parâmetros globais e uma suspensão para a revisão. O Tekton entrega o sinal pelo resultado `signal` da TaskRun de plano, a decisão pela CustomRun e o resultado por `result` na tarefa de aplicação. Confira os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}).

## Inputs da tentativa

A v0.9.2 envia um único objeto JSON em `intent.inputs` no Argo e no Tekton. Se a stack omitir inputs, o runner recebe `{}`. O texto existente continua como texto. Um RunRequest substitui os valores permitidos no primeiro nível antes da execução. Preserve o envelope original, a identidade da tentativa e o digest para o claim e o resultado. [Tipos e limites]({{< relref "/docs/reference/iacstack-api#json-inputs" >}}) · [Valores temporários]({{< relref "/docs/reference/run-requests#typed-replacements" >}})

### Enviar dados à ferramenta {#json-files}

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

Este trecho de um script Python passa as variáveis à API do Ansible Runner. No [exemplo do Kind]({{< relref "/docs/reference/ansible-argo" >}}#events), o projeto usa a chave `inputs` e o callback registra os eventos de cada fase.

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

## Chaves de mapeamento do alias

| Chave de saída do alias | `globalName` de referência no Argo |
| --- | --- |
| `executionBinding` | `execution-binding` |
| `executionProgress` | `execution-progress` |
| `approvalRequest` | `approval-request` |
| `authorizationRequest` | `authorization-request` |
| `executionResult` | `execution-result` |

Essas chaves pertencem a `workflows[].parameters.output`. Mapeie cada uma para o `globalName` publicado pelo template. `parameters.input.intent` e o `parameters.output.approvalRequest` separado da aprovação gerenciada permanecem iguais. O registro não renomeia envelopes JSON, arquivos da CLI ou campos persistidos de status.

## Aprovação e autorização

A aprovação humana ou por política decide se a mudança é aceitável. O controller confirma que a tentativa ainda corresponde à intenção vigente. O workflow solicita a autorização, aguarda o token correspondente e registra o claim imediatamente antes do apply. O token deve identificar a alteração exata revisada. O workflow confere a integridade do plano e o vínculo com o backend.

Um alias de confiança pode usar `contract.authorization: false`. Nesse modo, o workflow omite o pedido de autorização e o claim, e o controller acompanha a tentativa ativa até seu término. Limite a aplicação direta a alvos compatíveis com esse modelo.

## Use a CLI de execução no seu runner {#use-a-cli-ou-traga-seu-runner}

A CLI de execução implementa o protocolo do lado do workflow. Um runner próprio pode incluir o binário versionado `iacstack` para ler a intenção, reportar fonte e progresso, solicitar e confirmar autorização e publicar o resultado. O workflow também pode implementar diretamente o transporte. Mantenha planos completos, state e segredos fora do status e dos parâmetros do workflow.

[Use um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Design da CLI e do transporte](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/execution-cli.md)

Para a sintaxe completa dos comandos, mapeamento de outputs, semântica dos resultados e códigos de falha do claim, use a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}). Consulte a [especificação completa do transporte](https://github.com/iacstack/iac-stack-controller/blob/main/docs/iacstack-execution-contract.md) para regras de identidade, envelopes e lifecycle.

## Tentativas individuais

Um pedido individual acrescenta `intent.runRequest` com name, UID, baseIntentHash e overridesHash. O hash efetivo vincula identidade e inputs congelados. Os dois modos exigem integração com autorização e CLI do runner compatível com o envelope. Defina `IACSTACK_WORKFLOW_UID` como Argo `{{workflow.uid}}` no Pod do claim; controller/CLI recusam identidade divergente. O caminho legado sem handshake acima não atende pedidos individuais.

Status do pedido é projeção da reserva na Stack; não é autorização. Operação bem-sucedida resulta em RunSucceeded/Idle, sem declarar convergência da stack base. O `status.execution.resolvedSource` por tentativa continua um campo JSON real; aliases de registro não o renomeiam. Veja [pedidos, limites e recuperação]({{< relref "/docs/reference/run-requests" >}}).

## Outputs nativos e dados de execução opcionais (0.9.2)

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
