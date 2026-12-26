# Gerar um workflow nativo

[English](generate-workflow.md) · [ADR 0028](adr/0028-generate-native-workflows.md) · Prévia de desenvolvimento do Controller/CLI 0.8

Execute `iacstack generate workflow` ou `kubectl iacstack generate workflow` em um diretório gravável. O padrão cria **terraform-argo-pvc-manual-approval**. O comando recusa destinos existentes e funciona sem rede, Git, AWS ou cluster. Consulte `--help` para ver os valores exatos.

```sh
iacstack generate workflow --engine argo --tool terraform --preset manual-approval \
  --backend s3 --region us-east-1 --bucket my-terraform-state --state-prefix iacstack/sandbox \
  --name terraform-manual --service-account iacstack-runner --output ./terraform-manual

kubectl iacstack generate workflow --engine tekton --tool opentofu --preset direct-apply \
  --backend pvc --storage-class standard --name opentofu-direct

iacstack generate workflow --preset policy-gate --name reviewed
```

| Opções | Escolha e padrão |
|---|---|
| `--engine`, `--tool` | argo ou tekton experimental, terraform 1.17.2 ou opentofu 1.13.11. A primeira opção de cada par é o padrão. |
| `--preset` | manual-approval por padrão, direct-apply sem aprovação de negócio ou policy-gate com decisão versionada. |
| `--backend` | pvc por padrão com `--storage-class standard` em volumes existentes. Para s3 informe `--region` e `--bucket`. O prefixo padrão de `--state-prefix` é iacstack. |
| `--name`, `--output` | FERRAMENTA-MOTOR-BACKEND-PRESET. Nome DNS até 55 caracteres. Diretório novo com o mesmo nome por padrão. |
| `--service-account`, `--runner-image` | iacstack-runner e imagem local Linux/amd64 por digest. Para substituir a imagem, use registro/caminho@sha256 com digest revisado. |
| `--scripts-repository`, `--scripts-path`, `--scripts-revision` | Informe em conjunto. Padrão do [kit oficial](../examples/orchestration/v1/workflow) em `e7b043f9cbbd92a2d88d1b25901447b2cc907b78`. Leitor opcional em `--scripts-auth-ref`. |
| `--policy-repository`, `--policy-revision`, `--policy-config`, `--policy-profile` | Em conjunto, somente em policy-gate. Padrão do [Gate](https://github.com/iacstack/iac-policy-gate/tree/8f089017af714b4181af9b10e01b05e517fa3ba3) com policy-gate.yaml e basic. Opções adicionais `--policy-auth-ref` e `--deploy-policy`. |

## Preparar o destino

1. Instale Controller e motor separadamente. Confira o [perfil nativo autorizado](adr/0020-authorized-execution-profiles.md), os namespaces de stack e execução, o motor, os mapeamentos padrão e a ServiceAccount existente. Evite colisão com aliases. Restrinja publicação, versões de módulos, pods, volumes, revisão e autorização. O Argo precisa de armazenamento de artefatos para aprovação. No Tekton o perfil determina a conta efetiva. Confira a anotação do Pipeline, a integração CustomRun para aprovação e a gravação única da prévia sanitizada.
2. A imagem localhost de desenvolvimento ainda não foi publicada. Pré-carregue o digest exato ou indique uma imagem própria revisada. Inclua Python 3.11+ com sqlite3, Git HTTPS com certificados, iacstack com contrato 0.8, kubectl para Tekton, a versão exata da ferramenta e Gate v1.2.1 para policy-gate. Use UID sem privilégios e /tmp privado gravável. Confira as licenças e mantenha imagens e commits disponíveis para retomada.
3. Prepare o PVC privado NOME-work para planos, dados de revisão e travas por tentativa. Para PVC prepare também NOME-state na classe indicada. Garanta persistência, locking POSIX entre pods, acesso restrito e agendamento compatível. Use RWX se necessário entre nós. Para S3, prepare a identidade da ServiceAccount na mesma conta, bucket e acesso restrito ao prefixo e arquivos de lock. O backend usa criptografia e locking nativo. A geração não consulta contas, assume roles ou configura IAM. A plataforma e o módulo definem a região do provedor.
4. O namespace e UID da stack determinam a chave do state. O UID da execução separa tentativas. Renomear o workflow com PVC, recriar a stack ou trocar o backend exige avaliar a continuidade do state. Não há migração automática. Em caso de interrupção, inspecione os efeitos e o recibo antes de nova tentativa. Nunca reaplique um plano já reivindicado. Encerre execuções antes de remover a definição. Preserve state e evidências. Limpe apenas arquivos e prévias próprios após o prazo de retenção.

## Separar scripts, políticas e módulo

Para adaptar os scripts, copie o kit v1 preservando governed.py no diretório pai, runner.py, policy.py e platform.json. Use repositórios HTTPS e commits completos em minúsculas. O bootstrap verifica HEAD após checkout. Para Git privado a plataforma disponibiliza configuração de leitura restrita em /etc/iacstack-git/NOME/config. Informe apenas o nome. Falta de leitor, revisão, arquivo ou ferramenta interrompe a execução. Substitua os dois SHAs ilustrativos por commits aprovados.

```sh
iacstack generate workflow --preset policy-gate --name team \
  --scripts-repository https://github.com/example/platform-workflows.git \
  --scripts-path scripts/terraform --scripts-revision aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \
  --scripts-auth-ref platform-reader \
  --policy-repository https://github.com/example/infrastructure-policies.git \
  --policy-revision bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \
  --policy-config policy-gate.team.yaml --policy-profile ownership --policy-auth-ref policy-reader
```

A plataforma mapeia o alias do módulo, os caminhos aceitos e o ambiente confiável em platform.json. O exemplo usa iacstack-reference e o ambiente **reference**. Adapte a intenção se mudar o catálogo. Use módulos sem backend próprio, com dependências fixadas e arquivos de lock dos provedores quando necessários. O runner configura o backend. Inputs são dados públicos tipados do módulo e não selecionam scripts, regras ou ambiente.

A [seção 3 do walkthrough](https://github.com/iacstack/iac-policy-gate/blob/v1.2.1/docs/custom-policy-walkthrough.md#3-define-your-own-deployment-decision) explica a decisão de implantação. Configuração e perfil selecionam os checks. O runner entrega o JSON do plano salvo ao Gate com `--deploy-policy examples/deployment/deploy.rego` do mesmo checkout e `--deploy-context` gerado com ambiente da plataforma e operação validada da intenção. Um fork pode indicar outro caminho relativo. Revise as regras antes do uso. O exemplo de UAT tem escopo limitado.

O runner confere status, revisão, perfil e hashes do plano, decisão e contexto. Deny bloqueia. Erro técnico interrompe o fluxo. RequireApproval solicita revisão por uma hora vinculada ao plano e à tentativa. Allow segue para autorização técnica. Um plano de aplicação sem mudanças pode encerrar sem escrita. O Argo emite a solicitação e o Tekton usa papéis marcados. Ambos exigem autorização exclusiva antes de aplicar os bytes salvos. Verified exige novo plano que comprove convergência. O sucesso do pod é insuficiente.

## Validar e registrar

```sh
cd reviewed
iacstack contract validate workflow.yaml
iacstack contract test workflow.yaml
```

Confira a origem e os hashes em generation.lock.yaml. Os testes offline cobrem estrutura e evidência sintética. Comprove permissões e runtime separadamente. Após revisão, registre **somente workflow.yaml** com `kubectl apply -n EXECUTION_NAMESPACE -f workflow.yaml` em contexto conferido ou via PR GitOps com destino e arquivo explícitos. Com perfil compatível, um novo workflow dispensa alias e Helm upgrade. Mantenha examples/stack.example.yaml fora dessa sincronização. Confira workflowRef.name, sourceRef e inputs. Registre a intenção separadamente no namespace da stack. OnDemand e Retain exigem solicitação explícita. Continuous pode iniciar na primeira sincronização.

Os [testes locais](generate-workflow.md#validate-and-register) usam fontes locais e terminam antes de qualquer autorização real. A homologação de runtime permanece pendente.
