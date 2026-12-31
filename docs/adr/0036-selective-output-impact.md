# ADR 0036 — Verified per-key output impact

- **Status** — Accepted for development
- **Data UTC** — 2026-12-30
- **Produto** — IaC Stack Controller, [roadmap proposto em #194](https://github.com/iacstack/iac-stack-controller/pull/194)
- **Base** — [v0.8.7](https://github.com/iacstack/iac-stack-controller/tree/2fea7118718dfc63e09d5a1c9036b98c8c3d29af), [contrato](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/iacstack-execution-contract.md)
- **Referência proposta** — RFC 013, seção 3, `docs/design/rfc-013-platform-intent.md`
- **Decisão humana** — aceita pelo mantenedor em 2026-12-30 UTC

## Contexto e problema

A projeção pública v1 é ampla. Dois assinantes podem consumir chaves diferentes. Copiar state ou interpretar módulos expõe dados e vincula a coordenação à ferramenta. Inferir consumo completo só por inputRefs deixaria dependências indiretas sem cobertura.

## Opções consideradas

Continuar apenas com digest amplo preserva o legado, mas multiplica checks. Um envelope de valores novo duplica o recibo do ADR 0029 e consome o limite de resultados do Tekton. Reusar o mapa público verificado e exigir lista explícita de consumo na aresta possibilita comparação granular sem mudar transportes legados.

## Decisão

Adotar baseline por escopo e fingerprint por chave tipada a partir de uma publicação pública completa do mesmo Apply Continuous Verified. Selecionar uma vez entre V2, fallback v1 e nenhum pedido. Preservar inscrição direta e exigir compatibilidade do checker. Usar versão interna v2 no upstream de CheckRequest. A seleção de chaves é operacional, excluída isoladamente do digest de definição após validação. Conservar o snapshot integral verificado no claim.

## Consequências e garantias

Budget de status e leitura aumenta. Somente um contrato explícito completo permite poupar checks. Primeiro valor, valor igual, Check, NoChanges e prova incerta não emitem mudança V2. O sinal v1 independente continua válido para consumidores legados. Não expor valores ou calcular fingerprints de dados sensíveis. A checagem permanece isolada sem claim.

## Invariantes e referências

Validar uma mudança em duas chaves de um destino com um pedido lógico e zero em consumidor alheio. A → B → C permite analisar C. Nunca disparar C por um Check em B. Reinício e conflito não duplicam dispatch. A perda de prova não autoriza write. Verificar os bytes dos envelopes e hashes legados.

## Decisões relacionadas

Extensão compatível de 0009, 0016, 0018, 0019, 0029, 0030 e RFCs 008/009. Não substitui 0009. O sinal novo continua um fingerprint de contrato público verificado e o dispatch continua direto e opt-in. Mudar para propagação automática transitiva exigiria outra decisão. [Índice da revisão de origem](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/adr/README.md).
