---
title: Segurança das releases
description: Entenda os builds e o escopo dos checks de segurança do controller.
weight: 18
---

[{{% current-release %}}](https://github.com/iacstack/iac-stack-controller/releases/tag/{{% current-release %}}) · [Controller release](https://github.com/iacstack/iac-stack-controller/blob/daa025414ec68fb51ab88b837c9263c28aa75b81/.github/workflows/release.yml)

## Processo histórico · 0.8.5

A v0.8.5 usa o workflow manual [Publish Controller 0.8.5](https://github.com/iacstack/iac-stack-controller/actions/workflows/release-085.yml). A etapa de empacotamento confere as entradas do produto, as fontes correspondentes, os avisos, a proveniência, o inventário de componentes e o scan do controller.

A CLI empacotada gera workflows e testa contratos offline para os seis perfis. O Kind testa o exemplo de NGINX e a reversão para o controller anterior com stacks legadas. Após a revisão manual do pacote exato, a publicação verifica os hashes, publica as fontes e confere o acesso anônimo antes de marcar a versão como Latest. Os testes offline não executam workloads no EKS.

As imagens têm como alvo Linux/amd64. Os seis ZIPs para o plugin cobrem Linux, macOS e Windows em amd64 e arm64. Compilação cruzada não comprova execução em cada plataforma. Um [manifesto Krew local]({{< relref "/docs/getting-started/krew" >}}) não significa que o plugin entrou no índice público.

| Verificação | Gate de release |
| --- | --- |
| CodeQL (Go) | Rejeita achados com severidade de segurança igual ou superior a 7. |
| govulncheck | Analisa vulnerabilidades alcançáveis no código Go e nas dependências do projeto; falhas bloqueiam a publicação. |
| Trivy | Analisa somente a imagem do controller. Rejeita achados CRITICAL e HIGH com correção conhecida. |

**Runners:** as imagens de referência de Terraform e OpenTofu continuam com build, smoke test e metadados de composição, mas não passam por scan de vulnerabilidades nesta esteira. A aprovação do gate não atesta a segurança dos runners. Antes de distribuir ou adotar uma imagem, consulte os avisos upstream e faça a avaliação adequada ao seu ambiente.

Achados HIGH sem correção conhecida e achados de menor severidade continuam nos relatórios. Um gate aprovado não significa que a imagem do controller esteja livre de vulnerabilidades.

Os relatórios de segurança são enviados ao GitHub Actions como artefatos. Consulte o [workflow Security checks](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml).

Use versões compatíveis do chart e do runner, restrinja as identidades de registry e execução à sua finalidade e revise separadamente as políticas de infraestrutura. Os checks de segurança da release do produto não substituem a governança dos workflows de IaC registrados pelo usuário.
