# G3 — Infraestrutura de entrega do Controller

**Proposta para decisão de David · sem aprovação, provisionamento ou execução.** Esta página é um artefato de revisão separado. Não integra a candidata, não cria um perfil ativo e não deve ser incorporada à árvore congelada.

## Decisão proposta

Aprovar o desenho de um contrato de infraestrutura com duas implementações possíveis para o fluxo atual. Usar capacidade própria isolada se já existir e cumprir a matriz. Caso contrário, avaliar VMs efêmeras alugadas e volume privado gerenciado. Em ambos os casos o job vê Linux nativo e o mesmo sistema de arquivos POSIX. O fornecedor, a localização e o mecanismo de preservação podem variar. A seleção fica fora da entrada do usuário no workflow e é fixada por tentativa. Não há fallback automático.

A decisão G3 autoriza desenhar e testar a implementação em isolamento. Compra, concessão de acessos, retenção irreversível, ativação em produção e promoção são decisões distintas. O responsável pela infraestrutura deve demonstrar a configuração e os revisores devem aceitar as provas antes de habilitar qualquer build final. G1 fixa o produto e o escopo. G2 continua exclusivo do pacote de bytes identificado.

## Limite observado

O [seletor oficial](https://github.com/iacstack/iac-stack-controller/actions/runs/52287730638/job/161703346889) recusou a preparação antes de produzir imagens. Na inspeção não havia runners disponíveis, ambiente de release nem as variáveis requeridas. Não há volume privado comprovado. O [procedimento congelado](https://github.com/iacstack/iac-stack-controller/blob/658f2136561a7b5974690d771a7b8c04f843401a/docs/release-cycle.md#official-build-and-private-storage) e o [workflow](https://github.com/iacstack/iac-stack-controller/blob/658f2136561a7b5974690d771a7b8c04f843401a/.github/workflows/release.yml) continuam vigentes.

**Restrição de compatibilidade.** O [verificador de integração por squash](https://github.com/iacstack/iac-stack-controller/blob/658f2136561a7b5974690d771a7b8c04f843401a/.github/ci/release-gate.py#L1074-L1108) compara a candidata com a integração e com a main aprovada. A lista atual não permite alterações em release.yml nem release-cycle.py. Também há [vínculo do produtor ao workflow, execução e jobs](https://github.com/iacstack/iac-stack-controller/blob/658f2136561a7b5974690d771a7b8c04f843401a/.github/ci/release-cycle.py#L56-L73). Não editar a lista, simular um job nem transferir a produção para outro repositório. Se a alternativa exigir código de controle incompatível, parar e apresentar outro desenho para ciclo futuro. Mudança de árvore ou escopo do produto exige novo G1.

## Opções e custos de referência

| Opção | Como satisfazer o contrato | Condição para adoção |
|---|---|---|
| A · capacidade própria | Duas famílias de máquinas reais, VMs descartáveis por job, volume privado compartilhado com snapshots imutáveis e réplica independente. | Inventário de hardware, rede isolada, administração e restauração demonstradas. Bloquear se houver somente x64 ou se a máquina também executar PRs com estado compartilhado. |
| B · VMs alugadas | Mesma integração de runners autogerenciados. Exemplo de estudo em Iowa, E2 x64 e Tau T2A Arm, Filestore Zonal em rede fechada e cópia privada sob retenção bloqueada em domínio administrativo separado. | Validar plano GitHub, cota real das duas famílias, autorização do provedor, residência, criptografia, exportação POSIX, proteção e recuperação. Sem AWS/EKS. |
| C · GitHub Larger Runners | Há Ubuntu x64 e Arm64 com 4 vCPUs, 16 GB e SSD de 150 GB. Podem ser estudados com rede privada e autorização de curta duração. | Somente estudo futuro. Não há evidência aqui de montagem segura antes do job, rótulos compatíveis, isolamento de rede e autorização por workflow em ambas as CPUs. Trocar os jobs ou usar objetos diretamente exige integração revisada. |
| D · runners públicos comuns ou um job esperando G2 | Descartar como solução isolada. Disco temporário não dá custódia entre jobs nem permite retomar depois de uma falha. | Artefatos Actions do repositório público, caches, issues, drafts e tags temporárias não são transporte nem armazenamento privado aprovados. QEMU e compilação cruzada não qualificam CPU nativa. |

GitHub recomenda runners próprios em repositórios privados. Este repositório é público. Só admitir A ou B após revisão explícita desse risco, restrição aos jobs definidos diretamente no workflow selecionado, isolamento de cada execução e teste negativo de PR e fork. Validar que o plano da organização suporta a restrição efetiva. Um grupo acessível a qualquer workflow do repositório reprova. [Grupos de runners](https://docs.github.com/en/enterprise-cloud%40latest/actions/how-tos/manage-runners/self-hosted-runners/manage-access) · [Segurança e JIT](https://docs.github.com/en/actions/reference/security/secure-use) · [Planos](https://docs.github.com/en/actions/concepts/runners/larger-runners) · [Capacidade](https://docs.github.com/en/actions/reference/runners/larger-runners).

### Simulação em USD, sem compromisso de compra

Hipótese para comparar os fornecedores, sem medição de produção. Quatro horas agregadas de jobs x64, duas de Arm64, 200 GiB provisionados por sete dias e uma cópia de 60 GB por três meses de cobrança. Os sete dias representam uma janela de uso do volume ativo. Não apagar o volume quando o prazo passar. Os três meses são exemplo de custo e não definem retenção.

| Parcela | Cálculo | USD |
|---|---|---:|
| A · custo marginal | 4 × tarifa interna x64 + 2 × tarifa Arm + 33.600 GiB-h de volume + 180 GB-mês de custódia + operação | a cotar |
| B · VMs sob demanda | 4 × 0,13402284 para e2-standard-4 + 2 × 0,154 para t2a-standard-4 | 0,84 |
| B · volume ativo | 200 × 168 × 0,000342466 para Zonal sem desempenho personalizado | 11,51 |
| B · cópia retida | 60 × 3 × 0,020 como referência de Standard regional | 3,60 |
| **B · subtotal ilustrativo** | antes de despesas adicionais | **15,95** |
| C · apenas computação | 240 × 0,012 + 120 × 0,008 para Linux 4 núcleos | 3,84 |

B com volume ativo por 730 horas custa aproximadamente US$ 50 só pelo volume. C requer Team ou Enterprise Cloud e ainda precisa de transporte e custódia. C não é comparável ao subtotal de B sem essas parcelas. Somar licenças do plano, discos temporários, egress, operações, NAT, chaves, auditoria, réplicas, impostos, manutenção, testes nativos de cliente macOS/Windows e novas tentativas. O custo total permanece aberto. Cotar com a região e os limites reais, fixar teto e alertas antes de provisionar. Referências públicas para recálculo em 28/12/2026, sujeitas a alterações. [VMs](https://cloud.google.com/products/compute/pricing/general-purpose) · [Zonas](https://docs.cloud.google.com/compute/docs/regions-zones) · [Filestore](https://cloud.google.com/filestore/pricing) · [Capacidade e protocolos](https://docs.cloud.google.com/filestore/docs/service-tiers) · [Storage](https://cloud.google.com/storage/pricing-examples) · [GitHub Actions](https://docs.github.com/en/billing/reference/actions-runner-pricing).

## Contrato verificável para qualquer fornecedor

1. **Cadastro privado.** Manter um registro versionado e assinado pelo operador e pelo revisor com ID e revisão do perfil, organização e repositório, caminho e revisão do workflow, grupo, ambiente, CPU e imagem de máquina por classe, identidade do volume e do cofre, política e prazo de retenção, plano de restauração, limites de custo, expiração e responsáveis. Conservar o hash desse registro junto ao recibo privado da tentativa. Outro fornecedor deve passar a mesma matriz. Perfil incompleto, vencido ou diferente interrompe a alocação.
2. **Admissão.** Grupo organizacional `controller-private-release` limitado ao repositório e a `iacstack/iac-stack-controller/.github/workflows/release.yml@refs/heads/main`. Ambiente `controller-release` restrito à main protegida, com revisão e sem bypass. Exigir despacho manual, identidade de repositório e proprietário, SHA de controle vigente e G1 confiável. Conferir a resolução das actions e da imagem de runner antes dos jobs. Nenhum PR, fork, outra branch ou workflow reutilizado pode receber o grupo, a rede, o volume ou identidade de release. JIT de uso único com registro administrado fora da VM. Destruir VM, workspace, daemon e cache local ao fim, inclusive após cancelamento. [Runners efêmeros](https://docs.github.com/en/actions/reference/runners/self-hosted-runners).
3. **Capacidade.** Exigir Linux x86_64/X64 e aarch64/ARM64, rótulos compatíveis, daemon Docker local independente por job, buildx, skopeo, Helm, ORAS 1.2.3, Kind, kubectl, jq, git, gh, Go do projeto e Python 3.12 com PyYAML. Verificar o chart Argo e o Trivy fixados no controle. A montagem deve permitir executar a CLI temporária. Medir bytes e inodes de pico com fixtures inertes, incluir cópias e exportações simultâneas, reservar margem demonstrada e verificar os timeouts. Jobs sem rótulo específico precisam funcionar em qualquer CPU elegível ou ter alocação garantida pelo operador. Os seis clientes CLI continuam exigindo provas nativas de instalação, descoberta, ajuda e versão em Linux, macOS e Windows nas duas CPUs, em máquinas isoladas sem publicação.
4. **Volume.** Montar antes do job o mesmo namespace privado durável em caminho absoluto canônico. Diretório por versão e SHA, titular e UID consistente, modo 0700, sem links, fora do checkout. Validar criação exclusiva, visibilidade entre hosts, escrita concorrente em caminhos distintos, atomicidade, bloqueio e preservação de permissões. Separar ferramentas somente leitura, saídas por CPU, montagem do pacote, provas e recibos por ACL no servidor. Proteger tráfego e dados em repouso. Docker com privilégios locais implica tratar a VM como comprometível, sem chaves administrativas nem acesso de exclusão ao cofre. Um bucket montado por FUSE sem equivalência demonstrada não atende.
5. **Ativação.** Somente após aprovação operacional, configurar `CONTROLLER_RELEASE_STORE` para a montagem validada e `PRIVATE_RELEASE_STORE_APPROVED=true` no escopo disponível ao seletor. O job select não recebe o ambiente protegido. A variável é uma declaração administrativa, não prova de isolamento. O provisionador deve recusar jobs quando saúde, identidade ou revisão divergirem, mesmo com o seletor habilitado. Nenhuma flag é alterada por esta proposta.

## Cadeia de custódia e recuperação

| Fase | Escopo mínimo de escrita e evidência de saída |
|---|---|
| Antes da produção | Importar em área privada as provas exatas de qualificação, validar hashes, casos, execução e limpeza na API oficial. Conferir G1, candidato, árvore, base, main e ausência de tag. Reservar versão e candidato com exclusão mútua fora das VMs. |
| Produção nativa | Cada CPU escreve somente a própria saída. Exigir mesmo run, tentativa, revisão e G1. Registrar configurações, descritores, SBOM, proveniência e inventário antes de selar cada saída. Negar mistura de tentativas. |
| Montagem | Ler as saídas seladas e produzir uma vez o bundle e seu índice. Verificar descritores por CPU e sujeito das atestações, fontes correspondentes, notices e licenças por arquitetura, chart, CLI embutida, ZIPs, checksums e Krew. Reter índice, manifesto, recibos dos produtores, versão de cada objeto e SHA-256 dos arquivos. |
| Selagem | Após concluir stage, um serviço de custódia independente revoga a escrita dos produtores, congela um snapshot consistente e replica os arquivos para armazenamento privado imutável. Conferir cardinalidade, tamanhos e hashes por releitura integral. Tornar o bundle somente leitura. Relatórios e recibos posteriores ficam em caminhos separados, selados por fase. A próxima fase só recebe workers após confirmação da selagem. |
| Aceitação e revisão | Carregar os mesmos layouts sem rebuild. Comparar configurações reais, CLI, chart, inventários e resultados nativos. Reter evidência de instalação, preservação de identidade, rollback e limpeza, dois scans Controller, código, documentação bilíngue e verificações legais. Selar os relatórios, recalcular o pacote e registrar em privado a relação entre o hash do pacote, perfil e snapshot. Expor somente metadados saneados permitidos. |
| G2 e promoção | David revisa o pacote exato e as provas. A decisão na main deve identificar o hash e a integração real. Revalidar autorização, hashes, controle e baseline antes de conceder a fase de escrita. Somente promote recebe escrita de pacotes e somente latest recebe escrita de conteúdo. Publicar fontes e comprovar acesso anônimo antes dos binários. Copiar pelos digests, conferir leituras anônimas de todas as plataformas, chart e CLI, tag, assets e Latest. |

**Retenção.** Definir com o responsável legal o período mínimo das fontes, artefatos e evidências, incluindo obrigações após a última distribuição, janela de revisão, investigação de falhas e suspensão de expurgo. Falta de uma dessas decisões impede ativação. Aplicar trilha de auditoria separada, proteção de chaves pelo mesmo período, recuperação por principal independente e retenção WORM. Versionamento sozinho permite exclusão. O [Bucket Lock](https://docs.cloud.google.com/storage/docs/bucket-lock) é um exemplo de mecanismo irreversível. Exige decisão administrativa própria. Não habilitar para um teste sem autorização específica.

**Falhas.** Preservar uma tentativa parcial, negar sobrescrita e manter o bloqueio da versão. Sem conjunto completo recuperável não existe promoção. Um novo ciclo de produção exigiria decisão explícita e novo pacote. Em falha de cópia, recuperar somente o snapshot selado em área limpa, validar índice e hashes, consultar cada destino e retomar apenas itens ausentes. Um destino existente com outro digest, nova tentativa misturada, acesso anônimo indisponível ou pacote divergente interrompe o processo. Uma troca de infraestrutura requer revisão operacional e restauração comprovada. Nenhum hash divergente herda o G2. Revogar acesso e preservar o histórico em caso de incidente.

## Matriz de aceitação do G3

Executar primeiro em ambiente isolado com dados sintéticos, sem credenciais de publicação. Não usar runners privilegiados em PRs, nem publicar artefatos de ensaio. A coluna de evidência descreve entregas futuras, sem resultados presumidos.

| ID | Ensaio | Resultado exigido e prova | Responsável |
|---|---|---|---|
| T01 | PR interno, fork, outra branch, workflow diferente, perfil expirado | Nenhuma alocação privilegiada ou leitura do volume. Exportar política e auditoria de recusas com identidades saneadas. | Segurança |
| T02 | Worker X64 e ARM64 por job, rótulo trocado e CPU emulada | Aceitar apenas pares nativos corretos. Provar CPU do host, daemon e configuração do contêiner. Confirmar destruição após cancelamento. | Infra |
| T03 | Dois escritores simultâneos, UID incorreto, link, permissão aberta, volume cheio | Isolamento por CPU, criação exclusiva, erros fechados, sem conjunto parcial aceito. Medir pico e tempo. | Infra |
| T04 | Alterar fonte, prova Kind, tentativa, configuração ARM, SBOM, licença ou CLI | Recusar cada mutação separadamente e guardar o motivo. Verificar cobertura dos alvos do G1 sem reduzir casos. | Engenharia |
| T05 | Tentar substituir e apagar objetos selados, perder o volume de trabalho | Operações proibidas, restauração em outro executor e comparação integral com o índice original. Registrar tempo e custo. | Custódia |
| T06 | Expor marcadores sintéticos em erro, logs, sumário, cache ou artefato | Nenhum marcador privado em saídas públicas. Auditar inclusive caminhos, stdout de scripts, arquivos temporários e logs do runner. Falha bloqueia uso. | Segurança |
| T07 | Instalar, atualizar, reverter, limpar, verificar clientes e simular scan reprovado | Usar somente bytes selados. Provar configuração observada, UIDs e baseline, executar matriz de clientes. Recusar threshold violado ou scan repetido entre CPUs. | QA |
| T08 | G2 ausente, antigo ou para outro pacote, produtor não confiável | Zero escrita externa. Demonstrar que a revisão G2 pode ser integrada sem mudar o produto ou os bytes. | Mantenedor |
| T09 | Registro descartável, queda após cópia parcial, digest conflitante | Fontes antes dos binários, retomada sem build, conflito bloqueado. Nenhum acesso ao destino de produção. | Release |
| T10 | Comparar A e B com o mesmo conjunto de ensaio já selado | Resultado de leitura idêntico, trilha de custódia verificável e custo real discriminado. Aprovar apenas os perfis efetivamente testados. | Infra e revisor |

## Aplicação ao ciclo aberto

A [decisão G1](https://github.com/iacstack/iac-stack-controller/blob/658f2136561a7b5974690d771a7b8c04f843401a/licensing/release-scopes/v0.8.6.json) selecionou `c5e48a768f55a64cdc44f4775fbd637d85eb740e`, árvore `ecb45a24954994d91d7d40ff0a1ead5368adf0ef`, integrada pelo [PR 176](https://github.com/iacstack/iac-stack-controller/pull/176) em `e458ac07a136b4e1b9da9a6b3f597e9683edd2a0`. Preservar a base publicada v0.8.5 e o registro G1 do [PR 178](https://github.com/iacstack/iac-stack-controller/pull/178). Conservar o conjunto privado de qualificação e validar novamente as referências oficiais sem repetir casos com entradas idênticas.

| Perfil Kind | Execução concluída |
|---|---|
| Argo e Terraform | [argo-contracts](https://github.com/iacstack/iac-stack-controller/actions/runs/52287559838) |
| Argo e OpenTofu | [adoption-pvc](https://github.com/iacstack/iac-stack-controller/actions/runs/52287584771) |
| Tekton e Terraform | [tekton-terraform](https://github.com/iacstack/iac-stack-controller/actions/runs/52287481571) |
| Tekton e OpenTofu | [tekton-tofu](https://github.com/iacstack/iac-stack-controller/actions/runs/52287534631) |

Essas quatro provas cobrem qualificação de fonte. Permanecem pendentes nos bytes definitivos os quatro índices e oito configurações Linux, smoke Ansible com projeto temporário e idempotência, seis plataformas CLI, quatro instalações Argo/Tekton × Terraform/OpenTofu, dois upgrades e rollbacks Argo a partir da base AMD64, segurança, documentação, licenças e G2. Os testes de cliente macOS e Windows requerem capacidade adicional independente dos dois workers Linux.

**Para decisão de David.** Aprovar ou devolver o contrato A/B e a matriz T01–T10. Se aprovado, indicar responsável e teto para um piloto isolado. Registrar separadamente a seleção do perfil, prazo legal, orçamento, risco do repositório público, revisão das permissões e prova de restauração. Sem essas evidências, manter o bloqueio atual. Esta proposta não autoriza o build definitivo nem a distribuição.
