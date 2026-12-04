# Homologação em AWS real: um EKS por sessão

O Kind continua sendo a regressão rápida. Esta trilha usa AWS real para testar
identidade, state, armazenamento e a operação de um IaCStack sob condições que
a simulação local não reproduz. Não é teste de carga e não publica release.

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
| `down` | O mesmo ID e `confirm_destroy=iacstack-e2e-alpha3-01` | Exclui só a stack de CloudFormation marcada como pertencente à sessão. Aguarda confirmação de exclusão. |

Depois do registro no GitHub:

```bash
REPO=iacstack/iac-stack-controller
REF=test/alpha3-eks-homologation
SESSION=alpha3-01

gh workflow run eks-homologation.yml -R "$REPO" -r "$REF" \
  -f operation=up -f session="$SESSION"

gh workflow run eks-homologation.yml -R "$REPO" -r "$REF" \
  -f operation=test -f session="$SESSION" -f suite=full -f engine=both

gh workflow run eks-homologation.yml -R "$REPO" -r "$REF" \
  -f operation=down -f session="$SESSION" -f confirm_destroy="iacstack-e2e-$SESSION"
```

Para investigar só uma parte, repita `test` com `smoke`, `pipelines`,
`regression`, `interruption` ou `adoption`. As execuções do lab são serializadas
no GitHub; não dispare operações concorrentes. Cada execução usa seus próprios
nomes e chaves de state. O plano binário e o workspace passam entre Pods pelo S3 privado, sem PVC
no EKS. State, evidências de revisão e workspace ficam em prefixos distintos.
As fixtures Kind continuam com o armazenamento original. A configuração de IAM e os
buckets/ECR persistem após `down`.

**Custo:** depois de oito horas o script recusa novos testes na sessão. Isso
**não desliga o EKS automaticamente**: programe o `down` assim que terminar.
A exclusão do CloudFormation não apaga os objetos privados de evidência nem
recursos independentes das fixtures. Se um teste interrompido deixar um SG, o teardown deve falhar ou registrar a sobra, não apagar recursos
arbitrários da conta. Confira a rede e as sobras identificadas pela sessão
antes de fechar a homologação.

## O que a bateria deve provar

| Bateria | Casos |
|---|---|
| `smoke` | Apply direto, identidade real do Pod e ciclo de criação e remoção de um security group sem tráfego permitido. |
| `pipelines` | Direct, Manual, OPA, Checkov e Combined. Aprovação com CHG e acesso autorizado/negado à evidência; leitura após remoção do Pod; HTML opcional; OPA solicitando revisão ou negando. |
| `regression` | Aprovação sem permissão, plano errado, CHG ausente, rejeição e expiração; duas stacks isoladas em execução; drift detectado e reparado pelo ciclo periódico; state versionado/SSE-S3 e checagem de locks residuais. |
| `interruption` | Reinício do controller e interrupção após o Plan, antes do Apply. A versão do state permanece igual; uma execução nova retoma o fluxo e produz o resultado correto. Não prova recuperação de um Apply interrompido durante uma mutação da AWS. |
| `adoption` | [Migração do pipeline de referência do AWS Samples](adoption/README.md), da verificação do plano à aplicação. |
| `full` | Todos os casos anteriores, sem repetir os casos compartilhados. |

As pipelines aplicam ConfigMaps descartáveis para exercitar o contrato de
execução. O caso `aws-state` também provisiona e destrói um recurso real em
EC2. O caso de drift altera o recurso fora do controller e espera a checagem periódica, sem editar o spec da stack para disparar a correção.

## Evidências e critério de release

O resumo público contém só o resultado sanitizado de cada caso. Diagnósticos
brutos vão para `iacstack-eks-e2e/<sessão>/evidence/<run-id>-<tentativa>/` no
bucket privado. Não publique plano binário, state, artefatos brutos nem kubeconfig.
Registre revisão, motor, caso, comportamento esperado/observado e a área da
correção: controller, workflow, IAM/backend ou laboratório.

Inclua a [migração de referência do AWS Samples](adoption/README.md) na bateria:
o cenário registra o que passou, o que precisou ser adaptado e o que não foi
portado. A suíte deve falhar se faltar um caso obrigatório. Um teste offline não
equivale a homologação da AWS. Para liberar a alpha, exija a bateria completa
dos dois motores no mesmo commit candidato e confirme `down`.

### Diagnóstico de uma tentativa já encerrada

Na branch de homologação, execute a operação `diagnose` com o mesmo
`session` e `evidence_run` no formato `run-id-attempt`. O job assume a mesma
role OIDC com uma permissão de sessão reduzida a ler um único arquivo
`cfn-events.json` no bucket privado. Não precisa de um cluster vivo e não
faz provisionamento nem escreve na AWS. O resumo mostra o recurso, a fase
e, para falhas IAM reconhecidas, a ação e a role de laboratório ou de serviço.
O motivo bruto e identificadores não autorizados não vão para o GitHub.

### Follow a run in GitHub Actions

Open **Execute requested session operation** to see `[eks]` progress while the job runs. Cluster operations show stage, duration and exit status. Test commands show their operation, scenario, elapsed time and exit code. A nonzero probe can be expected (`PROBE_NONZERO`); the scenario record is the verdict. Repeated successful Kubernetes polling is suppressed; workflow phase changes still appear. The failure summary includes recognized AWS/Argo error details. Raw command output, pod logs and state remain private; GitHub never gets raw CLI arguments, credentials or plan contents through the progress stream.
