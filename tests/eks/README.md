# Homologação em AWS real: um EKS por sessão

O Kind continua sendo a regressão rápida. Esta trilha usa AWS real para testar
identidade, state, armazenamento e a operação de um IaCStack sob condições que
a simulação local não reproduz. Não é teste de carga e não publica release.


## Seleção de candidata

A fonte do Controller vem de [candidates.json](candidates.json). Para trocar a versão, adicione um ID novo com commit e árvore completos, atualize `active`, execute `python3 tests/eks/candidate.py --sync` na raiz e inclua o YAML gerado no mesmo PR. O gate de release lê os dois campos literais e o CI offline rejeita divergências. Não reatribua IDs nem remova registros de sessões pendentes. O perfil v050 nomeia a suíte de regressão, não a versão do produto. A aprovação dessas fixtures não comprova Kind, EKS, Backstage ou MCP.

Passe o mesmo `-f candidate=controller-080` em preflight, up, test e down. A ausência do campo seleciona a entrada ativa. Não troque a ativa durante uma sessão. IDs anteriores continuam disponíveis explicitamente para diagnose e down, com a confirmação exata de destruição e as verificações de propriedade originais.

O workflow parte exclusivamente de
`test/alpha3-eks-homologation`, com a identidade e o ambiente aws-e2e existentes.
A operação `preflight` valida fonte, sessão, trust OIDC e acesso ao ECR sem
chamar o script de provisionamento. Não substitui up, test ou down. As operações
de teste reutilizam a mesma sessão e precisam terminar a limpeza da rodada
anterior antes do próximo motor. Nunca recrie a sessão para repetir uma falha.

### Auto Mode e PVC · pendente de plataforma e execução

