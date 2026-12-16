---
title: Segurança das releases
description: Entenda os builds, os gates de vulnerabilidades e as exceções upstream das imagens.
weight: 18
---

PRs que alteram código Go executam checks de segurança de código; alterações nos inputs de imagens também executam gates de segurança das imagens. Scans completos rodam diariamente, sob demanda e antes da release. O workflow de release constrói e executa smoke tests nas imagens do controller e dos runners Terraform e OpenTofu. Também executa o workflow de segurança antes de publicar as imagens e o chart Helm no GHCR. Atualmente, as imagens de release são destinadas a Linux/amd64 e incluem atestações de SBOM e de proveniência do build.

| Verificação | Gate de release |
| --- | --- |
| CodeQL (Go) | Rejeita achados com severidade de segurança igual ou superior a 7. |
| govulncheck | Analisa vulnerabilidades alcançáveis no código Go e nas dependências do projeto; falhas bloqueiam a publicação. |
| Trivy | Analisa as três imagens. Rejeita achados CRITICAL e HIGH com correção conhecida, salvo exceções upstream explícitas. |

Achados HIGH sem correção conhecida e achados de menor severidade continuam nos relatórios. Um gate aprovado não significa que as imagens estejam livres de vulnerabilidades.

O gate da release inicial registra exceções HIGH restritas ao binário oficial OpenTofu 1.13.11. As exceções verificam versão do engine, caminho do binário, CVE, pacote e versão instalada. Não se aplicam ao controller nem ao runner Terraform e não suprimem achados CRITICAL. Revise as exceções ao atualizar o OpenTofu.

**Exceção temporária:** a `CVE-2026-116591` afeta `github.com/klauspost/compress` v1.19.2, dependência embutida no binário oficial do OpenTofu 1.13.11. A correção da dependência está na v1.20.2 e ainda precisa chegar ao binário distribuído pelo upstream. O achado continua no relatório do Trivy e no resumo do gate. A exceção vence em 16 de janeiro de 2027 às 00:00 UTC ou deixa de se aplicar na troca de versão do OpenTofu, o que ocorrer primeiro. Remova-a quando adotar o binário oficial corrigido.

Os relatórios são enviados ao GitHub Actions como artefatos. Consulte o [workflow Security checks](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml) e a [política do gate de release](https://github.com/iacstack/iac-stack-controller/blob/main/.github/security/trivy-release-gate.jq) para a implementação atual.

Use versões compatíveis do chart e do runner, restrinja as identidades de registry e execução à sua finalidade e revise separadamente as políticas de infraestrutura. Os checks de segurança da release do produto não substituem a governança dos workflows de IaC registrados pelo usuário.
