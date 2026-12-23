# RFC-001 — Integração oficial entre IaC Stack Controller e IaC Policy Gate

- **Status:** Concluída em 2026-12-22 (escopo de integração e aprendizado); perfil reforçado homologado em laboratório
- **Roadmap:** Q1 2027 · Sprint 1
- **Baseline:** IaC Stack Controller v0.4.0 e IaC Policy Gate v1.1.0

## 1. Contexto e objetivo

O IaC Stack Controller e o IaC Policy Gate são produtos independentes, com responsabilidades complementares.

O IaC Stack coordena o ciclo de vida das mudanças de infraestrutura a partir da API do Kubernetes. O Policy Gate avalia planos Terraform/OpenTofu utilizando políticas versionadas e produz uma decisão estruturada sobre a mudança.

O objetivo desta RFC é estabelecer uma integração oficial, reproduzível e homologada entre os dois produtos, permitindo que times de plataforma adotem um fluxo completo de provisionamento, governança, aprovação, reconciliação de drift e auditoria.

A integração deve aproveitar os contratos já existentes, sem introduzir dependência direta entre os binários ou exigir mudanças no código Go nesta primeira etapa.

## 2. Princípios de arquitetura

- O IaC Stack Controller continua agnóstico à ferramenta de execução e ao motor de políticas.
- O Policy Gate continua sendo um CLI independente, executável em qualquer pipeline compatível.
- O Argo Workflows é responsável por orquestrar as etapas de execução e governança.
- Terraform/OpenTofu continuam responsáveis por plan, apply e state.
- A integração é opcional e reutilizável por meio de um WorkflowTemplate oficial.
- A decisão de política não substitui aprovação humana, autorização técnica ou controle de acesso.
- Os contratos públicos existentes devem permanecer compatíveis.

Não será criada uma API HTTP no Policy Gate nem uma comunicação direta entre ele e o controller. A comunicação acontece pelos contratos de execução, relatórios JSON e artefatos do workflow.

## 3. Arquitetura proposta

```text
Git / Kubernetes API
         │
         ▼
    IaCStack (CR)
         │
         ▼
 IaC Stack Controller
         │
         ▼
    Argo Workflows
         │
         ▼
 Terraform / OpenTofu Plan
         │
         ▼
    IaC Policy Gate
         │
         ├── Allow ──────────────────┐
         │                           │
         ├── RequireApproval         │
         │       │                   │
         │       ├── Approve ────────┤
         │       └── Reject → Block  │
         │                           │
         └── Deny ──────────→ Block  │
                                     ▼
                          Autorização técnica
                                     │
                                     ▼
                              Apply + Verify
                                     │
                                     ▼
                           Status + Evidências
```

Os resultados retornam pelo contrato de execução existente, permitindo acompanhamento pela API do Kubernetes e pelo `kubectl iacstack status`.

O mesmo fluxo é utilizado para checagens periódicas de drift, reconciliações sob demanda e solicitações originadas por integrações externas.

## 4. Divisão de responsabilidades

**IaC Stack Controller**
- Observa a intenção declarada na IaCStack.
- Coordena as tentativas de execução.
- Mantém exclusividade por stack, dependências e reconciliação.
- Controla a autorização técnica quando habilitada.
- Acompanha o resultado publicado pelo workflow.
- Expõe status e diagnóstico pelos contratos existentes.

**IaC Policy Gate**
- Recebe o JSON completo do plano Terraform/OpenTofu.
- Executa os checks selecionados pelo perfil.
- Produz findings, severidades, checks inconclusivos e informações de proveniência.
- Avalia a política de decisão de deployment, quando configurada.
- Retorna uma decisão estruturada e seu motivo.
- Não executa apply, não concede aprovação e não altera recursos do Kubernetes.

**Argo Workflows**
- Organiza a sequência de preparação, plan, avaliação, aprovação, apply e verificação.
- Executa o Policy Gate como uma etapa do workflow.
- Interpreta a decisão e aplica as regras de roteamento.
- Garante a integridade do plano avaliado e aprovado.
- Publica evidências e diagnósticos conforme o contrato do IaC Stack.

