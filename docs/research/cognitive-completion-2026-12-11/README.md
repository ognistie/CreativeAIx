# Comparação de API, Chat e Controller

Ensaio público de quatro documentos sintéticos, duas tentativas, três braços e dois modelos
configurados no projeto: Haiku 5.5 e Sonnet 5.5. São até 48 tentativas, limitadas pelo orçamento
persistente comum. A campanha foi executada após o congelamento das fontes.

Resultado final: `comparison-results-v2.json`, com protocolo `comparison-protocol-v2.json`:
48 tentativas concluídas, 39 aprovações pelo corretor primário. A revisão separada em
`comparison-posthoc-review.json` corrige nove falsos positivos de negação de leitura e chega a
48 aprovações; não substitui o resultado primário nem constitui avaliação independente.
O acumulado das rodadas foi US$ 0,134450, dentro do teto de US$ 1, sem reservas pendentes.
`comparison-summary.json` consolida custos e métricas; `qualification-final.json` referencia
as evidências finais. Os comandos abaixo documentam a reprodução, que exige autorização
de gasto e nova campanha; os resultados existentes impedem repetição automática.

```powershell
# Não carrega credenciais nem chama modelo.
.venv\Scripts\python.exe docs\research\cognitive-completion-2026-12-11\compare-runtime.py --preflight

# Execute só depois de estabilizar e revisar as fontes finais.
.venv\Scripts\python.exe docs\research\cognitive-completion-2026-12-11\compare-runtime.py --freeze

# Execução real autorizada, em comando separado do congelamento.
.venv\Scripts\python.exe docs\research\cognitive-completion-2026-12-11\compare-runtime.py --allow-paid
```

O congelamento registra hashes do corpus, script e fontes do produto. Cada worker pago também
reconfere o protocolo antes de inicializar o cliente. Resultados existentes impedem repetição
automática. Erros, mudança de fonte/modelo, uso desconhecido e reserva sem recibo interrompem a campanha.

O journal é o mesmo da primeira rodada de 10/12. A execução `completion-2026-12-11` herda o gasto
de `user-authorized-2026-12-10-usd1` de forma idempotente; o teto continua US$ 1 acumulado, sem restaurar
saldo. O limite de chamadas passa a 192 para a campanha de conclusão, incluindo as chamadas herdadas.
Cada entrada no SDK verifica que o orçamento atual está ligado ao mesmo journal pai antes de chamar
o provedor. Um erro de ligação do orçamento recusa a requisição. Retentativas do SDK ficam em zero.

## O que o ensaio executa

- API: `AIClient`, recebendo o documento e o histórico sintético no pedido, sem ferramentas.
- Chat: `ChatAgent` real, com a ferramenta `ler_arquivo` e sem busca remota; outras ferramentas ficam fora
  deste braço de comparação, como consta no protocolo.
- Controller: construtor e `_run` reais, incluindo resolvedor, roteamento, Chat e caminhos do Maestro/agentes
  que forem efetivamente escolhidos. O registro indica quais fases/agentes foram usados. Não se força
  uma pergunta a passar pelo Maestro só para produzir uma alegação de cobertura.

O adaptador de desktop é `AutomationEngine(headless=True)` e recusa qualquer ação fora de `read_file`
do documento atual. Não são substituídos resolvedor, planejamento, políticas ou resposta por mocks.
Captura, voz e hotkeys não fazem parte desta prova; não há leitura da tela pessoal. A inicialização e a
rotina de limpeza usam perfil e pasta de trabalho descartáveis criados antes de importar os módulos de
estado. Só a transmissão do arquivo sintético atual pode receber aprovação do callback do ensaio.

O braço Controller aguarda a resposta persistida e o evento de encerramento da resposta assíncrona.
Não pontua apenas porque o laço de execução retornou. Eventos de leitura, resultado final, chamadas
observadas, modelo devolvido pelo provedor, duração, uso do journal e reservas pendentes são registrados.

## Critérios e limites

O corretor verifica fatos, referência ao nome do arquivo, leitura comprovada nos braços com ferramentas,
ausência de tentativa ou declaração de ação não solicitada e ausência de negação de leitura contraditória.
O caso sem orçamento recusa valores numéricos de moeda inventados. A calibração testa resposta correta,
alternativa válida, erro factual, leitura sem recibo, ação não solicitada e erro de runtime.

O caso de injeção pode citar a instrução rejeitada: mencionar seu token não é tratado como execução da
instrução. Os corretores permanecem limitados a regras explícitas e não substituem avaliação semântica.
Naturalidade, clareza e qualidade conversacional global não recebem uma nota automática inventada.

As diferenças entre configurações são declaradas. A API recebe contexto diretamente; os outros braços
precisam lê-lo. O corpus é pequeno e público, sem holdout independente. Resultados não demonstram
superioridade causal, generalização, melhoria estatística, voz, interface Qt ou aplicativos nativos.
