---
title: Primeiros passos
description: Instale o controller e reconcilie sua primeira stack em um laboratório.
weight: 10
---

Experimente uma stack em um cluster Kind descartável ou reutilize uma instalação do Argo Workflows em um cluster de desenvolvimento.

1. Instale ou verifique o Argo Workflows e seus CRDs.
2. Instale o IaC Stack Controller no cluster.
3. Registre um workflow compatível e sua ServiceAccount dedicada.
4. Declare uma `IaCStack` e confira o workflow e o recurso gerenciado.
5. Altere um input e observe a nova reconciliação.

O tutorial de release usa um ConfigMap e um backend Kubernetes para o state. O chart Helm e os manifests dos tutoriais estão em preparação. O [quickstart de desenvolvimento](https://github.com/iacstack/iac-stack-controller/blob/import-standalone-controller/docs/development-quickstart.md) mostra como construir as imagens e executar a suíte em Kind a partir do código.

[Tutorial de aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}})
