# ADR 0034 — Persisted stack composition

- **Status** — Accepted for development
- **Data UTC** — 2026-12-30
- **Produto** — IaC Stack Controller, [roadmap proposto em #194](https://github.com/iacstack/iac-stack-controller/pull/194)
- **Base** — [v0.8.7](https://github.com/iacstack/iac-stack-controller/tree/2fea7118718dfc63e09d5a1c9036b98c8c3d29af), [contrato](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/iacstack-execution-contract.md)
- **Referência proposta** — RFC 013, seção 2, `docs/design/rfc-013-platform-intent.md`
- **Decisão humana** — aceita pelo mantenedor em 2026-12-30 UTC

## Contexto e problema

Uma capability pode gerar uma ou dezesseis stacks. Apenas renderizar no portal deixa o operador de GitOps sem um contrato comum para conferir intenção, progresso e exclusão. O Controller já coordena o ciclo de cada stack e o workflow verifica o efeito.

## Opções consideradas

Manter a geração no cliente preserva a simplicidade atual, mas perde correlação e autoria portável. Um operador e catálogo próprios duplicam distribuição e confiança. Uma extensão namespaced no mesmo manager adiciona RBAC e custo de reconciliação, com uma única autoridade técnica por filha.

## Decisão

Adotar um único novo CRD opcional, IaCStackComposition alpha, e um reconciliador independente no mesmo manager. Fixar pacote Git por commit e digest e cada origem de workload por revisão imutável. Usar bindings JSON tipados e grafo nativo. Criar filhas suspensas com reservas duráveis. Correlacionar pelo UID do pai, ID lógico, revisão protegida e UID da filha. Liberar somente após readback do conjunto. Não criar catálogo de workflows, linguagem ou executor adicional.

## Consequências e garantias

Os custos são armazenar estado parcial, proteger filhas e manter versões de catálogo disponíveis. Sem transação multiobjeto. Uma falha pode exigir inspeção e recuperação adiante. DELETE preserva as filhas suspensas e pode manter custos de infraestrutura. Destroy exige intenção própria anterior à exclusão, validação de destino e resultado confirmado em ordem inversa. Sem adoção implícita ou coleta destrutiva.

## Invariantes e referências

Uma colisão não altera a stack existente. Ausência de prova não produz Ready. Reinício não duplica filhas. Uma execução OnDemand exige pedido. Provar a operação direta com o recurso desativado e a identidade preservada em upgrade. O caminho novo não substitui registro de workflow nem o gerador de receitas.

## Decisões relacionadas

Complementa 0001, 0003–0007, 0016–0021, 0025, 0028–0032. Preserva a substituição de 0015 por 0017 e as alterações parciais de 0020 e 0031. O conjunto de sete recursos documentado nos marcos anteriores permanece intacto. A adição opcional é independente. [Índice da revisão de origem](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/adr/README.md).
