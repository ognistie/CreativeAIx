# Liberação por capacidade e desbloqueios pendentes

Estado em 05/12/2026 (branch `dev/handoff-2026-12-05`). `PRODUCTION_READY` continua falso.
Cada linha diz o que já está provado localmente, o que falta e o que só o dono do projeto pode fazer.
Nada aqui foi simulado para parecer liberado: o que depende de recurso externo está marcado como bloqueado.

## Situação por capacidade

| Capacidade | Provado localmente (sem custo) | Bloqueio | Situação |
| --- | --- | --- | --- |
| Memória e recuperação | BM25/lexical/trigramas + RRF; benchmark v2 (`retrieval_benchmark.py --v2`); elegibilidade antes do ranking; 0 vazamentos no corpus de desenvolvimento | Modelo local de embeddings ausente; holdout independente | Parcial: `fallback_lexical` explícito |
| Conversação | Roteamento por regra 9/9; avaliador por rubrica calibrado 12/12 (`conversation_rubric.py`) | Gerar respostas reais e juiz por modelo exigem inferência paga | Parcial |
| Multi-LLM / gateways | Admissão estrita por conformidade observada (`gateway_conformance.py`), reserva no pior caso, journal multiprocesso | Precisa de 3 chamadas reais por gateway para criar confiança; contas de teste | Bloqueado sem chamadas autorizadas |
| Navegação | Identidade estrutural de alvo (`target_state.py`), 14 cenários sintéticos com servidor local | Fluxos reais de UIA/navegador em VM descartável e contas de teste | Parcial |
| Distribuição | Slots A/B, manifesto assinado (HMAC), SBOM ligado, migração com backup, saúde, rollback e recuperação de queda (`release_slots.py`, 7 testes) | Certificado de assinatura de código (Authenticode) e instalador real numa máquina limpa | Bloqueado para produção |
| RSI / Lab | Promoção humana, rollback, atestação encadeada offline (`attestation.py`), transação recuperável depois de queda | Custódia independente do holdout (250 casos), identidades separadas, chave fora do pesquisador | Bloqueado para promoção científica |
| Tarefas de desenvolvimento | 30 tarefas: referência 30/30, inicial 0/30 (`dev_task_bench.py`) | Solucionador por modelo (pago) e sandbox para código gerado; 20 reservadas com custodiante | Parcial |
| Telemetria | Recusas classificadas, requisito→nó→evidência, TTFT, CPU/RAM do processo, ids correlacionados | GPU e medição por tarefa isolada (processo próprio) | Parcial |

## O que o dono precisa fazer para desbloquear

1. **Inferência paga** — autorizar teto em dólares e de chamadas por rodada e confirmar o journal (`campaign.sqlite3`)
   antes de qualquer `--allow-paid`. Sem isso, conversa real, solucionador de tarefas e conformidade de gateways ficam
   pendentes.
2. **Embeddings locais** — escolher um modelo multilíngue sentence-transformers, baixá-lo você mesmo e apontar
   `memory.embeddings_model` para a pasta. Instalar `sentence-transformers` é decisão sua (dependência pesada). Depois:
   rodar `retrieval_benchmark.py --v2` e comparar contra o lexical com os mesmos limiares.
3. **VM e contas de teste** — uma VM Windows descartável sem credenciais pessoais, com contas criadas só para teste
   (e-mail, loja, rede social de teste). Nela rodam navegação real, UIA e código gerado por modelo.
4. **Assinatura de código** — certificado de assinatura (OV/EV) guardado fora do repositório. O `release_slots.py`
   continua com HMAC para integridade local; a assinatura pública do instalador entra no passo de empacotamento.
5. **Holdout independente** — um custodiante escreve as 250 tarefas reservadas de avaliação e as 20 de
   desenvolvimento (contrato em `app/tests/fixtures/reserved_dev_tasks.contract.json`), publica o SHA-256 do arquivo
   selado e executa as rodadas. Quem ajusta o sistema não vê o conteúdo.

## Alternativas usadas enquanto os bloqueios existem

- Servidores HTTP locais e navegador sintético no lugar de sites reais.
- Chaves HMAC efêmeras (`os.urandom`) nos testes; nenhuma chave persistente é criada pelo código.
- Corpora de desenvolvimento declarados como tais, nunca apresentados como holdout.
- Ranking lexical explícito no lugar de embeddings, com o modo registrado em cada relatório.