**Time de plataforma**
- Define políticas, perfis, contextos autorizados e regras de aprovação.
- Controla versões dos workflows e das imagens de execução.
- Define credenciais, RBAC, retenção de artefatos e controles operacionais.

## 5. WorkflowTemplate oficial

Disponibilizar um WorkflowTemplate de referência, registrado por um alias dedicado, por exemplo, `policy-governed`.

O template deverá ser opt-in e não substituir os workflows de aplicação direta, aprovação ou governança já existentes.

A implementação deverá contemplar Terraform e OpenTofu, reutilizando o máximo possível da pipeline já homologada.

Etapas principais:

1. Preparar workspace, código, versão e contexto confiável.
2. Inicializar o backend e validar o vínculo com o ambiente de destino.
3. Gerar e preservar o plano binário.
4. Gerar o JSON completo a partir desse mesmo plano.
5. Executar o Policy Gate utilizando um binário e políticas com versões fixadas.
6. Validar o relatório, a decisão e o vínculo com o plano.
7. Publicar o resumo da decisão e o artefato de revisão.
8. Encaminhar para aplicação, aprovação ou bloqueio.
9. Verificar a autorização técnica e a integridade do plano imediatamente antes do apply.
10. Aplicar o plano autorizado, verificar o resultado e publicar o registro terminal.

O Policy Gate precisa receber o JSON completo produzido por `terraform show -json` ou `tofu show -json`. Não basta reutilizar o JSON reduzido de entrada das políticas OPA atuais do IaC Stack.

## 6. Contrato de decisão

A integração utilizará a decisão de deployment já disponibilizada pelo Policy Gate:

- `Allow`: mapeada para `AutoApply` no diagnóstico do IaC Stack. A execução poderá prosseguir quando os demais controles permitirem.
- `RequireApproval`: o workflow aguarda aprovação explícita, vinculada ao plano correto.
- `Deny`: a execução é bloqueada, sem apply.
- Erro técnico, relatório inválido ou decisão ausente: a execução falha de forma segura, sem aplicar alterações.
- Plano sem mudanças: mantém o tratamento `NoChanges`, sem apply. A política de avaliação de planos sem mudanças deve ser explícita e preservar os resultados de segurança, sem autorizar mutações.

O exit code do Policy Gate não representa sozinho uma autorização:

- `0`: avaliação concluída, inclusive quando a decisão for Deny ou RequireApproval.
- `2`: erro de argumento, configuração ou avaliação.

O workflow deve interpretar o campo de decisão estruturada, não assumir que exit code zero significa que o apply está liberado.

Não poderá haver fallback para aplicação direta em caso de indisponibilidade ou falha do Policy Gate.

## 7. Contrato de evidência

Cada tentativa deverá possuir uma identidade rastreável, relacionando intenção, plano, decisão, aprovação e resultado.

A evidência deve ser separada em dois momentos.

### 7.1. Evidência de avaliação e revisão

Publicada antes da aprovação ou da aplicação, de forma imutável e sanitizada:

- Versão do schema da evidência.
- Namespace, nome e UID da stack.
- Identificador da tentativa, UID do workflow e hash da intenção.
- Revisão imutável do código de infraestrutura.
- Motor de execução e sua versão.
- Digest do plano binário.
- Digest do JSON efetivamente avaliado pelo Policy Gate.
- Versão do Policy Gate.
- Perfil de avaliação.
- Revisão e digest do conteúdo do pacote de políticas.
- Digest da política de deployment e do contexto de avaliação.
- Decisão, motivo e resumo dos findings.
- Referência ao relatório de revisão.
- Gatilho ou referência da solicitação de reconciliação, quando disponível.

Os digests do pacote de checks, da política de deployment e do contexto são informações distintas e não devem ser confundidas.

### 7.2. Evidência terminal

Publicada ao finalizar a tentativa, vinculada à evidência anterior:

