# Guia de migração da API beta

**[Versão 0.8.7](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.7).** Na versão anterior usada para comparação, 0.8.5, path é obrigatório e ponto não é válido. A API beta não implica estabilidade v1.

### Contrato e migração

| Campo | Comportamento |
|---|---|
| sourceRef.repository e path | Repositório obrigatório. Omitir path ou usar ponto para a raiz. Manter o caminho de um módulo existente. |
| workflowRef e pipelineRef | Mesmo nome e perfil. Usar no máximo um. Sem padrão estático, informar a referência. Geradores usam workflowRef. |
| inputs e inputRefs | JSON tipado. Referências locais exigem dependência declarada, origem e atualidade. |
| outputs | Somente saídas públicas declaradas e verificadas. |
| executionData | Evidência informativa limitada. Não dispara execução ou aprovação. |
| allowedOverrides | Limita chaves existentes no pedido individual. Não concede acesso. |

Antes de atualizar, bloquear sintaxe nova, exportar a configuração efetiva e registrar tentativas, planos, UIDs, claims, backend e lock. Aplicar os sete CRDs explicitamente e confirmar as duas versões servidas com storage alpha. Atualizar Controller, leitores, runners e por fim escritores. A troca exclusiva de apiVersion deve preservar UID, geração e número de execuções. Validar em ambiente isolado antes de prosseguir. Reverter apenas se todos os objetos e vínculos forem representáveis pela versão antiga, sem execuções incompatíveis em curso. Caso contrário, manter leitores compatíveis e corrigir adiante. Não excluir CRDs.

Na instalação nova do chart empacotado, instalar Argo separadamente no namespace argo, criar a conta externa iacstack-runner e publicar templates autorizados. O curinga fica limitado ao watch. Precedência de alias estático, perfil exato e global, sem segunda tentativa em erro. Em upgrade, fornecer explicitamente a configuração anterior. O arquivo examples/legacy-085-values.yaml só se aplica ao padrão implícito antigo. Trocar alvo exige migração explícita.

### Operação

Exemplo local, sujeito a revisão. Não aplique esta intenção a um cluster compartilhado. Use o identificador exibido e escolha apenas uma decisão após revisar o plano. Em caso de efeito incerto, inspecione o alvo antes de avaliar nova tentativa.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata: {name: demo, namespace: team}
spec:
  sourceRef: {repository: fixture, version: v1}
  pipelineRef: {name: demo}
  suspend: true
```

```sh
kubectl iacstack contract validate stack.yaml
kubectl iacstack doctor -n team --workflow demo
kubectl iacstack status demo -n team
kubectl iacstack describe demo -n team
kubectl iacstack plan demo -n team
# kubectl iacstack approve demo -n team --plan-id "$PLAN_ID"
# kubectl iacstack reject demo -n team --plan-id "$PLAN_ID"
```

O manifesto suspenso serve apenas para validar sintaxe. Os comandos de plano pressupõem outra tentativa ativa e revisável. Use status --legacy, -o json ou plan --raw para scripts. AGE mede a idade da stack. doctor observa recursos, sem testar execução ou confirmar acesso ao backend. Para Tekton use --engine tekton --engine-namespace NS --account SA. Para uma configuração explícita, verifique o perfil efetivo separadamente.

### Runners de referência

Prepare instala por versão exata no volume da tentativa. Configure TERRAFORM_VERSION=1.17.3 ou OPENTOFU_VERSION=1.13.13, ou o par ANSIBLE_CORE_VERSION=2.21.7 e ANSIBLE_RUNNER_VERSION=2.4.3. Por exemplo, TERRAFORM_VERSION=1.17.2 seleciona o segundo pin. IACSTACK_OFFLINE_MIRROR aponta para diretório local com pacotes oficiais verificados. Preserve o digest fora do volume gravável e reutilize a mesma ferramenta e o plano salvo entre etapas. A versão da fonte é independente.

> **Runners de referência:** Estas imagens foram criadas para simplificar a adoção e a experimentação. Terraform, OpenTofu, Ansible Core e Ansible Runner são baixados e instalados em tempo de execução, conforme as versões configuradas. Isso pode aumentar o tempo de execução do workflow e exige acesso a uma fonte de distribuição aprovada ou cache verificado. Para ambientes produtivos, recomendamos utilizar uma imagem de runner dedicada e versionada, com as ferramentas e dependências necessárias já instaladas, testadas e mantidas pelo time de plataforma. O IaC Stack suporta as duas abordagens por meio do mesmo contrato de execução.
