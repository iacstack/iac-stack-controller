---
title: Como manter seus workflows seguros
linkTitle: Segurança dos workflows
description: Acrescente revisão imutável, aprovação vinculada e permissões restritas ao adaptar um workflow.
weight: 36
---

O [workflow de aprendizado com Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) facilita enxergar o caminho da decisão. Um workflow de time também precisa estabelecer **o que foi revisado, quem pode decidir e qual mudança exata pode executar**. Mantenha esses controles no workflow confiável, independentemente dos binários do Controller e do Gate.

## Preserve o plano e sua identidade

Salve um plano binário; gere seu JSON completo com `terraform show -json` ou `tofu show -json`. Avalie esse JSON e aplique aquele binário. Um plano novo depois da aprovação exige nova revisão, mesmo quando o texto parece igual.

Vincule ao menos digests do binário/JSON, UID da stack, hash da intenção, Workflow UID, revisão imutável da fonte, motor/versão, identidade do backend/destino, lockfile do provider e políticas/contexto. Verifique o vínculo antes de pedir autorização técnica e novamente imediatamente antes do claim. Mantenha o locking do state. Nunca registre plano completo, state, credenciais ou URL assinada nos logs.

O código de saída 0 indica que o Gate concluiu a avaliação. A decisão ainda pode ser `Deny` ou `RequireApproval`. Leia a ação no relatório, confira o digest do plano avaliado e rejeite relatórios ausentes ou inválidos. Se a avaliação falhar, interrompa a execução sem aplicar o plano.

## Torne a revisão autoritativa e imutável

Uma chave S3 exclusiva ou um digest sozinho não impede substituir um artefato de revisão. Escolha armazenamento append-only com os controles adequados ou um registro Kubernetes imutável em namespace de evidência separado.

A referência reforçada usa um `ConfigMap` com `immutable: true` por Workflow UID. Ele contém o JSON sanitizado da revisão e um manifesto de digests dos arquivos. O runner pode **create/get**, mas não update, patch ou delete na evidência. Leitores de revisão recebem get separadamente. Administradores da plataforma e control plane continuam confiáveis; exclusão por uma política de retenção aprovada é operação administrativa.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: review-WORKFLOW-UID
  namespace: workflow-evidence
immutable: true
data:
  review.json: |
    {"schema":"rfc001-review/v1","workflowUID":"WORKFLOW-UID"}
  binding.sha256: |
    # O registro real contém os digests obrigatórios, não esta ilustração.