- Identidade da execução e do plano.
- Referência e digest da evidência de avaliação.
- Resultado da aprovação, quando necessária.
- Referência ao registro da aprovação e seu vínculo com o plano.
- Horário da decisão e da execução, conforme evidências disponíveis.
- Resultado funcional: Verified, NoChanges, Blocked ou Cancelled, ou diagnóstico de falha operacional.
- Resultado da verificação pós-apply, quando aplicável.

A identidade de quem aprovou só deve ser registrada quando obtida de uma fonte confiável, como auditoria do Kubernetes devidamente configurada. O CR de aprovação atual não fornece por si só um nome de usuário autenticado. Na ausência dessa evidência, a identidade deve permanecer indisponível, e não ser inferida.

Uma falha ou interrupção pode deixar a tentativa com evidência parcial. O workflow não deverá fabricar um resultado final de sucesso.

## 8. Integração com status e CLI

O IaC Stack v0.4.0 já possui um mecanismo para projetar informações de política no `kubectl iacstack status`.

O workflow deverá aproveitar inicialmente os envelopes de progresso e resultado existentes, publicando os diagnósticos:

- `policyDecision`
- `policyWorkflowUID`
- `policyReportRef`

A decisão deve ser vinculada ao UID do workflow correspondente à tentativa exibida.

Exemplo de saída do comando:

```json
{
  "namespace": "platform-system",
  "name": "network-uat",
  "state": "blocked",
  "execution": {
    "sequence": 8,
    "phase": "Blocked",
    "workflowUID": "wf-a",
    "policy": {
      "decision": "Deny",
      "reason": "PolicyDenied",
      "reportRef": "policy-report"
    }
  }
}
```

A informação `execution.policy` já é uma projeção da CLI baseada nos dados do status. Não será necessário criar inicialmente um novo campo na CRD.

O workflow deverá manter o diagnóstico durante a espera por aprovação e publicá-lo novamente no resultado terminal, sempre com a identidade correta.

Uma decisão de uma tentativa anterior não pode ser apresentada como decisão de uma nova tentativa ou de um pedido pendente.

O status deve permanecer compacto. Findings detalhados, relatórios e digests complementares pertencem aos artefatos de evidência. Nenhuma alteração no schema atual da CLI será necessária caso os campos existentes atendam aos requisitos.

## 9. Segurança e integridade

O fluxo oficial deverá seguir os seguintes controles:

- Fixar versões das imagens, do Policy Gate e das políticas utilizadas.
- Obter contexto de execução de configuração confiável, não de dados arbitrários de um PR.
- Validar o vínculo entre plano binário, plano JSON, decisão e aprovação.
- Aplicar exclusivamente o plano avaliado e autorizado.
- Invalidar a aprovação anterior quando houver um novo plano.
- Manter o mecanismo existente de autorização técnica, incluindo o grant e claim quando aplicável.
- Respeitar o locking do state, isolamento de namespaces e permissões do ambiente.
- Não publicar credenciais, tokens, URLs assinadas, state ou planos completos no status e nos logs.
- Aplicar acesso restrito e retenção adequada aos relatórios e artefatos.
- Não conceder novos acessos ao controller ou à CLI sem necessidade comprovada.

A decisão do Gate não poderá sobrepor bloqueios operacionais ou de autorização existentes.

## 10. Reconciliação de drift

Quando uma mudança for detectada fora da esteira, o controller poderá iniciar uma nova tentativa conforme a configuração de reconciliação.

Essa tentativa realizará um novo plan e passará pelas mesmas etapas de avaliação de política e autorização:

- Drift permitido: correção automática conforme as regras configuradas.
- Drift que exige aprovação: aguarda revisão humana.
- Drift bloqueado: registra a decisão e não aplica.
- Sem drift: registra o resultado correspondente, sem alteração.

Cada tentativa gera sua própria evidência. Uma reconciliação periódica, um retry ou um pedido externo não poderá reaproveitar autorização de um plano obsoleto nem contornar políticas.

## 11. Estratégia de homologação

Utilizar Kind como ambiente principal da integração, sem depender de uma conta AWS.

Executar os seguintes cenários com Terraform e OpenTofu:

