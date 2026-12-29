# Referência de workflow Ansible (Argo)

[English](README.md)

**Candidata de referência, contrato v0.8.5; homologação de runtime pendente.** Não altera os Quickstarts, o Controller ou o gerador da CLI.

A intenção declara `sourceRef`, versão imutável e inputs. O workflow é genérico, sem VPC, EC2, NGINX ou provedor fixo:

1. **Prepare:** baixa o projeto autorizado, congela inputs e instala requirements em um PVC privado por execução; informa o binding.
2. **Check:** usa check mode somente se o projeto tiver sido qualificado pela plataforma; caso contrário, valida a sintaxe. Isso não prova ausência de drift.
3. **Authorization:** vincula a solicitação ao projeto, tentativa, inputs e evidência de check.
4. **Apply:** valida novamente a evidência, obtém o claim exclusivo, executa o Ansible Runner e só confirma Verified se o playbook terminar com suas próprias verificações bem-sucedidas.

A autorização é técnica; aprovação de negócio/humana é uma etapa independente. Não se pula o apply apenas porque o check não prevê mudança, e um apply idempotente não é declarado NoChanges de Terraform. Esta referência é OnDemand/Retain, sem destroy ou perfil de drift read-only.

O projeto revisado fornece `playbook.yml`, `inventory.yml` e, se necessário, `requirements.yml` (roles/collections) e `requirements.txt`. Os inputs chegam como `deployment.*`; o inventário e as verificações pertencem ao playbook. A imagem genérica já deve ter Ansible Core/Runner e a CLI do IaC Stack. SDKs, binários de transporte e credenciais específicos são definidos pela plataforma, em runtime ou imagem derivada.

Copie o diretório de referência para o repositório de plataforma, configure o digest da imagem e edite `platform.json` com as origens/revisões exatas autorizadas, inputs permitidos e chaves de binding. Por padrão não há origem autorizada. A plataforma precisa impor validação de inputs/tenant e permissões do alvo, proteger o ConfigMap e PVC, além de configurar o perfil Argo com ControllerClaimV1. Consulte os comandos e os exemplos no [guia completo](README.md).

Depois da revisão, use `kubectl apply -k . -n EXECUTION_NAMESPACE` e liste a definição com `kubectl iacstack workflows list`. A referência não exige alteração no código do Controller nem do plugin. O exemplo local apenas verifica dados no próprio runner. Não foi exercitado em Kind ou EKS; antes de usar em recursos reais, homologue o runner publicado, transporte, PVC, comportamento do playbook, claims e resultados.
