# IaCStack E2E em Kind

A bateria sobe um cluster Kind exclusivo e instala o CRD, o controller e o Argo Workflows. Execute sob demanda, a partir da raiz deste repositório, com Docker em execução, Docker Buildx, Kind, kubectl, Helm, curl, Go 1.26.12 (a versão de go.mod), Python 3 e PyYAML. Go e curl precisam estar no PATH: a bateria compila a CLI local para verificar o mesmo caminho usado pelo leitor, e usa curl para testar acesso autorizado aos artefatos. O preflight recusa a ausência dessas ferramentas antes de criar imagens ou cluster. O primeiro uso baixa as imagens, o chart do Argo e o provider Kubernetes do binário escolhido.

```bash
python3 -m pip install PyYAML
python3 tests/e2e/run.py --engine terraform
```

O padrão local é `tofu` quando `--engine` é omitido. A mesma seleção vale para o workflow de referência, o workflow independente e o Job que prepara o state brownfield.

No GitHub, abra **Actions → IaCStack E2E em Kind → Run workflow** para rodar Terraform e OpenTofu. A matriz completa roda também diariamente às 05:00 UTC e é obrigatória antes de publicar uma release (ou reaproveitada para o mesmo SHA). PRs que alteram a própria bateria executam a matriz completa; as demais mudanças relevantes executam o perfil smoke, com OpenTofu e cenário quickstart. Veja [estratégia CI](../../docs/ci-validation.md). A execução sob demanda distribui a bateria entre governança, workflow independente, lifecycle, recuperação, mudanças durante a execução e adoção. Cada grupo publica somente `summary.json`: identidade Git (commit/tree), motor, grupo, cenários selecionados e resultado nativo do step com seu código de saída, quando conhecido. O resumo descreve a execução do grupo; não atribui resultados individuais a partir dos logs. Os diagnósticos completos e o stdout/stderr da bateria ficam no runner durante o job, sem upload nem garantia de retenção após a destruição da VM. O artefato de resumo é retido por sete dias. Falhas e resultados incompletos continuam falhando os mesmos gates. Para investigar com diagnósticos completos, reproduza localmente em ambiente privado com `--diagnostics DIRETORIO`; revise o conteúdo antes de compartilhá-lo.

Há dois workflows reais. A referência usa o runner e os módulos OPA da fixture. A fixture usa Git local e backend Kubernetes e guarda os artefatos em um endpoint S3 de teste (Moto). O workflow independente usa outro template, sem OPA, e tem variantes com e sem claim. O binário selecionado gerencia ConfigMaps no Kind e os testes alteram esses ConfigMaps diretamente para detectar drift e conferir a remediação. Os comandos passam um kubeconfig exclusivo ao kubectl e ao Helm.

| Cenário | Aceite |
| --- | --- |
| `ondemand-governance` | Candidata RFC-003: OnDemand sem execução implícita; seis pedidos individuais com OPA/plan real, Allow, Deny, Reject, aprovação correta, replay de decisões antigas e NoChanges. Compara UID/resourceVersion/dados do alvo e vínculo RequestUID/WorkflowUID/intent/claim. |
| `reconciliation-triggers` | Agenda cron e reconciliação sob demanda: aceite Kubernetes, RBAC por destino, aprovação, deduplicação e reinício. |
| `quickstart` | Manifests do quickstart: criação, atualização e correção de drift no ConfigMap; upgrade, rollback e desinstalação do chart. |
| `governed` | Criação por AutoApply, atualização aprovada, NoChanges, drift com remediação automática e com aprovação, Deny, substituição no diff e verificação do log, do artefato e do resumo do plan. |
| `independent` | Apply, drift automático e mudança permitida por template sem OPA, além de uma variante com claim. |
| `approvals` | Rejeição, expiração e tentativa de aprovar depois que outra revisão substituiu a anterior. |
| `dependencies` | Perda de Ready cancela a tentativa antes do claim, e o retorno da dependência inicia outra tentativa. |
| `retries` | Três retries, esgotamento persistido após reinício do controller, drift parado e retry manual sem replay da anotação. |
| `disappearance` | Workflow removido antes do claim, depois do claim e em integração sem handshake. |
| `deletion` | Retain, destroy explícito e retry de teardown rejeitado preservando o alvo. |
| `suspended-deletion` | Teardown após retirar a suspensão, com mudança de alvo bloqueada e aprovação do alvo original. |
| `concurrency` | Claims de stacks independentes em paralelo e coalescência de alterações enquanto um claim está ativo. |
| `approved-stale` | A CLI recusa o claim de um plano aprovado cuja intenção mudou, mesmo com o controller temporariamente parado. |
| `restart-active` | O controller reinicia com um gate aberto e outro workflow em Applying. O gate, o claim e as duas identidades são preservados. |
| `changed-target` | Uma mudança externa após o plan faz a revalidação abortar o apply antes do claim. |
| `partial-apply` | O segundo recurso falha após a criação do primeiro. O retry converge e preserva o UID do primeiro recurso. |
| `brownfield` | Um Job legado grava o state e cria o recurso. A adesão ao mesmo backend resulta em NoChanges e preserva o UID. |

