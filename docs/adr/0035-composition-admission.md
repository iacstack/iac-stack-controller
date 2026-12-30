# ADR 0035 — Trusted admission for composition clients

- **Status** — Accepted for development
- **Data UTC** — 2026-12-30
- **Produto** — IaC Stack Controller, [roadmap proposto em #194](https://github.com/iacstack/iac-stack-controller/pull/194)
- **Base** — [v0.8.7](https://github.com/iacstack/iac-stack-controller/tree/2fea7118718dfc63e09d5a1c9036b98c8c3d29af), [contrato](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/iacstack-execution-contract.md)
- **Referência proposta** — RFC 013, seção 2.3 e 6, `docs/design/rfc-013-platform-intent.md`
- **Decisão humana** — aceita pelo mantenedor em 2026-12-30 UTC

## Contexto e problema

O ADR 0011 adotou PR/MR para criação declarativa pelo Backstage a fim de evitar um segundo escritor sem revisão. Um IDP autorizado também precisa entregar a mesma intenção via API em destinos explicitamente configurados para isso. Depois da persistência, o reconciliador não consegue recuperar com segurança a identidade do solicitante a partir de um label.

## Opções consideradas

Exigir só GitOps preserva a restrição do 0011, mas exclui a submissão direta solicitada. Autorizar apenas no frontend deixa outros clientes sem proteção. Um webhook acrescenta serviço e certificados. Políticas nativas sobre a identidade de admissão e separação de destinos preservam as fronteiras com custo de operação por namespace.

## Decisão

Substituir parcialmente a exigência do ADR 0011 exclusivamente quanto à obrigatoriedade de SCM para o portal submeter e atualizar Composition em destino dedicado ao modo Kubernetes direto. Preservar GitOps como opção governada e como único escritor nos seus destinos. Exigir RBAC, políticas de admissão Fail/Deny com identidade do apiserver, autorização por versão, ação e escopo, fonte permitida, readback com UID e proteção de filhas e finalizers. Uma identidade de serviço é autoridade delegada do destino. Atribuição humana do portal exige registro independente no host.

## Consequências e garantias

Sem autorização para patch de stacks diretas, escrita por MCP, escolha de credenciais ou Apply pelo portal. Sem mecanismo de admissão comprovado, o perfil permanece desligado. A visibilidade de um catálogo não concede sua execução. Descoberta e consumo têm listas próprias. Compartilhar namespace exige domínio de leitura compatível. Preferir destinos separados quando grupos não puderem observar os mesmos dados.

## Invariantes e referências

Provar negação por namespace, grupo, revisão e ação. Provar GitOps e direto com a mesma spec, sem dupla escrita após timeout e sem transferência de aprovação. Manter a revisão de plano, política e autorização técnica como decisões próprias. O sucessor só produz efeito após aceite explícito e registro da extensão no índice e no 0011, preservando o texto original.

## Decisões relacionadas

Substituição parcial de 0011 e explicita o limite do caminho Git da RFC-004 para este recurso. Mantém os demais termos, 0002–0004, 0017, 0020, 0027, 0031 e as responsabilidades do consumidor. Não altera a implementação do portal. [Índice da revisão de origem](https://github.com/iacstack/iac-stack-controller/blob/2fea7118718dfc63e09d5a1c9036b98c8c3d29af/docs/adr/README.md).