1. Avaliação com Allow e aplicação bem-sucedida.
2. RequireApproval, aprovação explícita, apply e verificação.
3. RequireApproval seguido de rejeição, sem apply.
4. Deny, sem apply.
5. Erro técnico do Policy Gate, sem apply.
6. Ausência de mudança, sem apply.
7. Drift detectado e corrigido automaticamente.
8. Drift detectado e encaminhado para aprovação.
9. Drift bloqueado pela política.
10. Modificação do plano após avaliação, com bloqueio da execução.
11. Nova tentativa sem carregar decisão ou aprovação anterior.
12. Continuidade do diagnóstico entre avaliação, aprovação e resultado terminal.
13. Isolamento de acesso ao status, relatórios e aprovação entre namespaces.
14. Recuperação de falhas e interrupções, sem duplicação indevida de apply.

A demo principal deverá utilizar recursos locais reais e políticas compatíveis com o ambiente Kind. Os controles AWS FSBP, como EC2.19, poderão ser demonstrados separadamente com planos de teste offline; isso não equivale a provisionar AWS em Kind.

A integração AWS real poderá ser homologada posteriormente em sandbox, como complemento à validação local.

## 12. Documentação e experiência de adoção

Publicar a integração nos dois sites, em inglês e português:

- https://iacstack.io
- https://policygate.iacstack.io

A documentação deverá apresentar:

- Diagrama da arquitetura integrada.
- Responsabilidade de cada componente.
- WorkflowTemplate e alias de exemplo.
- Instalação e pré-requisitos.
- Exemplo mínimo de IaCStack utilizando o workflow integrado.
- Configuração de perfil e política de deployment.
- Exemplo de decisão e saída do status.
- Como revisar um relatório e aprovar ou rejeitar.
- Como interpretar erros e executar o laboratório local.

Também ajustar as referências cruzadas nas homes e o texto de Quickstart na página de laboratórios em português do Policy Gate.

A experiência deve permitir que o visitante compreenda os produtos separadamente e descubra a integração como uma opção, sem tornar um produto dependente do outro.

## 13. Sequência de implementação

**PR 1 — Contrato e desenho da integração**
- Registrar esta RFC.
- Definir o formato de evidência e vinculação ao plano.
- Reutilizar os contratos de execução e diagnóstico existentes.

**PR 2 — WorkflowTemplate oficial**
- Implementar a pipeline de referência Terraform/OpenTofu.
- Consumir o relatório do Policy Gate.
- Implementar roteamento, aprovação, bloqueio e publicação de evidências.

**PR 3 — Validação automatizada**
- Implementar testes de contrato e cenários Kind.
- Verificar decisão, integridade, autorização e continuidade da reconciliação.
- Corrigir limitações encontradas, sem expandir o controller desnecessariamente.

**PR 4 — Documentação e demonstração**
- Publicar guia integrado, exemplos e laboratório.
- Gravar demonstração curta do fluxo completo.
- Preparar testes com os pilotos externos até o fim de janeiro.

## 14. Fora do escopo desta RFC

- Criar uma API HTTP para o Policy Gate.
- Criar dependência direta entre os binários.
- Adicionar um motor de políticas ao controller.
- Substituir os workflows existentes.
- Tornar Policy Gate obrigatório para usar o IaC Stack.
- Criar um novo mecanismo de aprovação.
- Implementar MCP, SARIF ou Backstage nesta etapa.

Essas evoluções serão tratadas nas respectivas etapas do Roadmap 2027.

## 15. Critérios de conclusão

A integração foi considerada entregue no escopo inicial quando:

- Os WorkflowTemplates didáticos oficiais estiverem disponíveis e documentados.
- As decisões do Policy Gate forem corretamente interpretadas pelo workflow.
- A aplicação respeitar a política, aprovação e autorização técnica.
- A vinculação das evidências ao plano e à tentativa corretos estiver homologada no perfil de laboratório.
- O status e a CLI exibirem a decisão sem informações obsoletas.
- O fluxo completo estiver validado em Kind com Terraform e OpenTofu.
- A documentação permitir que outro usuário reproduza a integração.
- Os contratos públicos existentes continuarem compatíveis.

