# ADR 0031 · Perfil nativo inicial e upgrade conservador

Accepted · 2026-12-29 UTC · 0031-native-argo-install.md · H · RFCs 007, 009 e 010. Complementa 0017 e substitui parcialmente a exigência de namespace exato de 0020 apenas quanto à declaração de fallback global. Preserva um perfil efetivo por namespace, a precedência e a confiança de 0002/0008. 0015 segue substituída.

**Problema e opções.** O default iacstack atual exige um template convencionado. Gerar um catálogo por instalação aumenta trabalho e usar busca global por nome quebra isolamento. A alternativa escolhida gera um perfil de posicionamento único e mantém a plataforma responsável por publicar templates. A condição é distinguir instalação nova de upgrade sem depender de lookup remoto durante renderização offline.

**Decisão.** Em instalação nova, defaultWorkflow vazio, workflows e nativeWorkflows vazios, argo.namespace igual a argo e argo.serviceAccountName igual a iacstack-runner. Gerar somente nesse caso um perfil Argo com stackNamespace igual a *. Preservar os demais defaults de H, inclusive duas réplicas, quatro workers e eleição. O namespace Helm ancora o lease quando controller.stackNamespace está vazio e delimita observação no modo restrito. A conta do Controller permanece distinta da conta externa do runner. Argo, contas de execução, PVCs e templates são pré-requisitos externos. Nenhum motor instalado pelo chart.

Resolver uma só configuração efetiva para values.schema.json, helpers, configmap, deployment, rbac e registry-rbac. Hoje registry-rbac percorre a lista bruta. Usar a mesma lista resolvida para Roles e bindings no namespace real. Limitar leitura da conta pelo nome e acesso aos recursos nativos conforme perfil. Sem direitos gerais sobre Secrets. Restringir publicação de templates, criação de runs e imagens admitidas por tenant. O curinga restringe-se a stacks dentro do watch, jamais amplia o namespace de execução, conta ou referências entre stacks. Exigir isolamento por perfis explícitos quando o domínio de confiança não for compartilhado.

Adaptar validateNative, resolução, cache, watch e checkProfile em conjunto. Hoje validateNative exige nome de namespace e rejeita o curinga. Listas não vazias desabilitam geração. Configuração ambígua com default explícito inexistente falha. Perfil global explícito pode coexistir com perfis exatos. Rejeitar duplicatas. Seleção por alias estático → perfil exato → global somente quando o anterior não existe. Referência inválida, não autorizada, ausente na engine ou indisponível após seleção encerra a resolução. Modo exclusivamente nativo requer nome explícito. Nunca inferir Tekton pelo alias pipelineRef.

| Papel | Alias anterior | Nativo Argo |
|---|---|---|
| intent | intent | intent |
| executionProgress | execution-state | execution-progress |
| authorizationRequest | authorization-request | authorization-request |
| executionResult | execution-result | execution-result |
| executionBinding | resolved-source | execution-binding |
| approvalRequest | sem mapeamento | approval-request |

Manter autorização técnica habilitada. Decisão humana depende da solicitação do template. Em upgrade capturar valores computados e materializar a configuração anterior explicitamente. Se faltarem listas e prova de migração, falhar o upgrade antes de instalar novo default. Em instalações GitOps renderizadas como novas exigir overlay explícito para releases existentes e comparar diff com os objetos vivos. Após primeira instalação gerada, registrar/exportar o perfil efetivo para upgrades subsequentes. Sem inferir legado apenas de listas vazias. Para o alias implícito anterior preservar iacstack, namespaceMode stack, template iacstack, iacstack-executor, autorização e parâmetros acima. Troca voluntária de alvo exige migração própria com drenagem e nova revisão.

[RFC 012](../design/rfc-012-api-beta.md) · [58a538c6bae1f5841fdc5d273c712a3741d73e4f](https://github.com/iacstack/iac-stack-controller/tree/58a538c6bae1f5841fdc5d273c712a3741d73e4f). [Roadmap](https://github.com/iacstack/iac-stack-controller/blob/876fa5e18e02ad53f2ce9986d5f65f6b1c0dd742/docs/product-roadmap.md), [contrato](https://github.com/iacstack/iac-stack-controller/blob/58a538c6bae1f5841fdc5d273c712a3741d73e4f/docs/iacstack-execution-contract.md), [ADRs](https://github.com/iacstack/iac-stack-controller/blob/58a538c6bae1f5841fdc5d273c712a3741d73e4f/docs/adr/README.md) e [RFCs](https://github.com/iacstack/iac-stack-controller/tree/58a538c6bae1f5841fdc5d273c712a3741d73e4f/docs/design). Compatibilidade a partir de v0.8.5. A API Kubernetes e a versão do envelope de execução evoluem separadamente.
