---
title: Prepare o destino e planeje a volta à 0.8.7
linkTitle: Instalação e recuperação
weight: 1
description: Escolha o perfil necessário, teste a autorização e mantenha um caminho seguro de volta às stacks diretas.
---

Comece em uma instalação 0.8.7 com cópia de segurança ou em um namespace limpo de teste. Mantenha motor, backend de state, locks, identidades e registros de workflow sob controle dos respectivos responsáveis. O Controller coordena o trabalho. O workflow registrado planeja, aplica e verifica.

## Inspecione antes de mudar o cluster

Na raiz do checkout revisado, use Helm e Python 3. Os dois comandos renderizam o chart padrão e mostram a ajuda do utilitário de retorno. Não instalam software nem revertem uma versão.

```sh
helm template candidate charts/iacstack-controller -n platform --include-crds > rendered.yaml
python3 scripts/downgrade-controller.py --help
```

Espere sete CRDs com armazenamento `v1alpha1` e versões servidas `v1alpha1` e `v1beta1`. O chart no código contém metadados de uma versão anterior. Use imagem verificada do Controller da revisão esperada e confira a imagem efetiva e o escopo de observação. Não instale o resultado padrão como candidata.

| Perfil | Preparação do operador | Descoberta |
|---|---|---|
| Direto | Ambas as opções desligadas. Preserve aliases e integrações explícitas. | Registro opcional dispensável |
| Composition | `composition.enabled=true`, CRD alpha opcional, catálogo e admissão funcionando | `composition=v1alpha1`, `catalog=v1` |
| Output Contracts V2 | `outputContracts.enabled=true` e imagens de checker isoladas e autorizadas por digest em `outputContracts.checkerImages` | `outputContracts=v2` |
| Ambos | Cumpra os dois conjuntos de pré-requisitos na mesma revisão. | Três campos ativos |

1. Inventarie objetos da API, release e state. Revise os [sete CRDs](https://github.com/iacstack/iac-stack-controller/tree/81e31b07149e99becf37a5012faa8b7c2860ff6c/config/crd) e atualize-os explicitamente antes do upgrade do Controller. O upgrade do Helm preserva os CRDs instalados. Comece com as duas extensões desligadas. Confira UIDs das stacks, chaves de state e efeitos antes de ativá-las.
2. Para qualquer extensão, use eleição de líder e um `configRevision` exclusivo da configuração aprovada. Confira o [registro de capacidades]({{< relref "/docs/platform-090" >}}) contra essa revisão. Em V2, proteja o prefixo `impact-`, a imutabilidade dos pedidos de Check e a escrita de status, mesmo sem Composition.
3. Composition exige Kubernetes 1.30+ com ValidatingAdmissionPolicy. Instale o [CRD opcional](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/charts/iacstack-controller/optional/iacstackcomposition.yaml) separadamente. Resolva colisões de nomes `iacsc-` e marcas `iacstack.io/composition-` antes da admissão. Restrinja a criação de filhas ao manager nos namespaces habilitados.
4. Fixe cada origem de catálogo por commit Git completo e cada template pelo SHA-256 dos bytes exatos. Preserve o acesso às versões anteriores. Fixe também a origem do código executado. Os [valores de exemplo](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/tests/contract/conformance/platform-v1/install.yaml) ilustram os campos. Forneça volumes, montagens, integrações, digests dos checkers e identidades autorizadas reais. Proteja o ConfigMap de catálogo de cada público e sincronize a revisão com o manager.
5. Confira status da política, vínculo Fail/Deny e pedidos permitidos e proibidos antes de liberar a escrita. Exija RBAC do Kubernetes e grants distintos para criar, editar, atualizar a versão, excluir e destruir. Uma mudança de versão exige autorização nas duas ofertas. Separe revisão e operação de submissão. Suspenda novos pedidos se a proteção falhar.

## Retenção e remoção

Uma composição aceita de 1 a 16 filhas e até 64 dependências locais. As filhas começam suspensas. O DELETE comum do pai mantém as filhas suspensas e pode manter custos de infraestrutura. Não exclua filhas para desbloquear o pai.

A destruição é uma operação separada e irreversível sobre o pai vivo em Ready. Exige `spec.teardown.mode=Destroy`, `parentUID` exato, `renderDigest` vigente, oferta autorizada com `allowDestroy` e apenas filhas Continuous com política Destroy. Revise dependências e aprovações. A destruição ocorre em ordem inversa, uma filha por vez. Em `TeardownBlocked`, confira primeiro os dependentes externos. Após remover um bloqueio sob controle de mudança, aguarde a reconciliação periódica de cinco minutos. Confira UID nativo, sequência, encerramento e efeito real antes de intervir. Nunca force a retirada de um finalizer nem repita uma etapa concluída.

## Volta à 0.8.7

Interrompa **todos** os escritores, inclusive envios pelo GitOps e portal. Drene pedidos, Checks, claims e entregas pendentes. Resolva incertezas. Inventarie as duas versões da API em todos os namespaces. Preserve os CRDs atualizados. Pai vivo, filha marcada, finalizer incompatível, filtro ou estado V2, histórico experimental e inventário incompleto podem impedir a reversão.

Somente com controle exclusivo, pare o manager e confirme zero réplicas. Siga o [procedimento protegido](https://github.com/iacstack/iac-stack-controller/blob/81e31b07149e99becf37a5012faa8b7c2860ff6c/docs/platform-090-pt-br.md#migração-e-retorno-suportado) com chart 0.8.7 verificado de forma independente e valores compatíveis. O utilitário confere o inventário duas vezes e pode realmente chamar o Helm. Ele não bloqueia outro escritor. Na recusa, resolva a causa na versão compatível. Se a resposta se perder, confira primeiro a revisão efetiva do Helm. Antes de retomar, confirme UIDs, linhagem do backend e ausência de novos efeitos. Nunca exclua CRDs para forçar o retorno.