**Decisão arquitetural central:** integrar os produtos pelos workflows e contratos já existentes, mantendo a independência de ambos. A primeira entrega é uma integração oficial homologada, não uma refatoração dos produtos. Mudanças nos binários só deverão ser propostas se houver uma limitação comprovada durante a homologação.

## Referências dos contratos existentes

- [Contrato de execução do IaC Stack](../iacstack-execution-contract.md)
- [Aprovação gerenciada](../managed-approval.md)
- [Roadmap do produto](../product-roadmap.md)
- [Deployment policy do IaC Policy Gate v1.1.0](https://github.com/iacstack/iac-policy-gate/blob/v1.1.0/docs/deployment-policy.md)


## 16. Registro de qualificação — 2026-12-22

O perfil reforçado passou pela matriz normativa em Kind com os dois motores e por revisão independente de código/evidência. Os guias didáticos completos foram publicados em inglês e português. Em 2026-12-22, o mantenedor encerrou a RFC-001 no escopo da integração homologada e do exemplo público reproduzível. A publicação de um segundo workflow com controles avançados não é requisito desta entrega.

A adoção possui dois níveis, sem alterar os critérios de segurança desta RFC:

1. [Guia de aprendizado EN](../../website/content/docs/tutorials/policy-gate.md) / [PT-BR](../../website/content/docs/tutorials/policy-gate.pt-br.md): workflow completo e opt-in para aprender Plan → Gate → decisão → apply/revisão/bloqueio. Usa aprovação nativa Argo, plano salvo e autorização técnica. Não oferece a evidência imutável nem a aprovação gerenciada do perfil reforçado; não é certificado por esta matriz.
2. [Segurança EN](../../website/content/docs/tutorials/secure-workflows.md) / [PT-BR](../../website/content/docs/tutorials/secure-workflows.pt-br.md): controles de integridade, evidência, aprovação, isolamento e confiança. A implementação reforçada executável e a evidência detalhada permanecem na trilha de laboratório sob revisão do mantenedor. Um fragmento ilustrativo de ConfigMap não substitui esse workflow completo.

O pacote de aprendizado é disponibilizado em `website/static/examples/policy-gate/source.zip`; o manifesto e o ZIP são conferidos byte a byte contra o YAML/scripts renderizados pelo Hugo. Seu resultado de consumo real é registrado em [rfc-001-validation.md](rfc-001-validation.md), separado da matriz reforçada.

### Resultado do perfil reforçado

**28/28 casos** (14 Terraform + 14 OpenTofu), **30/30 vínculos de recibos**, **6/6 negativos live adicionais de evidência**. A revisão independente recalculou o digest de 53 fontes, conferiu scripts/políticas/hooks efetivos, os 24 pares finais de revisão/terminal, aprovação/claim/status, 78 hashes de recibos preservados e cleanup. Sete testes offline de contrato/coleta passaram; testes puros não são contados como cenários live.

Fonte executada: SHA-256 `f0fff76187d79f585d86dcdc75055e7ae3ee8e83bef23f9ad7bcf16b1bf1414b`. O snapshot anterior `a72907fe792d19fa107913036cb5c991a993647e19982a389c394e1baf03b09a` permanece reprovado no requisito de imutabilidade, apesar de suas contagens originais. Uma execução interrompida após perda do artifact store também foi invalidada. O aceite usa somente a nova execução limpa, sem completar recibos com outro snapshot.

| L001 | Critério observado em ambos os motores | Resultado |
| --- | --- | --- |
| 01 | Allow, claim do plano exato, ConfigMap real e Verified | PASS |
| 02 | RequireApproval, aprovação gerenciada explícita, apply e verificação | PASS |
| 03 | Rejeição gerenciada, sem claim/apply e alvo inalterado | PASS |
| 04 | Deny, sem claim/apply e alvo inalterado | PASS |
| 05 | Gate com erro técnico real (exit 2), sem claim/apply | PASS |
| 06 | NoChanges, sem novo apply e resourceVersion inalterado | PASS |
| 07 | Drift real corrigido pelo caminho Allow | PASS |
| 08 | Drift real encaminhado à aprovação e verificado | PASS |
| 09 | Drift real negado, sem correção indevida | PASS |
| 10 | Plano binário adulterado após avaliação: bloqueado antes do claim | PASS |
| 11 | Novo Workflow/Plan ID, sem decisão/aprovação obsoleta | PASS |
| 12 | CLI/status vinculados ao mesmo Workflow durante espera e terminal | PASS |
| 13 | Leitura de status, artifact e aprovação com identidades separadas | PASS |
| 14 | Restart do Controller com claim ativo, mesmo Workflow e um apply | PASS |

Negativos adicionais: runner sem patch/update/delete de evidência, create duplicado recusado, API immutable aplicada, reader e workflow recusando revisão excluída ou recriada com outro UID após revisão. Ausência/recriação não produziram claim, Pod apply ou alvo novo.

### Decisões concretas de evidência

- Revisão autoritativa: ConfigMap immutable por Workflow UID, contendo JSON sanitizado e manifesto de hashes; runner somente create/get no namespace de evidência.
- Plan ID: `SHA256(SHA256(bytes(binding.sha256)) + "\n" + ConfigMapUID + "\n")`. O manifesto inclui os digests de plano binário, JSON avaliado, relatório, políticas/contexto, fonte e revisão. O UID impede tratar uma recriação de mesmo nome como o objeto revisado.
- Reader exige schema conhecido, RequireApproval atual, identidade stack/intenção/Workflow, UID/digest/Plan ID correspondentes. O apply repete a integridade antes da autorização e antes do claim.
- Terminal: segundo ConfigMap immutable, publicado antes do resultado, vinculado à revisão, Plan ID e tentativa; UID/ref conferidos com o status. A coleta exige ambos os registros Kubernetes. A cópia de artifact é conveniente, sem ser autoridade isolada.
- Resultado sanitizado e escopo reproduzível: [registro de validação](rfc-001-validation.md). Os dados brutos continuam privados; nenhum plano/state, kubeconfig, credencial ou log bruto é publicado.

### Limites e critérios que não foram fechados

Runner/workflow, administradores e control plane são confiáveis. Permissão de patch em status não é uma política de admission claim-only. Não foi homologado executor malicioso, IAM/WORM cloud, backup fora do cluster ou recuperação após perda de etcd/node/backend/engine durante apply. O restart testado mantém o runner ativo; não promete exactly-once para sistemas externos. Sem audit log autenticado, ator humano não é inferido a partir do CR.

O Argo desta baseline traduz Kubernetes Forbidden na rota de artifact em HTTP 500. A prova de isolamento exigiu o Forbidden real no servidor e a recusa API, além de HTTP 200 para o leitor autorizado sem acesso a Secret; um 500 genérico não foi aceito como prova. Action/schema/decisão ausentes são exercitados por testes de parser/reader; o erro técnico do Gate é live.

Cleanup do run reforçado aprovado: cluster ausente, zero containers/volumes próprios remanescentes e zero deltas não classificados de volumes/redes; clusters concorrentes preservados. Imagens/build/downloads verificados ficam como cache declarado. Sem AWS, EKS, custos cloud, mudança de produto Go/CRD/Helm ou nova release/tag.

**Decisão de encerramento (2026-12-22):** a integração foi homologada com Terraform e OpenTofu em Kind e os exemplos didáticos foram publicados. O perfil reforçado e suas evidências permanecem no Labs como referência técnica; não se exige publicação de seu pacote portátil. A homologação AWS, demonstração gravada e pilotos externos seguem como entregas independentes do roadmap. Esta decisão não altera os resultados, limites de segurança ou identidades dos artefatos testados.

### Atualização de documentação e aliases atuais — 2026-12-22

O [checkpoint de aliases e exemplo estático](rfc-001-alias-validation.md) registra a nova identidade do pacote de aprendizado e sua validação nos dois motores, incluindo os padrões2/true do Controller. As matrizes anteriores permanecem imutáveis e os escopos reforçado/didático continuam separados. Essa atualização conclui a publicação didática; a disponibilização de um pacote reforçado separado deixou de ser requisito de encerramento por decisão do mantenedor.
