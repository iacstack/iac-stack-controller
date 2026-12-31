# ADR 0038 · Estado de reconciliação e observação externa

**Accepted for development · 2026-12-30 UTC · IaC Stack Controller.** Sucede a [ADR 0037](0037-bounded-attempt-receipts.md) no contrato da [RFC 013](../design/rfc-013-platform-intent.md).

## Contexto

O ADR 0037 buscava uma leitura de tentativas encerradas com identidade estável após coleta do motor, sem exigir LIST no motor. O teto da janela limita a parte histórica, mas não garante espaço disponível no objeto compartilhado. A prioridade é preservar o ciclo de vida, a autorização e os valores de saída íntegros. A retirada perde a garantia de consulta retrospectiva pelo mero GET da stack. Essa perda deve ser explícita para consumidores.

## Opções

- Conservar uma janela menor mantém gravação, expiração, disputa de espaço e visibilidade implícita a quem lê o status.
- Criar um CR por tentativa transfere crescimento e retenção ao mesmo armazenamento. Um banco ou serviço obrigatório acrescenta operação, privilégios e dependência.
- Manter o estado de controle em Kubernetes, consultar os nativos retidos e delegar retenção de observações a coletores opcionais. É a opção adotada.

## Decisão

A stack mantém a tentativa corrente ou o último desfecho necessário, fatos mínimos de reconciliação e recuperação, vínculo do pedido, aprovação e claim, publicação pública completa e sinais de impacto. Composition mantém a identidade e a situação atual das filhas. Não acumular uma série de tentativas concluídas. Não transferir essa série para o pai, o portal ou outro recurso do Controller. Não remover pedidos, resultados ou fatos só porque se referem a uma operação já encerrada.

A observabilidade reutiliza transições confirmadas, logs sanitizados e métricas com dimensões limitadas. A retenção é opcional e externa. O operador controla o acesso e a duração. Não prometer completude ou unicidade da telemetria. Falha na exportação não altera a reconciliação.

## Consequências e invariantes

- Uma aprovação humana não substitui a autorização técnica. Conferir identidade imutável, revisão e proveniência antes de aceitar claim. Preservar exclusão mútua, UID, CAS, deduplicação e readback. Ações incertas continuam bloqueadas mesmo sem observações externas.
- Manter a coleção pública indivisível. Uma evidência ausente nunca significa igualdade, sucesso ou permissão de escrita. Medir o objeto completo e priorizar a persistência do controle.
- Consultas nativas respeitam a retenção de Argo/Tekton e o RBAC. Métricas, logs, artefatos e informações do portal não decidem reconciliação, retry ou autorização.
- Retirar o anúncio de capacidade histórica e as consultas próprias da janela. Preservar o comando nativo antigo. Para instalações experimentais, tratar registros existentes com migração explícita. Nenhuma exclusão automática de comprovação.

## Relações

Preservar 0003/0004/0007 (identidade, aprovação e encerramento), 0009/0029/0036 (Check isolado, valores nativos e impacto), 0010/0026 (telemetria opcional e conservação externa), 0016/0019/0021/0023 (intenção, lifecycle, papéis e evidência), 0030 (compatibilidade de API), 0034/0035 (pai e admissão). Mantêm-se o escopo do sucessor 0017 sobre 0015 e os limites dos perfis de execução de 0020 e 0031.