Use `--scenario` várias vezes para rodar um recorte. Cada espera tem limite ajustável com `--timeout`.

```bash
python3 tests/e2e/run.py --scenario governed --scenario independent --keep-cluster
```

A bateria imprime o diretório de diagnóstico com status dos CRs e workflows, eventos e logs. Por padrão, apaga o cluster ao terminar. Com `--keep-cluster`, também imprime o nome e o kubeconfig para inspeção manual.

```bash
kubectl --kubeconfig CAMINHO -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Para inspeção visual, abra `https://localhost:2746` com a autenticação de cliente da instalação. A automação confere a saída do nó e o artefato pela API. A aparência do gate continua sendo um aceite visual. O ensaio no EKS cobre em separado Pod Identity, S3 AWS, roles e rede.

## Governança individual da candidata RFC-003

O cenário `ondemand-governance` exige Controller/CLI candidatos com `IaCStackRunRequest`; não se aplica à v0.4.0. Reutiliza o YAML, scripts de plano salvo/integridade e políticas da fixture `governed`, sem modificá-los. Um overlay exclusivo de teste acrescenta o anúncio de aprovação gerenciada, seu envelope no Suspend e `IACSTACK_WORKFLOW_UID` no claim. Nenhum hook entra nos exemplos públicos.

```bash
python3 tests/e2e/run.py --engine terraform --scenario ondemand-governance
python3 tests/e2e/run.py --engine tofu --scenario ondemand-governance
```

O cenário preserva o bootstrap original: o recorte manual usa uma réplica e namespace restrito como fixture explícita; a bateria completa usa os seus caminhos Helm existentes. Não é um teste de HA nem altera os defaults do produto (duas réplicas/watch global).

O alias Gov é registrado no bootstrap somente quando o cenário participa da seleção (inclusive no default). Ele entra nos values antes de instalar Helm; o ConfigMap imutável e seu hash continuam sob controle do chart e sobrevivem a upgrade/rollback. O cenário confere o registro efetivo e instala seu template/script, sem editar o ConfigMap do controller ou reiniciar seu Deployment.

O campo permitido para override é apenas `cidr`, limitado por enum e pattern; source, policy, workflow e controles continuam fixos. A criação dos pedidos usa o administrador do lab. O reviewer recebe apenas leitura de stack e criação de decisões, sem alterar Workflow, ler Secrets ou criar RunRequest. Duas cópias de decisões antigas (Reject e Approve) precisam ser recusadas pelo novo WorkflowUID; só o administrador remove esses registros inválidos de teste antes da decisão correta.

`ondemand-governance.json` registra os sete checkpoints e identidades/hashes sanitizados. Nos caminhos sem apply, exige nodes explicitamente Skipped/Omitted e o mesmo UID/resourceVersion/hash de dados do alvo. No sucesso, exige um único Workflow por RequestUID, um Apply Pod bem-sucedido e claim do hash exato do plano. Isso evidencia as execuções observadas; não promete efeitos externos exatamente uma vez. As assertions offline são testadas antes do Kind no CI. Resultados do perfil stock de outra revisão não são herdados por esta revisão.

## Evoluir a bateria

- Acrescente uma regressão ao cenário existente quando ela exercitar o mesmo fluxo. Crie um cenário separado para um comportamento com preparação própria.
- Verifique o status do `IaCStack` e o estado do recurso no destino. Use condições observáveis para sincronizar a execução.
- Para um cenário novo, registre-o em `SCENARIOS`, inclua-o em um grupo do workflow e documente o resultado esperado na tabela acima.

Para inspecionar o cluster depois da execução, use `--keep-cluster` e o kubeconfig impresso. Ao terminar, remova o cluster com `kind delete cluster --name <nome-impresso>`. Remova as imagens locais do teste pelas tags com o mesmo nome de cluster e apague o kubeconfig de diagnóstico quando ele não for mais necessário.
