---
title: Segurança das releases
description: Entenda os builds e o escopo dos checks de segurança do controller.
weight: 18
---

PRs que alteram código Go executam checks de segurança de código; alterações nos inputs de build também executam o gate da imagem do controller. Scans completos rodam diariamente, sob demanda e antes da release. O workflow de release constrói e executa smoke tests nas imagens do controller e dos runners Terraform e OpenTofu. Também executa o workflow de segurança antes de publicar as imagens e o chart Helm no GHCR. Atualmente, as imagens de release são destinadas a Linux/amd64 e incluem atestações de SBOM e de proveniência do build.

| Verificação | Gate de release |
| --- | --- |
| CodeQL (Go) | Rejeita achados com severidade de segurança igual ou superior a 7. |
| govulncheck | Analisa vulnerabilidades alcançáveis no código Go e nas dependências do projeto; falhas bloqueiam a publicação. |
| Trivy | Analisa somente a imagem do controller. Rejeita achados CRITICAL e HIGH com correção conhecida. |

**Runners:** as imagens de referência de Terraform e OpenTofu continuam com build, smoke test e metadados de composição, mas não passam por scan de vulnerabilidades nesta esteira. A aprovação do gate não atesta a segurança dos runners. Antes de distribuir ou adotar uma imagem, consulte os avisos upstream e faça a avaliação adequada ao seu ambiente.

Achados HIGH sem correção conhecida e achados de menor severidade continuam nos relatórios. Um gate aprovado não significa que a imagem do controller esteja livre de vulnerabilidades.

Os relatórios de segurança são enviados ao GitHub Actions como artefatos. Consulte o [workflow Security checks](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml).

Use versões compatíveis do chart e do runner, restrinja as identidades de registry e execução à sua finalidade e revise separadamente as políticas de infraestrutura. Os checks de segurança da release do produto não substituem a governança dos workflows de IaC registrados pelo usuário.
