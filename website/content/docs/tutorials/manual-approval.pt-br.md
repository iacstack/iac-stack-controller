---
title: Aprovação manual
weight: 20
---

1. Registre `manual-approval` com a autorização do controller habilitada e envie uma mudança.
2. Espere o Argo pausar após o plan. Abra o resumo do plano e escolha **Approve** ou **Reject**.
3. Verifique que a tentativa aprovada confirma a autorização antes de aplicar o plano revisado. A tentativa rejeitada registra o resultado e preserva o alvo.

A aprovação humana decide se a mudança é aceitável. A autorização do controller confirma que a tentativa pode aplicar a intenção vigente.