O pin permite revisar a fonte. O template atual usa nós gerenciados e o runner
da sessão usa S3. Essa sessão não comprova o [guia com PVC](https://github.com/iacstack/iac-stack-controller/blob/7904eacc47115cf34e6325075285b4f53474f6dc/website/content/docs/eks-labs/_index.md).
Antes de provisionar, a plataforma precisa validar os [pré-requisitos do Auto Mode](https://docs.aws.amazon.com/eks/latest/userguide/automode-get-started-cli.html),
o ciclo de vida dos volumes e uma associação Pod Identity dedicada ao runner
do guia, sem acesso S3. Não reutilize a identidade da suíte S3 para esse caso.

O job offline usa um checkout separado da candidata para os quatro testes
dependentes da fonte. O teste de PVC verifica o registro nativo de
`quickstart-native.yaml` do guia, com `workflows: []`. O nome do WorkflowTemplate
vem da referência direta da stack. Para reproduzir só esses quatro testes
com PyYAML em Linux, a partir da raiz da esteira:

```bash
export EKS_CANDIDATE_DIR=/caminho/absoluto/da/candidata
export PARITY_CANDIDATE="$EKS_CANDIDATE_DIR"
cd tests/eks
python3 -m unittest -v test_auto_mode.AutoMode.test_frozen_quickstart \
  test_native_parity.Native.test_all_profiles_no_mutable_retries \
  test_native_parity.Native.test_group_termination_is_forwarded_to_the_interrupted_engine_once \
  test_native_parity.Native.test_candidate_hooks_and_shell
```

Sem o checkout, os casos ignorados não contam como aprovação. Os manifestos
são lidos como dados. Os testes não consultam AWS nem comprovam o principal efetivo.
Na sessão futura, confirmar EBS criptografado, política de retenção e os
principais reais de plan e apply. Testar aprovação, rejeição, drift e recuperação
do PVC. Confirmar destroy do SG antes de remover state e verificar PV/EBS residuais.
Validar separadamente a referência avançada S3, incluindo conflito e liberação
do lockfile, preservação do state e consulta dos artefatos.

#### Evidência de armazenamento e identidade

- Antes do primeiro uso, confirmar Auto Mode, capacidade, uma única classe
  padrão EBS criptografada e a associação Pod Identity exclusiva do guia.
  A associação e o pod de sondagem da suíte S3 não provam o principal efetivo
  dos pods de plan e apply. Conferir cada principal em evidência autorizada.
- Com o state vinculado, correlacionar o UID do PVC, o UID do PV e o identificador
  EBS do CSI. Repetir após a recuperação do pod e confirmar o mesmo vínculo
  e o mesmo recurso no plano seguinte. O teste offline `state_binding`
  compara metadados sintéticos e não lê state. Uma troca do volume exige
  investigação e não comprova recuperação.
- Manter o PVC enquanto o efeito for incerto. Após confirmar o destroy,
  verificar a remoção dos volumes de state e workspace pelos IDs registrados.
  O inventário de nós e tags pode omitir EBS já desacoplado e sem tags.
  Não excluir por semelhança de nome nem declarar limpeza sem a prova.

O [caso Tekton aws-state](rfc/native-parity.md) mantém o transporte S3
da suíte de paridade. Ele não executa o guia de PVC.

## Preparar uma vez

1. Execute o [bootstrap de IAM, S3 e ECR](README-iam.md) **na conta dedicada do lab**.
2. Configure o Environment protegido `aws-e2e`, sua identidade GitHub e a branch
   exata de teste. Não há chaves AWS de longa duração.
3. O GitHub exige que `.github/workflows/eks-homologation.yml` exista na branch
   padrão para permitir o [disparo manual](https://docs.github.com/pt/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
   Se o arquivo estiver só na branch de teste, falta registrar o workflow na
   branch padrão. Isso não exige mesclar a candidata: o workflow deve executar
   na branch de teste autorizada, nunca na `main`. Não abra a trust da AWS para a
   branch padrão para resolver esse requisito.

## Rodar, repetir e desmontar

Faça um disparo novo por operação, sempre usando a branch protegida. Todos os
jobs AWS pedem aprovação no Environment. A sessão usa dois nós EC2 com saída
para a internet; nenhum Pod ou serviço do lab é publicado. O endpoint Kubernetes
é privado por padrão; durante o teste, só o IP do runner aprovado é admitido no
endpoint público, além da autenticação Kubernetes. O job tenta fechar esse
endpoint na saída. Após cancelamento abrupto, verifique o endpoint e desmonte
quando não precisar mais da sessão.

| Operação | Entrada | O que faz |
|---|---|---|
| `up` | Um ID novo, como `alpha3-01` | Cria rede, EKS, nós e Pod Identity. Registra a sessão no S3 privado. |
| `test` | O mesmo ID, bateria e motor | Reutiliza o EKS, prepara Argo e imagens privadas da revisão exata, executa a bateria selecionada. |
| `down` | O mesmo ID e `confirm_destroy=iacstack-e2e-alpha3-01` | Exclui só a stack de CloudFormation marcada como pertencente à sessão. Aguarda confirmação de exclusão e limpa as versões dos bundles temporários da sessão. |

Depois do registro no GitHub:

```bash
REPO=iacstack/iac-stack-controller
REF=test/alpha3-eks-homologation
SESSION=alpha3-01

gh workflow run eks-homologation.yml -R "$REPO" -r "$REF" \
  -f operation=up -f session="$SESSION"

gh workflow run eks-homologation.yml -R "$REPO" -r "$REF" \
  -f operation=test -f session="$SESSION" -f suite=full -f engine=terraform

# Mesmo se up/test falhar ou for cancelado, dispare down com a mesma sessão.
gh workflow run eks-homologation.yml -R "$REPO" -r "$REF" \
  -f operation=down -f session="$SESSION" -f confirm_destroy="iacstack-e2e-$SESSION"
```

Nesta rodada, faça `test` primeiro com `suite=rfc` em Terraform no cluster novo.
O teste instala o controller v0.5.0 por digest e o chart do commit publicado,
migra os quatro CRDs em lugar, testa rollback quiescente sem retirar CRDs,
e volta à candidata. A seguir testa a projeção de uma ConfigMap realmente
aplicada contra contrato Git imutável lido sem credenciais, e a abertura da
janela após drift real do alvo. O leitor é específico dessa inscrição e
recusa fontes desconhecidas. Não executa plan genérico de providers.

Execute `full` em Terraform e OpenTofu, separadamente. Cada rodada exige
limpeza e confirmação de encerramento do endpoint. Há 15 casos cumulativos
e dois complementos de Day2 e observabilidade. `terminal` valida o digest
de preview Argo em bytes publicados no S3. `impact`, `window` e `operations`
permitem retestes separados. O último dispatch de teste, `tekton`, é opcional
e usa o exemplo Day2 com recibo local em PipelineRun e CustomRun nativos,
sem EBS. O comportamento real dos providers fica nos testes Argo. O manifesto
Tekton é fixado por SHA-256 e fica restrito ao cluster descartável.
Finalmente execute `down` com confirmação exata e confira o inventário.
O limite por job é 100 minutos. Não lance execuções simultâneas.
Para investigar uma parte, rode uma das baterias menores abaixo. As execuções do lab são serializadas
no GitHub; não dispare operações concorrentes. Cada execução usa seus próprios
nomes e chaves de state. O plano binário e o workspace passam entre Pods pelo S3 privado, sem PVC
no EKS. State, evidências de revisão e workspace ficam em prefixos distintos.
As fixtures Kind continuam com o armazenamento original. A configuração de IAM e os
buckets/ECR persistem após `down`. Os bundles `validated.tgz`, `planned.tgz`
e `sealed.tgz` em `workspace/` são descartados só depois de confirmar a
exclusão da stack. States, locks e evidências não são tocados por essa etapa.
Se a limpeza falhar, repita o mesmo `down` enquanto o registro da sessão e a
stack arquivada ainda estiverem disponíveis. Antes do próximo teste, atualize
a role do lab conforme [o bootstrap](README-iam.md).

**Custo:** depois de oito horas o script recusa novos testes na sessão. Isso
**não desliga o EKS automaticamente**: programe o `down` assim que terminar.
A exclusão do CloudFormation não apaga os objetos privados de evidência nem
recursos independentes das fixtures. Se um teste interrompido deixar um SG, o teardown deve falhar ou registrar a sobra, não apagar recursos
arbitrários da conta. Confira a rede e as sobras identificadas pela sessão
antes de fechar a homologação.

## O que a bateria deve provar

| Bateria | Casos |
|---|---|
| `smoke` | Apply direto, identidade do Pod e ciclo de state no S3 com security group real, e jornada pelo terminal. |
| `pipelines` | Direct, Manual, OPA, Checkov e Combined. Aprovação com CHG e acesso autorizado/negado à evidência; leitura após remoção do Pod; HTML opcional; OPA solicitando revisão ou negando. |
| `regression` | Aprovação sem permissão, plano errado, CHG ausente, rejeição e expiração; duas stacks isoladas em execução; drift detectado e reparado pelo ciclo periódico; state versionado/SSE-S3 e checagem de locks residuais. |
| `interruption` | Reinício do controller e interrupção após o Plan, antes do Apply. A versão do state permanece igual; uma execução nova retoma o fluxo e produz o resultado correto. Não prova recuperação de um Apply interrompido durante uma mutação da AWS. |
| `adoption` | [Migração do pipeline de referência do AWS Samples](adoption/README.md), da verificação do plano à aplicação. |
| `terminal` | Consulta de stacks, etapas, logs e artefatos, revisão e aprovação pelo ID, sem abrir a interface do Argo. |
| `supersession` | O plano é substituído e a aprovação antiga não libera o novo apply. |
| `apply-interruption` | Interrupção controlada de um Pod durante o apply, verificação de state/lock e recuperação com plano novo. |
| `policy-gate` | Binário real avalia o plano salvo: execução automática em UAT, aprovação e rejeição em contexto de produção do lab, vínculo ao ID do plano, bloqueio, erro técnico e destroy com revisão em um ConfigMap descartável. |
| `full` | 15 casos únicos: os 14 anteriores mais `reconciliation-triggers`, sem repetir casos compartilhados. O perfil v050 acrescenta os complementos explicitamente separados. |

As pipelines aplicam ConfigMaps descartáveis para exercitar o contrato de
execução. O caso `aws-state` também provisiona e destrói um recurso real em
EC2. O caso de drift altera o recurso fora do controller e espera a checagem periódica, sem editar o spec da stack para disparar a correção.

### Policy Gate na homologação

Para `suite=policy-gate` ou `suite=full`, o workflow baixa a release pública
[Policy Gate v1.0.0](https://github.com/iacstack/iac-policy-gate/releases/tag/v1.0.0),
confere o SHA-256 fixado em `tests/eks/policy-gate/fetch-release.sh` e valida a versão do binário antes de assumir
a role AWS. Não precisa de token adicional do GitHub. As fixtures do pacote
oficial são lidas no commit exato da release; elas exercitam o RDS público
sintético sem criar um banco. O executável e os avisos de licença seguem para
o runner Terraform de homologação, em um alvo do Dockerfile principal publicado
somente no ECR privado. Os Pods reutilizam esse runner por digest, em vez de
usar uma segunda imagem só para o gate. O binário do controller e os runners
públicos continuam separados. As outras baterias e as operações
`up`, `down` e `diagnose` não baixam o Policy Gate.

O teste reutiliza dois workflows existentes: **OPA** (aprovação gerenciada) e **Combined** (Checkov antes do Policy Gate). O Policy Gate entra no lugar do evaluador antigo nessas variantes; não há um segundo OPA. No Combined, o teste confirma que o Checkov realmente passou, que o Policy Gate pode bloquear uma mudança mesmo assim, e que o objeto e a versão do state não mudam quando bloqueados. O Policy
Gate recebe o JSON do plano salvo com o ambiente controlado pela fixture e a
operação do workflow; o adaptador só traduz `Allow` para o contrato existente
`AutoApply`. O relatório e o plano não vão para stdout; os artefatos de plano
continuam no S3 privado. O contexto `production` é simulado na própria sessão
descartável, não usa uma conta de produção. Terraform e OpenTofu devem ser
verificados separadamente. É um teste de integração e de segurança do fluxo,
não uma validação de todos os controles AWS do Policy Gate.

Depois do merge na branch de homologação, use a sessão já criada:

```bash
gh workflow run eks-homologation.yml -R iacstack/iac-stack-controller \
  -r test/alpha3-eks-homologation \
  -f operation=test -f session="$SESSION" -f suite=policy-gate -f engine=terraform
```

Para uma primeira rodada, `engine=terraform` é suficiente para testar o caminho escolhido; só repita com `engine=tofu` se quiser evidência para os dois motores. As 13 evidências históricas abaixo não incluem esse
novo cenário; só registre o aceite depois de rodá-lo no EKS.

## Evidências e critério de release

O resumo público contém só o resultado sanitizado de cada caso. Diagnósticos
brutos vão para `iacstack-eks-e2e/<sessão>/evidence/<run-id>-<tentativa>/` no
bucket privado. Não publique plano binário, state, artefatos brutos nem kubeconfig.
Registre revisão, motor, caso, comportamento esperado/observado e a área da
correção: controller, workflow, IAM/backend ou laboratório.

Inclua a [migração de referência do AWS Samples](adoption/README.md) na bateria:
o cenário registra o que passou, o que precisou ser adaptado e o que não foi
portado. A suíte deve falhar se faltar um caso obrigatório. Um teste offline não
equivale a homologação da AWS. Para qualificar esta candidata, exija os 15 casos completos de Terraform e os
dois complementos do perfil v050 no mesmo commit/tree, e confirme `down`.
A evidência histórica da alpha nos dois motores não é herdada pela candidata.

### Registro da candidata alpha.3 — 4 de dezembro de 2026 (Brasília)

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

**Ainda pendente para homologar a release:** jornada real no navegador (Argo), instalação limpa do pacote candidato e upgrade da alpha.2 para a candidata. As rodadas de EKS não substituem esses testes.

### Diagnóstico de uma tentativa já encerrada

Na branch de homologação, execute a operação `diagnose` com o mesmo
`session` e `evidence_run` no formato `run-id-attempt`. O job assume a mesma
role OIDC com uma permissão de sessão reduzida a ler exatamente o objeto
selecionado no bucket privado. Use `evidence_kind=cloudformation` para
falhas de provisionamento, ou `evidence_kind=session-log` para falhas antes
da suíte (por exemplo, preparo das imagens) ou na limpeza final do workspace.
Os tipos por motor continuam restritos ao arquivo selecionado. Não precisa
de um cluster vivo; não faz provisionamento, listagem de objetos nem escreve
na AWS. O resumo só mostra assinaturas reconhecidas; saída bruta, credenciais
e identificadores privados não vão para o GitHub.

### Follow a run in GitHub Actions

Open **Execute requested session operation** to see `[eks]` progress while the job runs. Cluster operations show stage, duration and exit status. Preparation also emits fixed phase names for source checks, Pod Identity, chart/TLS, rollout, registry, each candidate image and the extracted CLI. Detailed errors stay in private evidence; a `session-log` diagnosis reports only recognized phases and fixed error labels. Test commands show their operation, scenario, elapsed time and exit code. A nonzero probe can be expected (`PROBE_NONZERO`); the scenario record is the verdict. Repeated successful Kubernetes polling is suppressed; workflow phase changes still appear. The failure summary includes recognized AWS/Argo error details. Raw command output, pod logs and state remain private; GitHub never gets raw CLI arguments, credentials or plan contents through the progress stream.

## Complementos do perfil v050 e teardown verificável

`suite=full` executa os 15 casos preservados e, depois, `v050-ondemand` e
`v050-observability`. Não há uma nova entrada obrigatória para o usuário.
Qualquer falha interrompe os casos seguintes, conserva `NOT_RUN` e entra no
`finally` de diagnóstico/limpeza. Setup e cleanup não contam como cenários.

| Complemento | Verificação executável preparada; ainda não executada na AWS |
| --- | --- |
| `v050-ondemand` | Mesmo YAML público Day 2 do commit candidato, apenas com substituição documentada da imagem por digest. Criação/edição OnDemand sem workflow automático; três pedidos únicos em backlog, imutabilidade e idempotência, FIFO/vínculo UID após restart com duas réplicas, instalação e verificação reais de ConfigMaps. Negativos de RBAC, geração/UID/revisão, chave/valor fora do allowlist, target não inscrito e verify de target não instalado. Não declara aprovação humana nem efeito EC2/SSM. |
| `v050-observability` | Grafana/Prometheus reais e regras exatas da candidata, importação nativa e todas as queries pelos dois serviços. Imagens pinadas, limites somados 2112Mi, Services ClusterIP, forwards em loopback, admin efêmero privado, Viewer sem escrita. Alertmanager envia somente a um receiver descartável local, com evento de fixture separado das regras de produto. Não substitui matriz de semântica/100 stacks em Kind nem aceite visual de navegador. |

Namespaces Day 2 são os documentados pelo exemplo e só podem ser criados se
ausentes no cluster descartável. O harness os marca com o ID exato do run e
recusa adoção. Na saída, remove a stack Retain e seus workflows antes dos
targets; propriedade divergente ou finalizer persistente causa falha, sem
remoção forçada. O controller permanece ativo para liberar os finalizers e
só depois a limpeza existente encerra sua instalação.

O `down` consulta os recursos da stack CloudFormation **já validada pelas tags**,
registra o VPC e inventaria só seu compute/rede. Após exclusão confirmada e EKS
ausente, verifica instâncias ativas, VPC/subnets/ENIs/SGs/rotas/gateways/NAT,
além dos IDs de volumes/gateways capturados antes. Instâncias `terminated` e NAT
`deleted` continuam explicitamente contadas como registros terminais observados.
Não faz limpeza global, nem apaga sobras descobertas fora do teardown existente.

Falha de leitura do inventário prévio não impede a exclusão da stack cara, mas
impede declarar o inventário completo e o `down` verde. Se a criação parcial não
registrou um VPC, a exclusão da stack ainda é tentada; a lacuna fica como falha
de inventário. O pós-teste nunca converte dados ausentes/negados em zero, não
amplia IAM e não limpa os bundles de workspace antes das verificações finais.
Volumes/gateways são limitados aos IDs capturados nesta tentativa; retries sem
esse registro anterior exigem considerar a evidência privada anterior também.

As evidências adicionais seguem a allowlist do `report.sh` para o bucket privado.
O resumo do GitHub recebe apenas labels fixas PASS/FAIL/NOT_RUN. Kubeconfig,
token, Secret, plano e state não são novos artefatos públicos. IAM, S3 e ECR
compartilhados persistem; retenção declarada de 14 dias não é confundida com
verificação do lifecycle instalado.

Antes de executar: revisão independente do harness, candidata pública imutável
selecionada no pin via PR, Kind/CI estáveis, preflight da identidade real no job,
e acesso autorizado ao dispatch e Environment protegido. A ausência de uma
sessão GitHub autenticada para o dispatch é um bloqueio operacional real; não
se cria trigger alternativo nem se altera trust, branch ou proteção para contornar.

Revisão independente de teardown: a chamada CloudFormation de inventário também
fica no guard; sua falha não impede delete/wait/verificação de EKS ausente, mas
registra BLOCKED e impede limpeza de workspace/resultado verde. `down` exige
STS conta/role/sessão e tags da CFN; não depende de um novo `iam:GetRole` online.
Essa leitura já é autorizada por ReadLabRoles, e continua obrigatória em up/test
para verificar a trust real, sem qualquer ampliação de IAM.
