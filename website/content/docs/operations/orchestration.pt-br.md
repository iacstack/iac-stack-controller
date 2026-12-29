---
title: Executar sob demanda ou monitorar drift
description: Escolha o disparo e confira a evidência antes de permitir uma mudança.
weight: 5
---

Escolha `OnDemand` para uma operação pontual e `Continuous` para manter o recurso de acordo com a declaração. A API da stack é a mesma nos dois motores.

## Executar sob demanda

Uma stack `OnDemand` elegível fica em `Idle` até receber um pedido. Comece com o [exemplo local de Day 2]({{< relref "/docs/tutorials/ondemand-day2" >}}) ou [envie um pedido no Kind]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#run-once). O comando `run` envia o pedido e `request` consulta o recibo. O workflow ainda pode exigir aprovação.

## Monitorar e corrigir drift

Uma stack `Continuous` pode provisionar já na criação. Escolha [intervalo ou cron]({{< relref "/docs/tutorials/reconciliation-triggers" >}}). Use [checagens somente leitura]({{< relref "/docs/tutorials/read-only-drift" >}}) para detectar divergências ou [janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#windows) para limitar o início dos reparos periódicos. Mantenha um único responsável por escrever no alvo. Em caso de timeout, confira o recibo e o estado real antes de tentar novamente.

[Testar drift no Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) · [Verificar correção com Tekton no EKS]({{< relref "/docs/eks-labs/s3" >}}?engine=tekton#verified) · [Aprovação e permissões]({{< relref "/docs/operations/approval" >}})
