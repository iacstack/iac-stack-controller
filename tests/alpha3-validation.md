# Homologação da candidata alpha.3

Resultados por ambiente e motor. Evidência da revisão testada, não de uma release publicada.

## EKS

### Bateria de ponta a ponta — 4 de dezembro de 2026 (Brasília)

- Revisão testada: [`742b47f`](https://github.com/iacstack/iac-stack-controller/commit/742b47fdb6d914fa2630e3092144d3b10f3e592d).
- Mesmo EKS `alpha3-03`, sem sobreposição: [Terraform #39](https://github.com/iacstack/iac-stack-controller/actions/runs/47450307898) em 50m31s; [OpenTofu #40](https://github.com/iacstack/iac-stack-controller/actions/runs/47458127679) em 50m02s.
- **13 cenários distintos passaram em cada motor.** Setup, limpeza e retorno do endpoint ao modo privado passaram nas duas execuções e não entram na contagem.

| Cenário | O que foi verificado no EKS | Terraform | OpenTofu |
|---|---|---|---|
| `direct` | Apply direto, sem gate manual. | PASS | PASS |
| `aws-state` | Criação e remoção de um security group real e conferência do state no S3. | PASS | PASS |
| `terminal` | Consulta de stacks, steps, logs e artefatos, inclusive após remover o Pod; revisão e aprovação pelo ID do plano, sem interface do Argo. | PASS | PASS |
| `manual` | Revisão e aprovação humana antes do apply. | PASS | PASS |
| `opa` | A avaliação da política distingue as rotas permitida e negada. | PASS | PASS |
| `checkov` | A análise distingue a rota liberada da bloqueada. | PASS | PASS |
| `combined` | OPA, Checkov e controles de autorização no mesmo workflow. | PASS | PASS |
| `approval-guards` | Aprovação inválida, rejeição ou expiração não libera o apply. | PASS | PASS |
| `drift-and-isolation` | Detecção de alteração externa e isolamento entre stacks. | PASS | PASS |
| `interruption` | Interrupção antes do apply sem mudança indevida. | PASS | PASS |
| `adoption` | Execução de um workflow de referência adaptado ao contrato do controller. | PASS | PASS |
| `supersession` | A aprovação de um plano substituído não autoriza seu sucessor. | PASS | PASS |
| `apply-interruption` | Após alteração parcial de ConfigMaps, termina o Pod de apply de forma controlada, verifica state e lock no S3 e conclui com um plano novo. Não simula perda abrupta do nó. | PASS | PASS |

A [rodada combinada #38](https://github.com/iacstack/iac-stack-controller/actions/runs/47435178793) aprovou os cenários, mas foi cancelada durante a limpeza final do OpenTofu. As rodadas isoladas acima são a evidência de conclusão. O [teardown #41](https://github.com/iacstack/iac-stack-controller/actions/runs/47463974109) confirmou a exclusão da stack CloudFormation do lab, incluindo EKS, grupo de nós e rede temporária. IAM, S3 e ECR compartilhados foram preservados.

## Kind: upgrade da alpha.2

**Resultado em 5 de dezembro de 2026: aprovado em Terraform e OpenTofu.**

- Versão de origem: chart OCI publicado `0.1.0-alpha.2` e imagens publicadas correspondentes, código `ecf1e127ec9e5f75641412714669f9151795d7f9`.
- Candidata: `742b47fdb6d914fa2630e3092144d3b10f3e592d`; imagens construídas localmente no CI e chart empacotado como `0.1.0-alpha.3`, sem publicação.
- [Execução aprovada](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497): [Terraform](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497/job/145573266251) · [OpenTofu](https://github.com/iacstack/iac-stack-controller/actions/runs/47487762497/job/145573266493).
- [Workflow com os passos exatos](https://github.com/iacstack/iac-stack-controller/blob/afcd8fe437273fd6b9b2892fa819d44dadc4fae3/.github/workflows/alpha3-kind-upgrade.yml).

| Verificação | Terraform | OpenTofu |
|---|---|---|
| Alpha.2 instalada, stack aplicada e state persistido no backend Kubernetes | PASS | PASS |
| CRD de IaCStack atualizada sem mudar o UID; CRD de aprovação estabelecida | PASS | PASS |
| Upgrade do chart sem recriar IaCStack ou ConfigMap, alterar state ou disparar outro workflow na janela observada | PASS | PASS |
| Alteração intencional após o upgrade aplicada no mesmo ConfigMap pelo runner candidato | PASS | PASS |
| Cluster Kind descartável removido | PASS | PASS |

O [registro do teste de upgrade](https://github.com/iacstack/iac-stack-controller/blob/afcd8fe437273fd6b9b2892fa819d44dadc4fae3/tests/e2e/alpha3-upgrade.md) documenta a migração das CRDs e o procedimento que passou no Kind. Não comprova upgrade no EKS.

## Pendências da candidata

- Instalação limpa da alpha.3; não confundir com instalar a alpha.2 como base do upgrade.
- Jornada manual no navegador pelo Argo Workflows; o cenário de terminal não substitui esse teste.
