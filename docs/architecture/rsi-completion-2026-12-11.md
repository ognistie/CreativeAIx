# RSI supervisionado: componentes tipados e contexto — 11/12/2026

O RSI mantém o modelo congelado e amplia as variantes existentes do Lab. Não há um segundo
laboratório, execução de código proposto por modelo ou publicação automática.

## Contratos e consumo

`core/rsi_components.py` admite schemas Pydantic estritos, com campos extras recusados:

| Categoria | Mutação permitida |
| --- | --- |
| `skill`, `procedure` | Nome e orientação declarativa limitada, incorporada às instruções da variante |
| `workflow` | ID e contrato de workflow promovido e ainda compatível; nunca passos fornecidos pela nota |
| `context` | `focused`, `compact` ou `progressive`, até quatro fontes e 3.000 bytes |
| `routing` | Preferência de agente compatível com intenção, somente para o Maestro |
| `planning` | `deterministic_first` ou `dependencies_first` |
| `recovery`, `runtime_strategy` | Estratégia enumerada para leitura de arquivo ou página, sem repetir efeito incerto |

Orientações de skills e procedimentos continuam sendo instruções do planejador; não são programas
executáveis. Workflows e estratégias têm contratos próprios entregues ao consumidor pelo getter
`operational_component(agent, category)`. Os consumidores do Controller/RunContext são qualificados
na integração geral. Um nome de categoria, sozinho, não demonstra efeito no runtime.

O consumidor de contexto em `knowledge_context.py` já usa esses limites de forma observável:

- `focused` prioriza cobertura lexical e reduz fontes até o teto aprovado.
- `compact` limita cada trecho a 450 bytes; se uma unidade inteira não couber, abstém-se.
- `progressive` prioriza cobertura e limita a duas fontes quando já há cobertura completa da consulta.
- Todas as estratégias preservam acesso, validade, proveniência e contradições antes da seleção.
- Renderização limita bytes mesmo quando o chamador solicita um teto maior.

`progressive` é expansão limitada pela cobertura observada, sem busca semântica adicional ou embeddings.
A estratégia não recebe poder para alterar políticas de acesso nem aumentar o orçamento do host.

## Trajetória e autoridade

`run_typed_round` valida categoria, agente e payload; reutiliza orçamento, cancelamento, avaliação pareada
e memória científica de `rsi.py`. O registro exige resultados de desenvolvimento obtidos pelo avaliador
oficial do Lab, não evidências declaradas pelo proponente. Cada registro fixa variante, baseline, dataset,
contrato e digest das fontes consumidoras. Conteúdo dos casos reservados não entra no registro.

O Lab avalia baseline e candidata em `evaluation_scope` separado. A baseline nunca herda um componente
ativo por acidente. Publicação continua pela decisão supervisionada e pelo `promotion_check` existente:
avaliação observada, casos reservados, regressão, integridade e atestação independente quando exigida.
O getter operacional só entrega componentes de uma versão publicada com promoção e auditoria válidas.

Categorias herdadas são compostas pela linhagem: nova categoria preserva as anteriores; uma nova versão
da mesma categoria substitui apenas essa categoria. Revisão posterior só de prompt também preserva os
componentes, sem exigir um registro de mutação novo para os pins herdados. Pin novo sem registro,
linhagem cíclica, outro agente, versão ausente, adulteração de campos ou mudança de código recusam consumo.

Rollback usa a promoção persistente existente e restaura a versão anterior. Como os componentes são
resolvidos pela versão ativa, o mesmo rollback restaura ou retira seus knobs. Reiniciar o Lab não promove
uma candidata, não concede nova autoridade e não remove a exigência de requalificar fonte incompatível.

## Verificação local

Comando executado, sem API paga:

```powershell
$env:PYTHONPATH='app'
.venv\Scripts\python.exe -m unittest tests.test_rsi_components tests.test_rsi_lab tests.test_knowledge_context -q
```

Resultado: **39 testes aprovados em 42,310 s**. Incluem arquivos realmente criados/copiados nas fixtures
do Lab, pareado, casos reservados, promoção supervisionada, reinício, rollback, composição/herança,
adulteração de versão e contexto recuperado de notas sintéticas reais. A fronteira de inferência é
substituída por planejadores determinísticos; o teste de ciclo completo substitui explicitamente o
atestado externo. Essas provas validam os contratos e a integração local, não independência científica,
ganho de modelo, aprovação produtiva ou promoção de variantes reais da pessoa.
