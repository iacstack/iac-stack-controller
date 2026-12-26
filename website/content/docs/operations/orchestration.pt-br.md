---
title: Executar sob demanda ou monitorar drift
description: Escolha o disparo e confira a evidência antes de permitir uma mudança.
weight: 5
---

Prévia em desenvolvimento, 25/12/2026. Use o código e a CLI da mesma revisão. Os comandos inspecionam arquivos locais e dispensam cluster.

```sh
go build -mod=readonly -o ./iacstack ./cmd/iacstack
./iacstack contract validate examples/typed-inputs/argo.yaml --output json
./iacstack contract test examples/typed-inputs/tekton.yaml --case C09 --output json
```

## Executar sob demanda

Use esta opção para uma tarefa delimitada, como verificar um serviço. Em `examples/day2-ondemand/stack.yaml`, selecione o alvo cadastrado e a operação verify. Preserve OnDemand e Retain. A stack fica Idle no cadastro. Um pedido separado identifica o alvo e fixa a geração. Confira os UIDs do pedido e da execução antes de interpretar o resultado. Um evento pode pedir uma verificação. Ele não aprova uma mudança.

## Monitorar e corrigir drift

Use Continuous quando outra stack exigir prontidão durável. O primeiro sync pode mudar a infraestrutura mesmo com verificações periódicas ReadOnly. ReadOnly detecta a divergência. Reconcile pode propor reparo quando elegível. Exija revisão vigente se a política determinar, confira a autorização técnica e o claim e verifique a pós-condição. Uma interrupção na observação deixa a duração desconhecida. Trate a falha de notificação separadamente.

Compare `examples/composable-pipeline/direct`, `manual` e `combined`. Mantenha um único escritor por destino físico. Congele a pipeline anterior antes de transferir a responsabilidade. Após um timeout, confira os recibos e o estado efetivo antes de permitir nova tentativa. Consulte `examples/orchestration/v1/migration.md`.

Na primeira avaliação, registre quem controla o state, o que pode rodar no cadastro, quem aprova e qual recibo prova sucesso. Veja [aprovação e permissões]({{< relref "/docs/operations/approval" >}}).
