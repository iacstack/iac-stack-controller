# ADR 0037 — Bounded controller attempt receipts

- **Status** — Superseded by [ADR 0038](0038-reconciliation-state-and-external-observation.md). Original decision preserved below.
- **Data UTC** — 2026-12-30
- **Produto** — IaC Stack Controller, [roadmap proposto em #194](https://github.com/iacstack/iac-stack-controller/pull/194)
- **Base** — [v0.8.7](https://github.com/iacstack/iac-stack-controller/tree/2fea7118718dfc63e09d5a1c9036b98c8c3d29af), [contrato](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/iacstack-execution-contract.md)
- **Referência proposta** — RFC 013, seção 4, `docs/design/rfc-013-platform-intent.md`
- **Decisão humana** — aceita pelo mantenedor em 2026-12-30 UTC

## Contexto e problema

A lista nativa de um executor pode perder tentativas por retenção ou troca de perfil. Pedidos individuais não cobrem todas as reconciliações contínuas. A investigação operacional exige distinguir uma tentativa reservada de uma entrega de portal e do efeito efetivo.

## Opções consideradas

Conservar apenas pedidos e arquivos nativos não garante um contrato uniforme. Um CRD adicional ou banco cria retenção, privilégios e disponibilidade independentes. ConfigMaps por tentativa multiplicam RBAC e escrita entre objetos sem CAS comum. Uma janela pequena no status compartilha o commit de fechamento, ao custo de ampliar leituras e limitar a vida útil à stack.

## Decisão

Adotar janela opt-in de recibos sanitizados no status da IaCStack, com limites simultâneos de entradas, idade e bytes. Identidade de run por UID e sequência, de Check por UID da stack e do pedido. Fixar o vínculo com composição na reserva. Inserção idempotente no fechamento, sem atualização retroativa ou reconstrução. Separar estado vivo, recibo terminal e acesso atual ao artefato.

## Consequências e garantias

Os leitores da stack verão os recibos. A consulta não exige permissão no motor. Autorizar diagnósticos privados separadamente. Expiração é lógica e a coleta física depende do Controller. A exclusão da stack elimina a janela. Sem retenção legal garantida. Quem precisa de conservação independente deve organizar exportação externa anterior. Falha de telemetria jamais induz nova execução.

## Invariantes e referências

Provar reobservação, expiração, disputa CAS, troca de UID, perda de Workflow/PipelineRun e remoção do pai. Verificar limites com objetos grandes e indisponibilidade do coletor. Não inferir sucesso, término ou ausência de impacto a partir de evidência perdida. Referências históricas não permitem aprovar, repetir ou alterar operações.

## Decisões relacionadas

Complementa 0003, 0005, 0007, 0010, 0011, 0016, 0019, 0021, 0023, 0026, 0032 e 0033. Não substitui 0026. Mapeamento, recibos de eventos externos, transporte de PR/Scaffolder e exportação de auditoria permanecem externos. [Índice da revisão de origem](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/adr/README.md).