```

O trecho ilustra o armazenamento; não é um registro de revisão completo para aplicar. O registro real precisa das identidades e dos vínculos acima. No perfil reforçado, o Plan ID vincula o manifesto **e o UID Kubernetes do registro**. Excluir e recriar o mesmo nome muda a identidade. Leitor e etapa de apply conferem JSON exato, UID e Plan ID contra a tentativa atual. Registro ausente, recriado, divergente ou com decisão que não permite aprovação bloqueia a execução.

Um artefato do Argo pode continuar como cópia conveniente. Ele não é autoridade se o leitor não o conferir contra o registro imutável. Publique recibo terminal ligado ao mesmo digest de revisão, plano, Workflow UID e aprovação aceita, quando houver. Preserve evidência parcial após interrupção; não invente Verified.


O perfil reforçado também grava o recibo terminal em um segundo ConfigMap imutável, antes de publicar o resultado. Preserve o UID desse registro e seu vínculo com a revisão no status; a coleta deve conferir os dois registros. Isso resiste à perda da cópia no artifact store, mas não é backup fora do cluster nem proteção contra a perda do etcd.

## Separe consulta, aprovação e execução

Use aprovação gerenciada quando o operador precisar decidir sem editar Workflows:

1. Publique a revisão antes da pausa.
2. Solicite aprovação daquele Plan ID e passe o envelope intacto para um único Suspend correspondente.
3. Leia e verifique a revisão autoritativa usando o snapshot atual da stack.
4. Crie `IaCStackApproval` com o Plan ID revisado.
5. Peça autorização técnica, obtenha o claim correspondente e aplique o plano salvo.

Veja [aprovação gerenciada](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) e o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}). Resume nativo do Argo não é aprovação gerenciada. Uma aprovação pode expirar ou ficar obsoleta quando plano/tentativa muda.

| Identidade | Responsabilidade mínima |
| --- | --- |
| Leitor de status | Ler as stacks pertinentes, sem acesso automático a Workflow/relatório |
| Leitor de revisão | Ler relatório/evidência imutável pertinentes, sem credenciais do backend ou direito de aprovar |
| Aprovador | Ler stacks e criar aprovações apenas no namespace autorizado; sem escrita em Workflow/status |
| Runner confiável | Permissões do destino/backend, transporte e acesso necessário ao claim; somente create/get na evidência |
| Administrador da plataforma | Configuração de workflow/imagem/política, admissão, retenção e recuperação |

No Argo com client auth e artefatos S3, configure a identidade do backend do Server/executor para o leitor não precisar acessar a Secret de credenciais. Credenciais SDK do armazenamento local usado em teste não são um projeto IAM de produção. Proteja backend e rede independentemente da rota Argo.

## Defina a fronteira de confiança

Runner e workflow são código confiável da plataforma com credenciais do destino. RBAC de `patch` no status da stack não é uma política de admissão restrita ao claim. Use os controles de admissão apropriados, proteja criação/outputs de Workflows e não execute pipeline não confiável com essas credenciais. A decisão de política não compensa um executor comprometido.

Separe grupos de aprovação por namespace, restrinja nomes de recursos quando possível e teste os requests negados. Proteja proveniência da fonte, imagens, contexto e configuração das políticas de sobrescritas controladas pela aplicação. É preciso uma fonte de auditoria autenticada para atribuir a aprovação a uma pessoa; o CR sozinho não comprova um nome humano.

## Comprove recuperação e limpeza no seu ambiente

Exercite rejeição, Deny, falha técnica, no-op, plano alterado, tentativa obsoleta, leituras/decisões proibidas e interrupção. Observe o recurso real além do status. Um marcador de observação não pode virar trava acidental que esconda execução duplicada.

Um apply interrompido pode exigir inspeção de Pods, state/lock e destino externo antes do retry. Reiniciar o Controller não prova recuperação de toda falha do motor/node/backend nem alterações exatamente uma vez em sistema externo. Destrua somente o que pertence ao run; preserve state até os recursos gerenciados desaparecerem e registre evidência/cache retidos.

O registro detalhado de qualificação e escopo do perfil reforçado fica na [RFC técnica](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/rfc-001-iac-policy-gate-integration.md). O exemplo curto de aprendizado é deliberadamente outro nível. Validar ConfigMaps locais ou uma regra AWS offline não equivale a homologar AWS.

## Operações individuais {#individual-operations}

O [exemplo OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}) salva o contexto da ação sobre um alvo local realmente cadastrado. Ao adaptar, trate inputs como dados, valide domínio/cadastro e UID real do alvo, vincule ação salva e identidade do alvo ao token de autorização. Confira novamente antes do claim e use precondições UID/resourceVersion na escrita. Identificador válido por regex não é permissão para operar o recurso.

Use uma integração com autorização e runner compatível. Passe `IACSTACK_WORKFLOW_UID` do Argo `{{workflow.uid}}`. Preserve UID do pedido, digests base/efetivo e inputs congelados no retry. Outro pedido é outra operação; Submitted/Pending não é aprovação de negócio nem autorização técnica. Mantenha política/aprovação humana quando necessárias, antes da autorização e mutação.

Restrinja criação de pedidos aos mantenedores até instalar e testar autorização efetiva de alvos. Create Kubernetes com resourceNames não restringe stackRef de registro novo. Não distribua Role genérico como autorização por Stack. Separe solicitante, aprovador, leitor e runner; atores declarados pelo cliente não são atribuição autenticada.

Na v0.8.5, valide cada chave e valor aninhado nos [inputs JSON]({{< relref "/docs/reference/execution-contract#json-files" >}}). Recuse campos inesperados antes de mapear os dados para as variáveis da ferramenta. Nunca transforme os dados em código de shell ou opções arbitrárias de comandos. Use um canal separado e confiável para segredos.

Não exponha credencial, backend, revisão, workflow, política ou destruição como override. Regras da allowlist limitam valores; o workflow confiável valida seu significado. Vincule status/métricas às identidades sem expor valores brutos. Sucesso individual descreve aquela operação, sem convergência global.

Retenha registros até a operação conhecida encerrar. Exclusão não é revogação instantânea após claim; recriar o nome encerra a duração da deduplicação anterior. Investigue bindings de Workflow ausente/substituído e encerramento desconhecido antes de GC/retry; Blocked sozinho não significa limpeza segura. Veja [limites de fila/retenção]({{< relref "/docs/reference/run-requests#fila-e-retenção" >}}).
