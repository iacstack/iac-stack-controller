---
title: Licença e código-fonte
weight: 100
---

O material próprio desta revisão de IaC Stack Controller usa **AGPL-3.0-only**: GNU Affero GPL, somente a versão 3. O texto oficial permanece integral em inglês. Dependências, adaptações identificadas e artefatos históricos conservam seus termos; esta mudança não revoga concessões anteriores nem altera releases antigas.

Consulte [LICENSE](https://github.com/iacstack/iac-stack-controller/blob/main/LICENSE), [avisos de terceiros](https://github.com/iacstack/iac-stack-controller/blob/main/THIRD_PARTY_NOTICES.md) e o [escopo e distribuição de código-fonte](https://github.com/iacstack/iac-stack-controller/blob/main/docs/licensing.md). Uma nova distribuição deve acompanhar os avisos e a fonte correspondente exata, incluindo os scripts necessários. Para versões modificadas com interação remota, observe a oferta de fonte prevista na seção 13. Não há mecanismo novo de enforcement no produto.

A análise técnica de proveniência e empacotamento não é uma auditoria jurídica completa. A publicação de novas distribuições permanece bloqueada enquanto a revisão específica do artefato tiver pendências. A licença desta revisão não deve ser atribuída automaticamente a binários ou exemplos antigos; veja o registro histórico no guia técnico.

## Perguntas práticas sobre a AGPL {#license-faq}

**Minha empresa pode usar a ferramenta internamente, inclusive para fins comerciais?**  
Sim, a AGPL permite uso comercial. Executar um programa independente e sem modificações na CI ou no cluster não exige, por si só, publicar seus módulos de infraestrutura, playbooks Ansible, código de aplicações, segredos ou state. Confira a licença da revisão ou do artefato que vai usar e a política de open source da sua empresa.

**E se modificarmos a ferramenta ou distribuirmos um binário?**  
A distribuição e redistribuição têm as obrigações das seções 4 a 6, inclusive disponibilizar o código-fonte correspondente ao código objeto coberto. Pela seção 13, uma versão modificada que permite interação remota em rede deve oferecer gratuitamente o código-fonte correspondente aos usuários que interagem com ela. A combinação ou integração de código precisa de avaliação caso a caso; rodar uma ferramenta separada não equivale a incorporar seu código.

**A AGPL impede um serviço pago ou um fork?**  
Não. Ela preserva as liberdades de usar, modificar, redistribuir e vender o software nos termos aplicáveis. A cláusula de rede busca manter disponíveis aos usuários as melhorias das versões modificadas cobertas e acessadas por rede. A licença não é uma licença de marca nem proíbe serviços concorrentes.

Esta é uma orientação prática, não um parecer jurídico nem uma garantia de aprovação pela empresa. Consulte o [texto oficial da AGPL](https://www.gnu.org/licenses/agpl-3.0.html) e os avisos da release que pretende utilizar.
