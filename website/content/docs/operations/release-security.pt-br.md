---
title: Segurança das releases
description: Entenda os builds e o escopo dos checks de segurança do controller.
weight: 18
---

O caminho oficial da candidata v0.7 usa `release.yml` no GitHub Actions. A qualificação da fonte e o aceite dos artefatos são etapas diferentes. Após verificar a fonte, o job de build gera uma vez o pacote em um runner e volume privados autorizados. Os testes de instalação, upgrade e rollback compatível devem usar exatamente esses bytes.

Verifique os digests das imagens e do chart, a proveniência, a SBOM, as licenças, os avisos, os resultados de segurança e os checksums da CLI. A aprovação humana de distribuição identifica os digests exatos. A promoção reutiliza o mesmo pacote. Em caso de falha, preserve a evidência e retome a etapa afetada. A publicação e a verificação de consumo dos artefatos da candidata estão pendentes.

As imagens têm como alvo Linux/amd64. Os seis ZIPs previstos para o plugin cobrem Linux, macOS e Windows em amd64 e arm64. Compilação cruzada não comprova execução em cada plataforma. Um [manifesto Krew local]({{< relref "/docs/getting-started/krew" >}}) não significa que o plugin entrou no índice público.

| Verificação | Gate de release |
| --- | --- |
| CodeQL (Go) | Rejeita achados com severidade de segurança igual ou superior a 7. |
| govulncheck | Analisa vulnerabilidades alcançáveis no código Go e nas dependências do projeto; falhas bloqueiam a publicação. |
| Trivy | Analisa somente a imagem do controller. Rejeita achados CRITICAL e HIGH com correção conhecida. |

**Runners:** as imagens de referência de Terraform e OpenTofu continuam com build, smoke test e metadados de composição, mas não passam por scan de vulnerabilidades nesta esteira. A aprovação do gate não atesta a segurança dos runners. Antes de distribuir ou adotar uma imagem, consulte os avisos upstream e faça a avaliação adequada ao seu ambiente.

Achados HIGH sem correção conhecida e achados de menor severidade continuam nos relatórios. Um gate aprovado não significa que a imagem do controller esteja livre de vulnerabilidades.

Os relatórios de segurança são enviados ao GitHub Actions como artefatos. Consulte o [workflow Security checks](https://github.com/iacstack/iac-stack-controller/actions/workflows/security.yml).

Use versões compatíveis do chart e do runner, restrinja as identidades de registry e execução à sua finalidade e revise separadamente as políticas de infraestrutura. Os checks de segurança da release do produto não substituem a governança dos workflows de IaC registrados pelo usuário.
