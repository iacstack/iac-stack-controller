---
title: Execução em múltiplas contas
description: Compare um cluster central com execução distribuída por conta e veja como ficam acesso, estado e operação.
weight: 5
---

**Arquitetura de referência.** Considere Compras e Faturas, cada uma em sua conta AWS, no mesmo ambiente. A decisão é onde o IaC Stack e o Argo Workflows executam, não onde o Terraform guarda o state. Nos dois modelos, cada stack mantém a propriedade do seu state, com backend e chave explícitos e locking quando suportado.

## Modelo A: execução centralizada

```text
Operadores → SSO / Argo Server central
Conta Plataforma · EKS central
  IaC Stack → Argo Workflows → runners
    Runner Compras → role Compras → APIs AWS da conta Compras
    Runner Faturas → role Faturas → APIs AWS da conta Faturas
```

Há um cluster executor nesse recorte. Compras e Faturas podem ter clusters de aplicação próprios, mas o IaC Stack não precisa ser instalado neles para operar recursos pelas APIs da AWS. Se o workflow também opera **dentro** de um cluster remoto, como pelo provider Kubernetes ou Helm, ele precisa de conectividade à API Kubernetes e autorização nesse cluster. Uma role AWS não concede isso automaticamente.

Use um ServiceAccount de execução por domínio, vinculado a uma identidade de workload e a uma role de destino com o menor escopo necessário. Na AWS, isso pode ser feito com [EKS Pod Identity e target roles](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-assign-target-role.html): a cadeia usa AWS STS para assumir a role da conta de destino. A plataforma define e protege o vínculo domínio → identidade → conta; quem solicita uma stack não escolhe um ARN arbitrário. Confirme a conta efetiva antes de plan e apply. Configure e teste separadamente o acesso do backend e o do provider; um não implica o outro.

## Modelo B: execução distribuída

```text
Operadores → mesmo IdP → dois Argo Servers, se a UI for usada

Conta Compras · EKS Compras
  IaC Stack → Argo Workflows → runner → role local Compras

Conta Faturas · EKS Faturas
  IaC Stack → Argo Workflows → runner → role local Faturas
```

Cada conta mantém seu cluster executor, sua instalação e sua identidade de workload. O catálogo de templates e políticas pode vir do mesmo Git com versões fixadas; mudanças de versão podem ser promovidas por cluster.

Se cada instalação expõe a UI, cada Argo Server tem seu endpoint e callback OIDC. Os dois podem usar o mesmo provedor de identidade corporativo e os mesmos grupos, mas cada cluster mapeia os grupos para ServiceAccounts e permissões locais. Use, por exemplo, grupos separados de leitura e aprovação por domínio. A UI é opcional: um portal pode fornecer um endereço de entrada ou agregar status, mas não torna os Argo Servers uma UI federada nativa nem deve contornar as permissões no destino. Veja [SSO e RBAC do Argo](https://argoproj.github.io/argo-workflows/argo-server-sso/) e [a discussão sobre UI multi-cluster](https://github.com/argoproj/argo-workflows/issues/4684).

## Como escolher

| Critério | Cluster central | Cluster por conta |
| --- | --- | --- |
| Operação | Uma instalação e, se usada, uma UI; upgrades em um ponto. | Mais instalações, endpoints e upgrades; catálogo comum reduz duplicação. |
| Falhas e isolamento | Indisponibilidade do executor central pode afetar todos os domínios; a fronteira de confiança entre contas exige cuidado. | Uma falha no executor de Compras não interrompe por si só Faturas; as contas mantêm autonomia. |
| Permissões | Trust e roles de destino por domínio, com controle sobre onde cada workflow roda e qual identidade usa. | Identidade local por conta e RBAC por cluster; o mesmo IdP evita contas de usuário duplicadas. |
| Melhor encaixe | Um time opera a plataforma e os limites de isolamento permitem compartilhar o executor. | Domínios exigem isolamento de execução, gestão independente ou ciclos de mudança diferentes. |

A distinção vale fora da AWS: o princípio é **delegar acesso à identidade do workload no escopo de destino**, não copiar `AssumeRole` para outra nuvem. No Azure, um exemplo é atribuir Azure RBAC a uma identidade de workload na [subscription ou no grupo de recursos de destino](https://learn.microsoft.com/azure/role-based-access-control/role-assignments), conforme os limites do tenant. No Google Cloud, use [Workload Identity Federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation) com acesso IAM direto aos recursos do projeto de destino ou impersonação de service account, conforme o desenho.

Antes de adotar, prove em sandbox que Compras não consegue operar nem ler o state de Faturas, e vice-versa. Teste também quem consegue visualizar ou aprovar uma execução e o que acontece quando um executor fica indisponível. Para escolher uma topologia, comece pelas fronteiras de segurança e operação; não pela quantidade de URLs.
