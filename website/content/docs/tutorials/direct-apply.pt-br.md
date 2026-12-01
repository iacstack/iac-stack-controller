---
title: Aplicação direta
weight: 10
---

1. Registre o workflow `direct` para um namespace descartável com a autorização do controller desabilitada.
2. Crie uma stack apontando para um módulo pequeno, como um ConfigMap. Acompanhe validate, plan e apply no Argo.
3. Altere um input da stack e confira a nova execução, o resultado na stack e o ConfigMap atualizado.

Esse é o primeiro tutorial. O workflow preserva o state entre execuções e usa a mesma stack declarada nas reconciliações seguintes.
