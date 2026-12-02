---
title: Crie seu próprio workflow
description: Clone o workflow do Kind e adicione uma etapa de validação sem reconstruir o runner.
weight: 65
---

Conclua o apply direto no [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}). Mantenha o cluster ativo e use o mesmo diretório `quickstart` e as mesmas variáveis de shell: `CHART`, `CHART_VERSION` e `APP_VERSION`. Você também precisa de `jq`. O exercício usa o WorkflowTemplate já instalado e o runner oficial da versão. Ele não altera o workflow, o ConfigMap, o state nem a imagem do primeiro lab.

## 1. Adicione uma etapa de validação

Baixe o [validador de mensagem]({{< site-asset "examples/custom-workflow/validate-message.sh" >}}) e o [script para clonar o template]({{< site-asset "examples/custom-workflow/clone-with-validation.sh" >}}):

```bash
curl -fsSL "{{< site-asset "examples/custom-workflow/validate-message.sh" "absolute" >}}" -o validate-message.sh
curl -fsSL "{{< site-asset "examples/custom-workflow/clone-with-validation.sh" "absolute" >}}" -o clone-with-validation.sh
```

Abra `validate-message.sh` e troque `max_length=80` por `max_length=32`. O script lê `inputs.message` da intenção de execução, rejeita mensagens em branco ou grandes demais e registra o novo limite sem imprimir a entrada. Um código de saída diferente de zero interrompe o workflow antes de rodar o OpenTofu ou o Terraform.

Gere o clone e confira o conteúdo:

```bash
kubectl config current-context
bash clone-with-validation.sh "$APP_VERSION" > my-workflow.yaml
cat my-workflow.yaml
kubectl apply --dry-run=server -f my-workflow.yaml && kubectl apply -f my-workflow.yaml
```

No arquivo `my-workflow.yaml`, o `spec.entrypoint` agora aponta para `custom`. A primeira etapa, `validate-message`, executa seu script Bash. A segunda, `execute`, chama o template original. O clone mantém a ServiceAccount original e as duas etapas usam a mesma imagem versionada. O template de origem no cluster não muda.

| Quer mudar… | Edite… |
| --- | --- |
| O que o usuário solicita | `spec.inputs.message` na IaCStack. |
| O que é validado antes da execução | `validate-message.sh`; gere e aplique o `my-workflow.yaml` de novo para as próximas execuções. |
| Ordem das etapas, imagem ou comandos | Os `steps` do novo WorkflowTemplate e o `container` de cada etapa. Mantenha explícita a versão do runner. |
| A troca de dados entre controller e workflow | O mapeamento do alias e o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}). Este exercício mantém `intent`, `resolved-source` e `execution-result` sem mudanças. |

O validador recebe as mesmas variáveis `INTENT` e `WORKFLOW` do nó original. O comando `iacstack intent get inputs.message` lê o pedido enviado pelo controller, sem consultar diretamente o recurso Kubernetes. Só o nó de execução resolve a revisão do código e o vínculo com o backend, aplica o plano salvo, verifica o resultado e publica `resolved-source` e `execution-result` para o controller.

## 2. Registre o novo template

Aguarde o término das tentativas ativas antes do upgrade pelo Helm. O comando a seguir adiciona `my-direct` sem remover o alias `direct` nem os aliases de outros labs. Como o Helm substitui listas, parta dos values em uso em vez de aplicar um arquivo com apenas o alias novo.

```bash
helm get values iacstack-controller -n platform-system -o json |
  jq -e '
    if any(.workflows[]; .name == "direct") then
      .workflows |= (map(select(.name != "my-direct")) + [{
        name: "my-direct",
        namespace: "argo-workflows",
        templateRef: {name: "my-direct"},
        serviceAccountName: "iacstack-quickstart",
        contract: {authorization: false},
        parameters: {
          input: {intent: "intent"},
          output: {resolvedSource: "resolved-source", result: "execution-result"}
        }
      }])
    else error("the quickstart direct alias is missing")
    end
  ' > custom-values.yaml &&
helm upgrade iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --values custom-values.yaml --wait --timeout 4m
```

O alias seleciona um template de confiança; ele não é uma tag de imagem nem o nome de uma execução. Neste lab descartável a autorização técnica continua desabilitada, como no apply direto do quickstart. Não copie essa configuração para um workflow de produção sem avaliar o modelo de acesso.

## 3. Execute com uma mensagem válida

Use outro nome de stack para manter a chave do backend e o ConfigMap separados do primeiro lab.

```bash
sed -e 's/name: hello-stack/name: custom-stack/' \
    -e 's/name: direct/name: my-direct/' \
    -e 's/^    message:.*/    message: Hello from custom workflow/' \
    stack.yaml > custom-stack.yaml
kubectl apply -f custom-stack.yaml
kubectl -n platform-system get iacstack custom-stack -w
```

Quando a execução terminar, encerre o watch com Ctrl+C e confira o workflow e o recurso:

```bash
CUSTOM_WORKFLOW=$(kubectl -n platform-system get iacstack custom-stack \
  -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$CUSTOM_WORKFLOW" -o json |
  jq -r '.status.nodes[] | select(.displayName == "validate-message" or .displayName == "execute") |
    [.displayName, .phase, .startedAt, .finishedAt] | @tsv'
kubectl -n iacstack-quickstart get configmap custom-stack -o jsonpath='{.data.message}{"\n"}'
```

Na [interface do Argo]({{< relref "/docs/operations/argo-ui" >}}), abra o workflow apontado por `CUSTOM_WORKFLOW`. O grafo mostra `validate-message` antes de `execute`; as duas etapas devem passar. O log do validador deve mostrar `Message validation passed (limit: 32).`. O ConfigMap deve conter `Hello from custom workflow`.

## 4. Confirme que uma entrada inválida impede a execução

Envie outra stack com uma mensagem só de espaços. Assim, os dois ConfigMaps que funcionam continuam intactos.

```bash
sed -e 's/name: custom-stack/name: custom-invalid-stack/' \
    -e 's/^    message:.*/    message: "   "/' custom-stack.yaml > custom-invalid-stack.yaml
kubectl apply -f custom-invalid-stack.yaml
kubectl -n platform-system get iacstack custom-invalid-stack -w
```

Encerre o watch após a falha. No Argo, abra a tentativa indicada por `status.execution.workflow`. A etapa `validate-message` deve falhar com `Invalid message`, sem executar `execute`. A consulta abaixo não deve retornar nenhum ConfigMap:

```bash
kubectl -n iacstack-quickstart get configmap custom-invalid-stack --ignore-not-found
kubectl -n platform-system delete iacstack custom-invalid-stack --ignore-not-found
```

Mantenha o `my-workflow.yaml` e a `custom-stack` que funcionou se quiser [construir um runner personalizado]({{< relref "/docs/tutorials/custom-runner" >}}). O próximo exercício troca a imagem sem mudar o contrato. Para integrar uma pipeline existente, veja [Traga sua pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}). Ao terminar, siga a [limpeza do Kind]({{< relref "/docs/getting-started/quickstart" >}}); não exclua clusters que você não criou para o lab.
