# noticiasgg — estado detalhado

> Criado em 04/08/2026 durante a arrumação do painel global. Motivo: o `STATE.md`
> global cita este projeto e **não havia arquivo de detalhe nenhum** — então o painel
> estava sozinho segurando a memória, e sozinho ele não cabe.
>
> **Regra — onde mora o quê.** Detalhe, número, data e história moram AQUI. O painel
> global guarda uma linha e aponta para cá. **Nunca copie de volta** — a mesma verdade
> em dois lugares acaba discordando.
>
> **Regra — número que o sistema sabe responder não se escreve aqui; escreve-se o
> COMANDO que mede.** Número em documento apodrece calado.

---

## 15/12/2026 — boletim diário avisa quando falta ano no calendário do Copom (PR #52)

**PR #52 EM PRODUÇÃO 15/12/2026 16:44 BRT** (merge `1aa90c0` pelo Matheus; deploy dos dois
projetos `success`, CI `success`, health `ok`). Prova no ar = o boletim de 16/12 (08:00 BRT)
trazer a linha "Calendário do Copom: OK (até 2027)".

Fecha o furo da catraca (ela só quebra em push). Check novo `copom_calendario` em
`health.py::_check_copom_calendario`, **só no boletim** (`collect_status_completo`). O
`/api/health` público não muda, então nada muda para o UptimeRobot nem para o vigia
externo. O dia é contado em BRT.
- ❌ `error`: o ano corrente não tem data, ou seja, o alerta do Copom já está mudo.
- ⚠️ `warn`: de **novembro** em diante, quando o ano seguinte não tem data. O BCB divulga o
  calendário em junho, mas avisar desde lá daria meio ano de amarelo diário, e aviso que
  nunca some ensina a não ler o boletim.
- ⚠️ `warn`: um item torto na lista. O `error` de ano faltando vem antes dele, para não
  ficar escondido.
- A mensagem aponta os DOIS lugares a editar: `COPOM_DATES` e o `_OFICIAL` do teste. O CI
  cobra os dois.
- Hoje a linha sai "Calendário do Copom: OK (até 2027)".

Nos testes, os helpers `_completo` (test_anthropic_status) e `_completo_soja` (test_health)
fixam este check em ok. Sem isso, eles mudariam de resposta sozinhos em novembro.

Revisão: Apolo, 1ª rodada com 5 achados, todos corrigidos. O pior era o teste do fuso
passar por coincidência em dez/2026 com `date.today()`: agora congela em 2031. 15 mutações
foram todas pegas.
Medir: `python -m pytest backend/tests/test_health.py -m unit -q -k copom`

---

## 15/12/2026 — calendário do Copom 2027 (PR #51)

**PR #51 EM PRODUÇÃO 15/12/2026 13:35 BRT** (merge `51d5d1a` pelo Matheus; deploy dos dois
projetos `success`, CI `success`, health `ok`). 3 rodadas do Apolo, a última sem achado.

O alerta "Reunião do COPOM hoje" (`alert_checker._check_copom`) só dispara se a data de
hoje (BRT) está em `alert_rules.COPOM_DATES`. A lista só tinha 2026: a partir de 01/01/2027
o alerta morreria calado (nenhuma data casa, zero log) e a catraca quebraria o CI.
Consertado antes do prazo: `COPOM_DATES_2026` virou `COPOM_DATES`, com as 8 datas de 2027
(comunicado do BCB de jun/2026, conferido em 15/12 via InfoMoney/Estadão; o Canal Rural
recusou a leitura). Todas caem em quarta-feira. 2026 fica na lista, e isso é inofensivo.
A catraca agora exige datas do ANO CORRENTE. ⚠️ Ela só quebra se houver push: o
`ci.yml` não tem `schedule`, e já houve 59 dias sem commit (11/09 → 09/11). Teste novo
prova o alerta saindo em 27/01/2027 com relógio fixo; com a lista antiga ele devolvia 0.

**Achado do Apolo no caminho, CONFIRMADO em produção: o aviso saía DUAS vezes por
reunião**, à 00:00 e às 20:15 BRT, com a decisão já anunciada ("decide hoje" depois do
anúncio). Causa: nenhum limite de horário, só cooldown de 20 h, e o cron roda a cada 15
min. Prova (só leitura): o último envio gravado de `copom_2026-09-16`, `-11-04` e
`-12-09` foi às 20:15 BRT. Conserto: janela `_COPOM_JANELA_HORAS = (7, 18)` em BRT
(decisão sai ~18:30). Teste simula o dia inteiro do cron com o estado em memória: antes
dava `00:00` e `20:15`, agora só `07:00`. O relógio falso dos testes passou a partir de um
instante UTC, porque o anterior ficava verde com `_BRT` trocado por UTC.
Conferir depois da 1ª reunião de 2027 (deve ser perto de 07:00 BRT = 10:00 UTC):
`select rule_id, last_triggered_at from system_alert_state where rule_id like 'copom_%'`
Medir: `python -m pytest backend/tests/test_alert_rules_copom.py -m unit -q`
⏰ **Próxima troca: até 31/12/2027.** O calendário de 2027 saiu em jun/2026, então o de 2028
deve sair em jun/2027. A partir de 01/11/2027 o boletim diário cobra (ver seção acima).

---

## Incidente 19–24/11/2026 — bot MUDO por ~5 dias: o WhatsApp derrubou a sessão

**Sintoma:** Matheus percebeu em 24/11 que as notícias tinham parado. Ninguém foi avisado
antes — **2ª vez** que o alarme cai junto com o canal (a 1ª foi 04/09, ver abaixo).

**Causa (medida na Evolution, não teorizada):** `fetchInstances` devolveu
`disconnectionReasonCode: 401`, `conflict / device_removed`, em **19/11 06:20 UTC (03:20 BRT)**.
É o WhatsApp encerrando o aparelho vinculado. Último envio em `sent_news`: 19/11 03:31 UTC;
zero depois (antes, 7–16/dia). Por que o WhatsApp derrubou às 3h **não se sabe** — perguntado
ao Matheus, sem resposta registrada. Se for celular do agente offline, volta a cair.

**Conserto (24/11):** `logout` não precisou (já desconectado). `PUT /instance/restart`
devolveu 404 — provavelmente método errado (na v2 a rota deve ser `POST`; **não testado**),
e para 401 não faria diferença. `GET /instance/connect/noticiasgg` gerou QR, Matheus escaneou no
celular do agente, `state: open` em ~25 s às 21:03 UTC, mesmo `ownerJid`. Primeira notícia
saiu 21:16 UTC e **o Matheus confirmou que chegou**.

Diagnóstico de fora, sem SSH (o classificador barra SSH na VPS):
```bash
curl -s -H "apikey: $EVOLUTION_API_KEY" "$EVOLUTION_API_URL/instance/fetchInstances?instanceName=noticiasgg"
```
Olhar `connectionStatus` e `disconnectionReasonCode/At/Object`. **401 `device_removed` =
credencial morta: reiniciar não resolve, só QR novo.**

Medir envios por dia (quando parou):
```bash
curl -s "$SUPABASE_URL/rest/v1/sent_news?select=sent_at&title=not.is.null&order=sent_at.desc&limit=200" -H "apikey: $SUPABASE_KEY" -H "Authorization: Bearer $SUPABASE_KEY"
```

---

## 07/09/2026 — achados do Codex conferidos e corrigidos (PR #32)

Codex (06–07/09) apontou 4 defeitos e propôs migrations com RPC e advisory lock.
Diagnóstico estava certo, remédio era grande demais; o lote dele foi descartado
(`_deprecated/codex-2026-09-06/`, fora do git) e refeito enxuto com TDD:

- `POST /api/save-polls` **removida**: sobra da era n8n, aberta na internet sem
  token, gravava no `polls_cache` que é fallback do relatório.
- Grade de agendamento não some mais: `grid_to_rows` valida seção/dia/hora e
  deduplica ANTES do DELETE+INSERT; rotas devolvem 422. RPC atômica no banco foi
  recusada de propósito (acoplaria migration a deploy; 1 usuário).
- `save_polls` levanta erro do banco no fim (grava as demais); coletor loga.
- Policy `authenticated full access report_schedules` **derrubada em produção
  em 07/09/2026 ~01:55 BRT** via `supabase db query --linked -f
  backend/migrations/010_drop_open_policy_report_schedules.sql` (link feito em
  pasta de rascunho, nada no repo). Medido antes: cadastro desligado, 1 conta.
  Conferir hoje: `select count(*) from pg_policies where tablename='report_schedules'`
  → 0, e `relrowsecurity` → true. Reversão está comentada no próprio SQL.

Fica de fora, anotado: `REVOKE` de grants de anon/authenticated na tabela
(defesa em profundidade se alguém desligar RLS pelo Studio); consumidor externo
de `/api/save-polls` não comprovado inexistente, só não achado no repo.

---

## 09/09/2026 — review externa conferida (19/19 reais) e lote 1 "números errados" (PR #33)

O Codex entregou `docs/REVIEW-2026-09-09.md` com 19 achados. Conferidos por 4
revisores independentes + spot-check: **18 confirmados, 1 parcial (HTTPS do
fallback), nenhum refutado**. Dois eram piores que o relato (Copom, validador).
Lote 1 = número errado com cara de certo, feito com TDD (17 testes vistos falhar):

- **Copom:** as 8 datas de 2026 eram quintas (calendário de 2025). Trocadas pelo
  oficial (BCB via InfoMoney/B3/CNN; página do BCB é JS). Teste exige quarta-feira
  e ano corrente: **o CI quebra de propósito em jan/2027** para forçar atualização.
- **Selic:** série SGS 11 é a taxa DIÁRIA (~0,05). Agora 432 (meta, 14,00), rótulo
  mantido. `variacao` vira 0 fora de dia de Copom, e está certo.
- **S&P 500:** `SPY` (cota do ETF, ~760) → `^GSPC` (índice, ~7.640). Exemplo do
  prompt de bolsas ajustado para a escala certa.
- **Scraper Notícias Agrícolas** (`agro_br.py`): ovos `R$/dz`→`R$/30 dz` (30×),
  algodão `R$/@`→`cent R$/lb` (3,2×), amendoim `R$/sc 25kg`→`R$/kg` (31×, achado
  do Apolo), feijão morto (cabeçalho "Var./Dia" + praça "s/ cotação") → `Feijao SP`
  linha Itapeva. Guarda `_unidade_divergente`: cabeçalho ou célula de unidade que
  contradiz a configurada vira `erro` visível, não preço. `%` na célula de variação
  não derruba mais o parse.
- **ScraperAPI** do fallback de mercado ia por `http://` com a chave na query.
  Agora HTTPS. ⚠️ **A chave trafegou em claro até hoje: rotacionar `SCRAPER_API_KEY`**
  (3ª vez; ver memória). Não feito neste lote, é ação no painel do fornecedor.
  **Rotacionada pelo Matheus em 11/09 ~09:10**, deploy às 09:12. Depois dele a ESALQ
  segue chegando à página pelo ScraperAPI (mesmo erro de tabela, defeito antigo), então
  a chave em produção funciona. Falta confirmar que a ANTIGA morreu — senão o teste
  não distingue chave nova de chave velha ainda válida.
- Medir: `python -m pytest backend/tests/test_agro_br_unidades.py backend/tests/test_alert_rules_copom.py backend/tests/test_indicators_br_contrato.py backend/tests/test_market_contrato.py -m unit -q`

Dívidas registradas pelo Apolo, fora do lote: `commodities_br.py` é gêmeo sem a
guarda de unidade (DRY); `test_indicators_br_contrato.py` substitui `httpx.Client`
global (inócuo, pytest serial). Lotes 2-4 da review continuam pendentes de decisão.

---

## 09/09/2026 — lote 2 da review: "silêncio que engana" (PR #34)

Seis casos em que o sistema falhava e reportava sucesso. TDD (16 testes, 10 vistos
falhar; os outros são controles que não podem regredir):

- **Cron contava envio sem gerar seção** (`cron_report.py`): `generate_sections`
  engole falha por seção e pode devolver lista vazia; o laço de envio não rodava
  mas `sent += 1` rodava. Agora vira `failed`, e a resposta traz
  `sections_requested`/`sections_generated` para falha parcial aparecer.
- **EIA marcava enviado sem entrega** (`alert_checker.py`): janela de 30 dias,
  então uma queda do WhatsApp perdia a divulgação da semana. Agora `if sent > 0`,
  igual a preço e Copom.
- **NewsAPI derrubava os RSS** (`news.py`): erro de transporte escapava e matava
  o `collect()` antes dos feeds grátis; a chave era exigida mesmo sem usar a
  NewsAPI. Também passou a tolerar corpo ilegível e payload em forma inesperada.
- **Timeout agregado descartava cotação** (`market.py`): a exceção subia e levava
  junto o que o Yahoo direto já tinha entregue.
- **Grade apagada após carregamento falho** (`schedule-grid.tsx`): o Salvar ficava
  clicável antes do GET voltar e um PUT mandava grade vazia, apagando horários e
  desligando o motor com mensagem de sucesso. Trava derivada de `reloadKey`.
  **Sem teste automatizado** — o painel não tem vitest/testing-library e a exceção
  foi autorizada. Verificado com `tsc --noEmit` e `eslint`, ambos limpos.
  **Provado à mão pelo Matheus em 11/09 09:06:** o botão só acende depois da
  grade carregar, e salvar sem mudar nada grava normal.
- **Mudar a voz apagava seções e horário** (`supabase.py`): os dois iam no upsert
  mesmo como nulos. Agora só entram quando vieram; limpar de propósito continua
  possível pelo reset, que usa `delete_preferences`.

Duas regressões que EU introduzi, achadas pelo Apolo e consertadas antes do merge:
1. Isolar o erro da NewsAPI fez o cooldown de 45 min ser marcado mesmo sem ela ter
   respondido, dobrando o tempo fora do ar. 2. Corrigir isso com prefixo genérico
   fez 429/401 deixarem de frear o fornecedor — e aí a cota diária nunca drena.
Resolvido com `news.PREFIXO_SEM_RESPOSTA`, importado pelo `alert_checker`: só erro
de TRANSPORTE dispensa o freio; resposta ruim gastou cota e freia. O contrato tem
teste ponta a ponta rodando produtor e consumidor de verdade, porque a versão
anterior do teste inventava a string e não pegaria a quebra.

Medir: `python -m pytest backend/tests/test_lote2_silencio.py -m unit -q`

Terceira rodada de revisão achou mais duas: (a) fixture de RSS com data CRAVADA
(`_MAX_AGE` é 48h, então o portão do CI ficaria vermelho em dois dias por motivo
falso) — agora a data é relativa ao relógio, padrão de `_fresh_rss` em
`test_news.py`; (b) falha PARCIAL da NewsAPI (uma chamada responde, outra cai)
dispensava o freio mesmo com cota gasta — agora a decisão vem de telemetria
(`chamadas` vs `sem_resposta`), e só dispensa quando NENHUMA respondeu.
Falha parcial do cron passou a sair no log, porque número no corpo do JSON da
invocação não chega a ninguém.

Dívidas registradas pelo Apolo, fora do lote: painel sem vitest (a trava da grade é
o pior estrago do lote e não tem teste); `timeout=50` do fallback não limita relógio
nenhum, porque o executor espera todos os futures na saída (pré-existente);
`replace_for_phone` ainda apaga antes de gravar (decisão consciente de 07/09).

⚠️ **O achado 12 da review ficou pela METADE**: a parte "voz apaga campos" foi
consertada aqui, mas a outra — usuário confirma horário pelo WhatsApp, grava em
`user_preferences`, e o cron lê `report_schedules`, ou seja, confirma sucesso sem
efeito — segue de pé. Não tirar da lista como se estivesse fechado; é decisão do
lote 4 (mapear as seções ou responder apontando o painel).
Lotes 3 e 4 da review continuam pendentes de decisão.

---

## 10/09/2026 — lote 3 da review: perda de dado (PR #35)

Os dois caminhos que perdiam dado calados. TDD (16 testes, 11 vistos falhar):

- **Mensagem que sumia.** O cliente HTTP repete um POST que estourou o tempo.
  Quando a reserva já tinha gravado e só a RESPOSTA se perdeu, a repetição batia
  na chave primária e voltava 409; o código lia 409 como reenvio da Evolution e
  descartava a mensagem. Os reenvios seguintes batiam no mesmo 409, então a
  pergunta ficava sem resposta **para sempre**, sem erro no log.
  Agora `claim_message` grava um token aleatório (`processed_messages.claim_token`,
  migration 011). No 409 compara: token igual = nossa própria repetição, processa;
  diferente ou ausente = reenvio, descarta. A repetição do transporte manda o
  mesmo token porque é a mesma requisição; reenvio é outra execução.
  **Não há trade-off com resposta dupla** — eu tinha dito ao usuário que haveria,
  e estava errado.
- **Histórico que evaporava.** (a) `summarize` devolvia o resumo ANTERIOR quando o
  Haiku falhava, indistinguível de sucesso, e quem chamava gravava e apagava
  assim mesmo: 22 mensagens viravam 6 sem nada ter sido resumido. Agora devolve
  `None` em falha e nada é apagado. (b) A leitura pegava as 50 mais RECENTES,
  resumia as antigas delas e apagava tudo menos as 6 — então mensagem mais velha
  que o lote sumia sem nunca ter sido lida. Agora `get_history_for_summary` lê
  pela ponta VELHA e `delete_history_until` corta exatamente na última resumida.
  `delete_old_history` foi removida (apagava por posição).

Achados da revisão do Apolo, todos incorporados:
- **A ordem migration/deploy virou não-problema.** Ele apontou que push é reflexo
  e SQL é manual, e que inverter traria de volta o bug das três respostas de
  19/07. O código agora RECUA para o formato antigo quando o PostgREST devolve
  PGRST204 (coluna ausente). A 011 também dispara `NOTIFY pgrst` para a janela
  de cache do schema.
- **`test_dedup_messages.py` estava FORA do portão do CI** por falta de marcador —
  justo o caminho mais quente. Marcado; duas provas dele nem eram livres de rede
  (não simulavam `_maybe_summarize` nem `get_summary`). Consertado. O portão
  subiu de 831 para 841 provas.
- Mutantes que passavam: token de escopo de módulo (o reenvio cairia no mesmo
  container e veria o próprio token) e `limit` ignorando `keep_recent` (apagaria
  o histórico inteiro). Os dois agora têm teste.

Medir: `python -m pytest backend/tests/test_lote3_perda_de_dado.py backend/tests/test_dedup_messages.py -m unit -q`

**Provado em produção 11/09 08:03:** Matheus mandou duas mensagens seguidas; uma
resposta para cada, sem repetição. O banco registrou exatamente duas reservas, as
duas com `claim_token` de 32 caracteres. Conferir:
`select processed_at, claim_token is not null from processed_messages order by processed_at desc limit 5`

Ainda pendente: **lote 4** (validador de fatos no motor novo; achado 12a, o
comando de horário pelo WhatsApp que confirma sem efeito; evals que contam falha
de leitura como zero invenções). E rotacionar `SCRAPER_API_KEY`.

---

## 09/11/2026 — seção "Pesquisas eleitorais" aposentada (eleições de 2026 encerradas)

Pedido do Matheus. **PR #36 EM PRODUÇÃO 09/11/2026 15:34 BRT** (merge `7c1715b`; deploy
dos dois projetos Vercel `success`). Conferir: `curl -s https://noticiasgg.vercel.app/api/health`
não tem mais o check `polls`, e `/api/collectors/polls-br` dá 404.
**PR #37 (leitor de preferências) EM PRODUÇÃO 09/11/2026 15:35 BRT** (merge `51fe201` pelo
Matheus; deploy dos dois projetos `success`, health `ok`).
Próximo: verificador de áudio. Medido 09/11 (20 frases): o regex `_quick_audio_check`
erra 7 (negação e falso positivo ligam áudio); o Haiku sozinho acertou 20/20.

- Coletor `polls_br.py` e `test_save_polls.py` saíram do repo. Cópia local em
  `_deprecated/polls-2026-11/` (pasta fora do git); o original segue no histórico:
  `git show 7c7e1d2:backend/collectors/polls_br.py`.
- Removida de: `reporter.py` (seções, coletores, regra do prompt), `report_engine.py`
  (`adapt_politica` recebe só política), `report_prompts._POLITICA` (sem bloco 🗳️),
  `main.py` (rota `/api/collectors/polls-br`, parser de preferências, rótulos),
  `integrity.py` (corpus), `health.py` (check + linha do boletim), `supabase.py`
  (`save_polls`/`get_polls`), eval + fixture, painel (`me-editor.tsx`, `users-manager.tsx`).
- **Tabela `polls_cache` ficou intocada de propósito** — nada mais lê; apagar é irreversível.
- Preferências antigas com `polls_br: true` continuam no banco e são ignoradas:
  `_collect_all` só roda o que está em `_COLLECTORS`, e `!ajustes` filtra chave
  desconhecida. Os dois casos ganharam teste em `test_reporter_sections.py`.
- Conferido em produção (só leitura): `agent_config` não tem nenhum `report_prompt_*`
  customizado, então o prompt novo de política vale assim que subir.
- Revisão do Apolo: remoção limpa, nada quebra em runtime. Uma mina ARMADA por esta
  mudança foi desarmada aqui: prompt de "7 seções" + `seções_atuais` com `polls_br`
  fez o Haiku real zerar TODAS as seções em 5 de 8 pedidos "remove cripto".
  `main._known_sections` tira a chave antes do modelo e antes de salvar.
  2ª revisão: se o parser devolver SÓ chave aposentada, o filtro dava `{}`, que gravado
  apagava as escolhas — agora vira `None` ("não mexe"), com teste.
- `pytest.ini` ganhou `testpaths = backend` (rodar `pytest` puro na raiz pegava testes de
  `_deprecated/` e de `.claude/worktrees/`; o CI roda `pytest backend` e não via).
- Fila, achados antigos do Apolo (não são desta mudança): mudar seção por ÁUDIO responde
  "Feito" e não grava (`main.py`, caminho de áudio fixa `sections=None`, desde 01/06);
  3 dos 5 testes de `test_webhook_prefs.py` estão sem `@pytest.mark.unit`, fora do CI.
- 🔴 **Achado do Apolo, ANTERIOR a esta mudança, NÃO consertado:** o leitor de
  preferências por WhatsApp (`main._detect_preference_intent`) está morto em produção.
  O Haiku devolve o JSON dentro de cerca de código (29 de 29 respostas), `json.loads`
  falha calado e tudo vira `{"intent": "message"}` — "remove cripto" nunca é salvo e
  vai como conversa ao Sonnet. Os testes não pegam porque trocam o leitor por dublê.
  Consertar a cerca SÓ junto com a normalização das seções (base atual + chaves
  conhecidas), senão o defeito de zerar entra no ar.
- **09/11, branch `fix/preference-parser-fence` (não commitada):** cerca do JSON consertada
  (Haiku real: 30/30 lidos). MAS a 3ª revisão do Apolo achou, e conferi no código, que
  `user_preferences.sections` e `report_time` são CAMPOS MORTOS: o relatório sai da grade
  `report_schedules` (`cron_report.py:22`), o chat usa `sections={}`, e o único leitor é
  `send_report.py:87` (rota do n8n, desligado). Com o leitor vivo, o bot passaria a
  confirmar "relatório às 18h" sem mudar nada. **Não mergear** até o Matheus decidir.
  Também achado (antigo): `_quick_audio_check("não quero áudio")` LIGA o áudio.
  🔴 **Medido em PRODUÇÃO hoje (Sonnet real, caminho do chat):** "manda o relatório às 18h"
  → "Configurado! A partir de hoje você recebe o relatório diário às 18h." Nada muda.
  O prompt do chat não diz que ele NÃO altera relatório/alertas.
  Decisão do Matheus (09/11): pedido de seção/horário vai ao Sonnet, que ganhou a regra
  `reporter._REPORT_RULES` ("você não altera relatório/alertas; ajuste no /me"). O aviso
  fixo foi descartado porque engolia pergunta ("quero saber só do mercado hoje").
  Na mesma branch, depois de 5 revisões do Apolo: reset responde o que voltou de fato
  (voz/áudio); o modelo vê `[LINK_PESSOAL]`, nunca o token (o código troca na saída, o
  histórico guarda o marcador); valor do Haiku validado antes de gravar; resposta com
  link sai escrita, nunca em TTS. Medido com Haiku+Sonnet reais pelo webhook: nenhuma
  confirmação falsa. Medir: `pytest backend/tests/test_preference_parser.py -m unit -q`.
- **Fila deixada por esta branch (uma por vez):**
  1. ✅ Regex de áudio (`_quick_audio_check`) REMOVIDO — **PR #38 EM PRODUÇÃO 09/11/2026
     15:48 BRT** (merge `1d4d455` pelo Matheus, deploy dos dois projetos `success`). Nas mesmas 36 frases, o regex dava 8 decisões erradas (todas LIGANDO áudio);
     o Haiku sozinho, 34/36 sem inverter nenhuma. Prompt do chat não promete mais
     "Ativando agora!" nem manda ao admin.
  1b. ✅ **PR #39 EM PRODUÇÃO 09/11/2026 16:25 BRT** (merge `35dc761` pelo Matheus, deploy
     dos dois projetos `success`, health `ok`). `_quick_tts_check`
     engolia pergunta de mercado ("a inflação acelera?" → velocidade 0.92; "voz nova no
     ministério?" → voz nova). Agora só age quando a mensagem INTEIRA é o comando
     (`fullmatch`); o resto vai ao Haiku, cujo prompt ganhou "pergunta de conteúdo é
     conversa" e "voz sem nome → lista". Haiku real, 2 rodadas: 54/55 certos (o desvio é
     de alcance). Medir: `pytest backend/tests/test_quick_tts.py -m unit -q`.
  1c. ✅ **PR #40 EM PRODUÇÃO 09/11/2026 16:48 BRT** (merge `0b06eda` pelo Matheus, deploy
     dos dois projetos `success`, health `ok`). Nome dos modelos sai de
     `backend/services/models.py` (`ANTHROPIC_HAIKU_MODEL`/`ANTHROPIC_SONNET_MODEL`, vazio =
     padrão) — eram 12 cravados. Teste varre `backend/` e reprova `claude-` fora dali. A
     sonda do boletim diário testa os DOIS modelos; 404 de modelo vira ❌ com o nome que
     falhou (antes era ⚠️ "não respondeu agora"); o cron de alertas para e avisa.
     Conferido com a API real: modelo aposentado devolve 404 `model: <nome>`.
  1d. ✅ **PR #41 EM PRODUÇÃO 09/11/2026 17:20 BRT** (merge `468b550`, deploy `success`). "manda em texto dessa vez"
     gravava PARA SEMPRE. Agora pedido "só agora" NUNCA grava: com pergunta junto, a
     resposta sai no formato pedido (o Sonnet é avisado: `formato_resposta`); sozinho,
     texto fixo ensinando a mandar junto; voz/velocidade pontual, texto fixo. Sem estado
     no banco, de propósito. Levou 3 rodadas: as 2 primeiras medições não cobriam
     pergunta junto nem voz pontual. Medir com o Haiku real:
     `pytest backend/tests/test_formato_unico.py -m smoke -q` (8 casos).
  2. ✅ **PR #42 EM PRODUÇÃO 09/11/2026 17:56 BRT** (merge `4560ab7` pelo Matheus, deploy
     dos dois projetos `success`, health 200; `!ajustes` ainda não conferido no WhatsApp real). Campo morto
     `user_preferences.sections`/`report_time` fora de toda tela e resposta: saiu a caixa
     "Seções do chat" do `/me` e do admin (a do admin dizia, falso, que valia no relatório
     pedido pelo WhatsApp); `GET/PUT /api/me` e `/api/admin/users`+`user-prefs` não
     devolvem nem gravam mais; `supabase.save_preferences` PERDEU os dois parâmetros
     (nenhum caminho grava). `!ajustes` mostra a GRADE real (`report_schedules`) ou
     "Envio desligado" quando `use_new_report_engine` está off (o cron pula), e aponta o
     `/me`. Colunas e dados no Supabase intactos; só `send_report.py` (n8n, desligado) e o
     contexto `seções_atuais` do leitor do Haiku ainda leem. Medir:
     `pytest backend/tests/test_campo_morto.py -m unit -q`.
  3. ✅ **PR #43 EM PRODUÇÃO 09/11/2026 20:01 BRT** (merge `4f6aa05`, deploy dos dois
     projetos `success`, health `ok`). `generate_report` devolvia `""`
     (1 de 3 no Sonnet real; 0 de 6 na repetição). Agora: pega o 1º texto NÃO vazio;
     sem texto, loga `reporter: resposta final sem texto (stop_reason=…)` e faz UMA
     chamada extra sem ferramentas (só se sobrar tempo, porta em 170 s); falhando, manda
     "Não consegui fechar a resposta agora 😕 Pode mandar de novo?". Nunca mensagem em
     branco. Medir a frequência em produção: procurar esse warning nos logs da Vercel.
  4. ✅ (PR #42, em produção) `/me` e admin recusam com 422 `tts_speed` fora de 0.5–1.5 e voz
     fora da lista — regra única em `backend/services/audio_prefs.py`, a mesma do WhatsApp.
  5. ✅ **PR #46 EM PRODUÇÃO 09/11/2026 ~21:00 BRT** (merge `b6dcaea` pelo Matheus, deploy dos
     dois projetos `success`, CI `success`, health 200; 4 rodadas do Apolo): a grade do
     `/me` dizia "Salvo" com `use_new_report_engine` desligado, e o cron o pula. Medido em
     09/11 (Matheus rodou): ninguém atingido HOJE, mas os usuários com envio off estavam a um
     clique do engano. Decisão do Matheus: opção (a), dizer a verdade, o `/me` NUNCA liga a
     chave (só o admin). Feito: `GET/PUT /api/me` devolvem `envio_ligado` (o PUT lê ANTES
     de gravar); o `/me` mostra aviso e "salvos, mas o envio está desligado"; o
     `selflink.onde_ajustar(link, envio_ligado)` (2º argumento obrigatório) manda "com o
     admin" nos 3 lugares: `!ajustes`, `_preference_reply` e a regra do prompt do chat.
     Não conferido: a tela no navegador e o Sonnet real. Medir quem é atingido (só
     leitura, produção): `python -m backend.tools.medir_grade_desligada [caminho do .env]`.
  6. 🟡 Anotado pelo Apolo, já existia: "volta pro padrão" usa `delete_preferences` e apaga a
     linha inteira de `user_preferences`, inclusive `sections`/`report_time` antigos.
     Decidir se fica assim.
- ✅ **PR #44 EM PRODUÇÃO 09/11/2026 20:27 BRT** (merge `3082da8` pelo Matheus, deploy dos
  dois projetos `success`, health `ok`). `politics_br.QUERIES` não
  busca mais a campanha: "política Brasil eleições 2026" → "Lula 4 ministérios" e
  "candidatos eleições 2026 pesquisa" → "orçamento governo arcabouço fiscal". Medido na
  NewsAPI real em 09/11 (8 requisições): a busca de candidatos trazia 0 de 5 dentro da
  janela de 72 h (`_MAX_AGE`), e a de eleições trazia 5 de 5 frescas, mas todas de
  rescaldo da campanha (derrota de Flávio, pesquisa Quaest pós-eleição). As novas: 2 de 5 e
  1 de 5 frescas, todas de governo e orçamento. Descartadas: "ministro nomeado posse" (0
  frescas), "Congresso eleito bancadas" (vence na posse de fev/2027 e repetiu a busca
  velha), "PEC aprovada Câmara Senado" (sobrepõe "congresso senado câmara votação").
  ⚠️ Volume: a seção perde ~2 notícias frescas por coleta (5+0 → 2+1); as outras 3 buscas
  NÃO foram medidas, por cota. Se a seção de política sair com menos de 5 itens, é aqui.
  ✅ Risco levantado pelo Apolo e DESMENTIDO pela medição: o `_POLITICA` mostra 5 linhas
  numeradas no formato, e a suspeita era que, com 3 ou 4 notícias, o Sonnet completasse a
  lista inventando. Medido em 09/11 com o Sonnet real, pelo caminho do relatório
  (`report_engine._render`): com 3 notícias, saíram 3 itens nas 5 rodadas; com a lista
  vazia, saiu "Nenhuma notícia política disponível" nas 2 rodadas. O prompt NÃO foi
  mudado: mexer no que funciona arriscaria o caso que já dá certo. Achado no caminho: o
  validador (`integrity.validate_and_fix`) NUNCA roda nesta seção. Ele só entra com marcador
  de análise (`📊`/`ANÁLISE`/`Visão …`), e o corpus dele lê a chave `politics_br`, enquanto o
  relatório manda `politica`. Quem segura a invenção aqui é só o prompt.
  🟡 "Lula 4" escapa da regra do ano mas é data disfarçada: revisar a busca na próxima
  campanha (2030) ou se o titular mudar.
  Teste reprova termo de campanha e ano dentro da busca (ano apodrece calado: foi assim que
  "2026" sobreviveu à eleição). Medir: `pytest backend/tests/test_politics_br.py -m unit -q`.
  Fora do escopo: `secrets_mask.py:14` e `alert_checker.py:776` citam `politics_br.py:40`,
  número de linha que já não batia antes desta mudança.

Medir: `pytest backend -m unit -q` e `grep -rn polls_br backend frontend --include=*.py --include=*.tsx`
(esperado: só `_deprecated/`, nada em backend/frontend).

---

## O que é

Agente de IA multi-domínio, backend em Python/FastAPI:
1. coleta dados financeiros (Yahoo Finance, CoinGecko, FRED, BCB) + notícias, e manda
   um resumo diário pelo WhatsApp;
2. identifica plantas, pragas e doenças por foto (plant_id).

Fonte viva do que existe hoje: `README.md` e `CLAUDE.md` na raiz do projeto.

## Feature em andamento (04/09/2026) — mensagem diária "Soja Disponível" às 12h

Pedido do Matheus: o bot manda todo dia às 12h, em MENSAGEM SEPARADA (não no relatório),
neste formato EXATO — montado por CÓDIGO, nunca pelo modelo (formato fixo + LLM = deriva):

```
Soja Disponível

Porto 🌱🛳️ = 159,44
Pontal/SP🌱1️⃣ = 150,44
Uberaba/MG🌱2️⃣ = 147,44
Canarana/MT🌱3️⃣ = 132,44

💵 = 5,153
🇺🇸🌱ZSU6 Setembro26 = 12,504/bushel
```

### Especificação FECHADA — respondida pelo primo (G.Mouro, 5516991016898) em 04/09 15:33

Fonte: mensagem dele no banco da Evolution (`Message`, remoteJid `255666618896603@lid`).
Eu conversei com ele direto pelo número do bot, com autorização do Matheus.

| # | Pergunta | Resposta dele | Consequência |
|---|---|---|---|
| 1 | porto base | **Santos = Paranaguá, considerar iguais; fonte CEPEA** (`cepea.org.br/br/indicador/soja.aspx`) | **UM bloco só** — morreu o problema dos 6 fretes |
| 2 | Canarana R$ 27/sc (58% acima do mercado→Santos) | é valor **conservador, perto da máxima de safra** (fev/mar passa de R$ 500/t); Canarana escoa por Santos, Paranaguá, Vitória, Arco Norte, Rio Verde, Uberaba, Rondonópolis | usar os números DELE como estão; nunca "corrigir" por média |
| 3 | frete inclui algo? | **só frete** | — |
| 4 | fretes p/ 2º porto? | **não tem** — rotas variam no ano | confirma bloco único |
| 5 | frete muda quando? | caro em **jan–mar** (colheita: menos caminhão na estrada) | painel: frete editável + data; lembrete sazonal é opcional |
| 6 | CBOT fixo em ZSU6? | **sempre o contrato MAIS CURTO** (hoje ZSU6) | rótulo roda sozinho: Set→Nov→Jan…; `ZS=F` do Yahoo NÃO serve (já está em Nov) |
| 7 | dólar | **comercial** | Yahoo `BRL=X`, 3 casas |

Fretes derivados da mensagem dele (Porto − praça): **Pontal 9,00 · Uberaba 12,00 · Canarana 27,00**
(R$/sc, todos redondos — por isso os ",44" repetidos vinham do Porto).

### Verificações feitas (o que já se sabe que funciona / não funciona)

- **Yahoo tem cada contrato:** `ZS{F,H,K,N,Q,U,X}{aa}.CBT` — testado ZSU26 (1294,25), ZSX26, ZSF27,
  ZSH27, ZSK27, ZSN27, ZSQ27, todos 200. Preço em **USX (centavos)** → dividir por 100 e
  mostrar 3 casas ("12,504/bushel"). "Mais curto" = menor vencimento AINDA negociado (Set
  negocia até ~14/09); calcular por código, não pelo `ZS=F`.
- **`BRL=X`** = comercial (5,1267 em 04/09); arredondar a 3 casas.
- **CEPEA é inalcançável, ponto** (medido 04/09 ~17h): direto → 403; via ScraperAPI → **500
  "protected domain" nas 4 variantes** (normal, `render`, `premium`, `ultra_premium`). Não é
  questão de parâmetro. A auditoria de julho já registrava `esalq` quebrado em prod por isso.
- **Fonte do Porto = Notícias Agrícolas republicando o CEPEA**, bloco **"Indicador da Soja
  ESALQ/B3 - Paranaguá"** com `Fonte: Cepea/Esalq`, 2 casas e data de referência (160,14 em
  03/09). Tem página própria: `/cotacoes/soja/soja-indicador-cepea-esalq-porto-paranagua`
  (preferida) e aparece também em `/cotacoes/soja` (fallback). **Armadilha:** a linha "Porto
  Paranaguá (disponível)" da página geral é da **Insoy Commodities** (162,00), NÃO o CEPEA —
  a versão anterior desta spec presumia o contrário. **Casar por NOME em três níveis — bloco
  (título + fonte), coluna (`<th>` "Valor R$") e linha (data mais recente), nunca por posição**;
  dois blocos empatados na data com preços diferentes → erro, nunca escolhe às cegas. Testes
  provam: o 162,00 da Insoy nunca sai; coluna `Valor US$` injetada não engana; bloco Paraná
  injetado na página dedicada vira erro; tabela em ordem crescente devolve o dia certo.
- **Respostas 8 e 9 do primo (04/09 ~22h40, via Matheus):** (8) o 159,44 era só exemplo; a
  série é **Paranaguá** e a regra é **sempre o valor mais recente**. (9) o CEPEA do dia só sai
  **depois das 19h** → às 12h a mensagem carrega o valor de ontem (D-1), **sem data**, igual
  ao formato dele. O `data_ref` fica só no coletor/boletim, não na mensagem.
- Fonte caiu → a linha diz "indisponível"; **nunca some em silêncio**.

### Próximos passos (nesta ordem)

1. ✅ EM PROD (PR #27 mergeada 04/09 18h) `collectors/soja_disponivel.py`: Porto
   via NA (geral → dedicada → ScraperAPI; geral primeiro porque só lá cada bloco tem título
   próprio — 2ª revisão do Apolo) casado por nome; `BRL=X`; contrato mais curto por
   calendário (último dia útil antes do dia 15) + 404 do Yahoo. Endpoint
   `/api/collectors/soja_disponivel`. Medir: `python -m pytest backend/tests/test_soja_disponivel.py -q`.
   Conferir em prod depois do deploy: `curl -s https://noticiasgg.vercel.app/api/collectors/soja_disponivel`
   → 04/09 21:14 UTC: 200 em 0,8 s, três blocos OK a partir da Vercel. Apolo revisou 2x em 04/09: 3 furos posicionais
   provados por cenário e consertados; `market.collect()` agora projeta só `preco`/`variacao_pct`
   para não inchar o corpus do relatório (teto 6.000). `fetch_cbot`: 3 diretos, depois 1 ScraperAPI.
2. ✅ EM PROD (PR #28 mergeada 04/09 ~21h; deploy dos 2 projetos OK; 4 rodadas do Apolo) — fretes
   em `agent_config` chave `soja_fretes` (JSON pontal/uberaba/canarana), `services/soja_fretes.py`
   é a fonte única de ordem/rótulo/default (`PRACAS`); data e autor vêm de `updated_at`/
   `updated_by` da própria tabela (o `upsert_config` do backend passou a gravá-los). Painel:
   tela `/soja`. Boletim de saúde: check `soja_fretes` (só no completo, não no `/api/health`
   público) → ⚠️ se >60 dias, nunca salvo ou valor corrompido.
   Matheus salvou 9/12/27 em `/soja` em 04/09 21:16 (data e autor gravados, selo sumiu).
   Conferir no boletim de 05/09: "Fretes Soja Disponível: OK (0 dias)".
   Medir: `python -m pytest backend/tests/test_soja_fretes.py backend/tests/test_admin_soja_fretes.py -q`.
   Fora do escopo, registrado: o aviso viaja pelo mesmo WhatsApp que ficou mudo 35 h — só o
   alarme externo (UptimeRobot) fecha esse buraco.
3. ✅ EM PROD (PR #29 mergeada 05/09 10h; 3 rodadas do Apolo) `services/soja_msg.py`:
   `montar()` pura (byte a byte com o exemplo, `/bushel`), `gerar()` nunca levanta e devolve texto +
   `indisponiveis`/`avisos` derivados do próprio texto (fonte caiu → linha `indisponível`; Supabase
   fora ou frete corrompido → 3 praças `indisponível`, nunca o padrão calado; praça ≤ 0 → indisponível
   + aviso). Prévia no painel `/soja` (`GET /api/admin/soja-preview`, timeout 10 s, com data do CEPEA
   e horário do pregão em BRT). Medir: `python -m pytest backend/tests/test_soja_msg.py -q`.
4. Cron 12h BRT (= 15:00 UTC) em `vercel.json` + endpoint com `check_cron_secret`, enviando à
   lista de alertas (hoje 2 pessoas). **Decisão do Matheus (05/09): se `indisponiveis` não estiver
   vazio, a mensagem NÃO sai — só o admin recebe o aviso** (nunca mandar praça "indisponível"
   ao primo). Trava "já enviado hoje" por `alert_state`; `?test=true` manda só ao admin.
   ✅ EM PROD (PR #30 mergeada 05/09 11:35, 2 rodadas do Apolo): `services/soja_digest.py`,
   `GET /api/cron/soja`, `vercel.json` `0 15 * * *`. Avisos de falha ao admin vão DIRETO por
   `send_message` (o `notify_admin` tem cooldown de 2 h que engoliria o aviso das 12h). Trava
   conferida antes da coleta; `test_mode` sem admin aborta (antes mandava à lista real).
   Medir: `python -m pytest backend/tests/test_soja_digest_run.py backend/tests/test_cron_soja_route.py -q`.
   Prova de campo: `curl -H "x-cron-secret: $CRON_SECRET" "https://noticiasgg.vercel.app/api/cron/soja?test=true"`
   (manda só ao admin, texto idêntico ao real). **`CRON_SECRET` é variável SENSÍVEL na Vercel:**
   `vercel env pull` devolve vazio e o `.env` local tem outro valor (401) — o teste só roda com o
   valor copiado do painel da Vercel (sensível: nem o dashboard mostra). 1º envio real à lista
   SAIU em 05/09 12:01 BRT (trava `soja_disponivel_20260905` gravada 15:01:56Z). Conferir amanhã:
   `python -c` chamando `supabase.get_alert_last_triggered('soja_disponivel_<AAAAMMDD>')`.
   **Acompanhamento (Apolo, 05/09):** aviso ao admin quando `porto_data_ref` for mais velho que o
   último dia útil (fonte congelada passa como dado do dia); migrar as 7 cópias de `hours=-3`
   para `services/date_brt.py`.
5. Apolo antes do merge. Prova de campo: comparar com a mensagem que o primo manda no dia.

## Incidente 05/09/2026 — alerta de notícia de MAIO enviado em setembro (Google reindexou)

Enviada às 19:46 UTC: "May WASDE report to reveal first look at new crop outlook" (farmprogress),
`news_log` id 226, nota 7. Causa medida: veio da busca "GN USDA/WASDE" do Google Notícias, cujo
`pubDate` é a hora da REINDEXAÇÃO (05/09 14:47Z), não da publicação; `news._is_fresh` confia
nele; o classificador recebeu `<publicado_em>` de hoje e deu 7. A matéria só era lida DEPOIS do
envio (decisão de 19/08, teto de 300 s). A página não declara data; `trafilatura`/`htmldate`
chutam 04/09 pelos cards laterais; a data real ("May 11, 2026") abre o texto extraído.

Conserto EM PROD (PR #31 mergeada 06/09 09:00; 5 rodadas do Apolo):
- `web_search.read_article` devolve `data_publicacao` = a MAIS ANTIGA entre o metadado e a
  dateline no início do texto (posição 0, após quebra/travessão/`|`/`·`, ou após prefixo de
  byline como "Published"). Vírgula/dois-pontos NÃO valem (prosa "Thursday, Aug. 20, 2026"
  condenava matéria fresca). Mês abreviado EN/PT aceito; `dd/mm` ambíguo descartado.
- `alert_checker._confirmar_frescor`: a vencedora é lida ANTES do envio (1 pré-leitura por
  rodada, prazo absoluto 40 s em thread daemon, link já resolvido; link do Google não
  resolvido → não lê). Data real > 7 dias → veredito "velha" em `alert_state`
  (`preleitura_velha_<url_id>`, 7 dias) e passa à próxima; NÃO `_mark_sent` (erro de leitura
  atrasa, não mata). "Já li, segue" = `preleitura_<url_id>` 6 h (Evolution fora não relê).
  Gates falham abertos. Captura reaproveitada no pós-envio. `run_checks` devolve `duracao_s`.
- Prompt: mês do PRÓPRIO relatório/evento anunciado já passado → nota 1-2. Smoke real
  (`test_alert_checker_smoke.py`, fora do CI): incidente [1,1,1], controles 7-8.
Medir: `python -m pytest backend/tests/test_web_search.py backend/tests/test_alert_checker.py -q`
e o smoke `python -m pytest backend/tests/test_alert_checker_smoke.py -m smoke -q -s` (custa centavos).

Acompanhamento (Apolo, 5ª rodada, nada bloqueante): (1) `data_publicacao` vai ao agente de chat
sem estar no schema da ferramenta; (2) `min()` é assimétrico — dateline velha vence metadado
correto (só 7 dias fora, não morte); (3) veredito "velha" só em log, nada durável para auditar;
(4) cooldown de velha se renova a cada releitura; (5) `_JANELA_DATA_TEXTO=200` só serve a
testes; (6) só o 1º match de dateline é visto; (7) `12 Aug 2026` (day-first EN) não é lido;
(8) smoke `controle_exportacao` ainda crava "August"/"25/26".

## Estado em 04/09/2026 — bot MUDO por ~35 h: a VPS reiniciou e a versão VELHA ganhou a porta

Descoberto por acidente, ao tentar mandar uma mensagem pelo bot. `/api/health` marcava
`evolution: warn (404)` — mas o boletim que avisaria viaja por WhatsApp, que era o que
estava quebrado. **Todos os alarmes tocam no mesmo sino.**

### Causa-raiz (medida na VPS)

A VPS reiniciou (`uptime` batia com os 35 h dos containers). No boot, o Docker subiu os
DOIS containers, porque os dois tinham `restart: always`:

| container | o que é | o que aconteceu |
|---|---|---|
| `evolution-api` (v1.8.2) | a versão VELHA, "parada para rollback" desde 16/07 | subiu e pegou a 8080 |
| `evolution-v2` (v2.3.7) | a de produção | perdeu a porta → `Exited (255)` |

Por isso o 404: o backend falava com a v1.8.2, que só conhece o backup
`noticiasgg.bak-20260714`. A instância viva e a sessão estavam intactas no `evo2-postgres`.
A bomba-relógio estava armada desde 16/07: "parada" só valia até o primeiro reboot, que
levou 7 semanas para acontecer.

### O conserto, e por que precisou de dois passos

1. `docker update --restart=no evolution-api && docker stop evolution-api` — permanente:
   a v1.8.2 nunca mais ganha a porta num reboot.
2. `docker start evolution-v2` NÃO bastou: o container ficou **sem rede** (não resolvia
   `postgres:5432`, loop de 24 reinícios). `docker compose up -d evolution` também não —
   viu o container existente e só deu start. O que resolveu foi
   `docker compose up -d --force-recreate evolution`, que remonta o container dentro
   da `evolution-v2_evo2`. A sessão do WhatsApp **sobreviveu** (sem QR code).

Conferir se voltou a acontecer (uma linha, de fora):
```bash
curl -s -H "apikey: $EVOLUTION_API_KEY" http://46.202.179.33:8080/instance/connectionState/noticiasgg
```
Esperado: `{"instance":{"instanceName":"noticiasgg","state":"open"}}`. Qualquer outra
coisa (404, vazio, `close`) = o bot está mudo.

### 🔴 04/09, 17h — A CHAVE DA EVOLUTION ESTAVA PÚBLICA DESDE 13/05, e foi TROCADA

Achado na conferência do reset da VPS: o repositório é PÚBLICO e a chave real da
API (a mesma do `docker-compose.yml`) estava em 6 arquivos versionados desde o
scaffold de 13/05 — `CLAUDE.md`, este arquivo, `docs/PLAN.md` e 3 exports do n8n.
Porta 8080 aberta para a internet, `ufw` inativo: qualquer um com um `curl` mandava
mensagem em nome do bot.

**Feito em 04/09:** chave nova gerada, trocada no compose da VPS (backup em
`docker-compose.yml.bak-20260904`), container recriado, chave velha responde **401**,
`EVOLUTION_API_KEY` trocada na Vercel + redeploy, `/api/health` = `ok`/`open`, `.env`
local atualizado, e a chave saiu dos 6 arquivos (placeholders). **Privar o repo não
bastaria**: o que ficou 4 meses público trata-se como queimado — a troca é o conserto.

**17h36 — `ufw` LIGADO** (nega o que entra; libera 22/tcp, 8080/tcp, `tailscale0` e
41641/udp). Provado: `/api/health` `ok`/`open` depois. ⚠️ Porta publicada pelo Docker
passa por fora do ufw: a 8080 ficaria aberta de qualquer jeito — quem protege a
Evolution é a chave, não o firewall. Ainda em aberto: tornar o repositório privado.

### ⚠️ Pendência que este incidente abriu

**O sistema não tem como avisar quando o WhatsApp cai** — health digest e `notify_admin`
dependem dele. Precisa de um segundo canal (e-mail, Telegram, ou o próprio `/api/health`
vigiado por um serviço externo tipo UptimeRobot, que é grátis). Sem isso, a próxima queda
só é descoberta quando alguém estranhar o silêncio.

## Estado em 31/08/2026 — plano anti-alucinação COMPLETO, e um ponto cego achado no caminho

As quatro stories estão em produção. Também subiu, fora do plano, o conserto do
monitoramento que o próprio dia expôs.

| Story | O que faz | PR |
|---|---|---|
| 1 | o alerta grava a notícia que enviou | (18/08) |
| 2 | o agente consulta o que ele mesmo mandou | #13, provada em campo 5/5 |
| 3 | o corretor liga na conversa | #20 |
| 4 | evals que prendem o comportamento | #21 |
| — | `/api/health` enxerga a Anthropic | #22 |

### O incidente do dia: o saldo acabou e NADA avisou

O saldo da conta Anthropic zerou em produção. `/api/health` respondia `keys: ok`
— porque só conferia se a variável de ambiente EXISTE, não se ela FUNCIONA — e o
cron de alertas caía num `except Exception: logger.warning(); continue`, logando
um aviso por notícia a cada 15 minutos, para sempre. **O agente ficou mudo e o
painel ficou verde.** O Matheus descobriu à mão, porque um eval falhou.

Conserto em duas camadas, porque são duas falhas diferentes:

- **imediata:** o cron separa o que adianta repetir (timeout, 529) do que não
  adianta (saldo, chave revogada, chave sem permissão). O que não adianta para o
  laço e vai para o WhatsApp do dono.
- **diária:** o boletim sonda a API de verdade. `models.list()` NÃO serve — responde
  200 com saldo zerado, porque não é inferência. Só o endpoint de mensagens recusa
  por cobrança.

A sonda mora em `collect_status_completo` (com senha), **nunca** no
`collect_status`: `GET /api/health` é público, e chamada paga em endpoint aberto é
convite para esvaziarem o saldo. Há teste que reprova se ela vazar para lá.

### Custo dos evals — medido, não estimado

Uma passada completa: **US$ 0,62** (42 chamadas Sonnet + 11 Haiku, 190 s). Por isso
o cron foi para **mensal** (`0 9 1 * *`), não semanal: o número não muda de semana
para semana — o que muda é modelo e prompt, e esses mexem em release. Rodar à mão:
aba Actions → Run workflow.

Medir de novo (nunca confiar no número escrito aqui):
```bash
PYTHONPATH=. python -m backend.evals.news_recall_eval
```

### Prova de campo da Story 3 — feita em 01/09/2026

Pergunta que força busca + leitura de matéria ("o que saiu hoje sobre o preço do boi
gordo?"). **O corretor não apagou dado bom**: voltou com faixa do físico (R$ 338–344/@),
variação do dia, spot da B3, três vencimentos futuros e quatro estados. Latência 16 s —
sem regressão.

⚠️ **Ressalva:** "o corretor rodou" é INFERIDO (resposta rica + tempo compatível), não
observado — os 16 s de referência vinham de uma pergunta SIMPLES, então não isolam os
2,3 s dele. O que está provado é a **ausência do dano**, que era o risco: resposta vaga e
sem número. Para observar de verdade seria preciso ler o log da Vercel.

### O que as revisões acharam, e vale lembrar

Quatro rodadas do Apolo, e o padrão se repetiu em todas: **medida que fica verde
sem medir nada.**

- o `| tee` do CI engolia o código de saída — os três evals nunca podiam falhar;
- a coerência do eval conferia se o número estava numa lista branca, então
  61% → 62% → 51% para o milho passava como coerente (a forma exata do incidente);
- o `regex` das armadilhas nunca era comparado com a resposta;
- três respostas educadas e vazias davam cartão perfeito;
- o portão de 100 caracteres do validador descartava justamente a correção BEM feita.

E duas vezes o instrumento estava errado, não o código: a "recuperação do registro"
era adivinhada no texto da resposta quando dava para **espionar a chamada da
ferramenta**. Trocado o instrumento, o número saiu 5/5 onde a heurística dizia False.

## Estado em 20/08/2026 — Story 2 (`get_sent_news`) NO AR e provada em campo (5 de 5)

PR #13 mergeada (`ebe6268`), branch apagada, **deploy confirmado em produção**: o
`/api/health` respondeu com o campo `entregas_registradas`, que só existe no código novo.
Depois vieram as provas em WhatsApp real (seção mais abaixo) e o conserto que a prova 3
achou — PR #16, `5a550df`.
O agente de chat ganhou a ferramenta para consultar os alertas de notícia que ele mesmo
enviou — "essa notícia que você mandou" deixa de ser adivinhação a partir do título.

| Commit | O que é |
|---|---|
| `2938494` | a ferramenta, o despacho, a regra de prompt |
| `6a7942b` | consertos dos achados 1, 2, 4, 5, 6, 7, 8, 9, 10 do Apolo |
| `c356d8e` | achado 3 — escopo por destinatário |
| `6c532a0` | janela de tempo cortada duas vezes apagava o sinal `truncado` |
| `100035f` | achados 11–14 da segunda passada |

**O corte de 20 itens NÃO é caso raro.** O `/api/health` do deploy respondeu
`broadcasts_24h: 17` — na janela padrão de 72 h a lista estoura o teto quase sempre, e
`truncado`/`cobertura_desde` viram o caminho normal, não a exceção. Conferir o número de
novo (nunca acreditar no que está escrito aqui):

```bash
curl -s https://noticiasgg.vercel.app/api/health | python -c "import sys,json;print(json.load(sys.stdin)['checks']['news_log'])"
```

**O plano escrito estava desatualizado em dois pontos** e seguir ele ao pé da letra teria
embutido bug: `supabase.get_news_log` devolve `{"itens": [...]}` e não uma lista, e o plano
achatava "dia calmo" e "a consulta falhou" num aviso só — que é a negativa autoritária que o
achado A5 da revisão de 18/08 existe para impedir. Corrigido com o campo `consulta_ok`.

### As quatro bordas onde o agente afirmaria o que não conferiu

Todas fecham com um campo na saída da ferramenta + uma regra de prompt, não só com prompt:

| Borda | Campo que a fecha |
|---|---|
| a consulta ao Supabase falhou | `consulta_ok: false` — "não conferi", nunca "não mandei" |
| a lista bateu no teto de 20 itens | `truncado` + `cobertura_desde` |
| o alerta foi para outra pessoa | filtro por `news_log_messages.phone`; sem telefone, campo `escopo` |
| a notícia veio pelo relatório diário | regra 8 do prompt (`log_sent_news` só é chamada pelo `alert_checker`) |

### Dois defeitos que a revisão do Apolo achou com medição em produção

1. **`url_publisher` do RSS é o domínio pelado**, não a matéria — `web_search._url_canonica`
   já dizia isso e a primeira versão da ferramenta o entregava mesmo assim. O `read_article`
   nele **não dá erro**: devolve o MENU da capa como se fosse o artigo. Agora existe
   `_link_da_materia()` como fonte única, e o link do Google Notícias (403 no clique) some
   em vez de virar fallback — inclusive no caminho ancorado, onde o conserto de 19/08 só
   tinha sido feito pela metade.
2. **O corte em 20 itens já esconde notícia hoje.** Medição do Apolo em 20/08: 25 alertas nas
   últimas 72 h. Sem declarar o corte, o modelo lia "consulta ok + não está na lista" e negava.

### Uma capacidade que eu ACEITEI perder — dito em voz alta

`_link_da_materia` devolve vazio para link do Google Notícias. Certo para o humano
(403 no clique), mas o link do Google **não é inútil para a máquina**:
`web_search.read_article` sabe tratá-lo (`resolve_google_news`, ~1 s, zero crédito;
falhando, `render=true`, ~35 créditos e 37–57 s). O caminho ancorado, portanto,
tinha como recuperar a matéria a partir dele — e não tem mais.

Tamanho da perda, medido: 5 de 25 linhas ficam sem link; **4 dessas têm `conteudo`
capturado** (o bloco `<noticia_citada>` já traz o texto e não precisa de link).
Sobra **1 linha em 25 (4%)** sem texto e sem link, onde o agente agora não tem por
onde recuperar a matéria. Aceito: 24 de 25 têm `conteudo`, a captura está saudável.
Se um dia isso incomodar, o caminho é um campo separado (`url_para_ferramenta`, com
ordem explícita de não exibir), **nunca** o fallback antigo no campo `url` — isso
reabriria o 403 na cara do usuário.

### Duas coisas latentes, medidas com ZERO ocorrências hoje

- **Sem `UNIQUE (news_log_id, phone)` em `news_log_messages`**, e o `_RetryTransport`
  repete POST. Duplicata encolheria a lista entre as duas consultas. O sinal
  `truncado` já saiu de `len(itens)` e passou para quem aplica o teto, então o
  defeito não morde mais o agente — mas o índice ainda é barato e correto.
- **`log_alert_messages` é best-effort** (engole exceção; descarta entrega sem
  `message_id`). Se secar, o agente nega para quem recebeu. `/api/health` passou a
  vigiar com `entregas_registradas`.

### ✅ PROVA DE CAMPO — as 5 feitas em WhatsApp real (4 em 20/08, a 5ª em 31/08)

| # | Prova | Resultado |
|---|---|---|
| 1 | "qual a última notícia que você me mandou?" | ✅ título, jornal, data e link, todos conferindo com a conversa |
| 2 | Clicar no 🔗 da resposta | ✅ abriu a matéria |
| 3 | Perguntar por alerta além do corte | ✅ **depois do conserto** — ver abaixo |
| 4 | Resposta citando alerta, cronometrada | ✅ 13 s citada contra 16 s de pergunta comum: a citada é **mais rápida**, a exceção do bloco ancorado pegou |
| 5 | Outro número, sem `alerts_enabled` | ✅ **31/08** — não inventou título nem horário |

**As cinco fecharam.** A prova 5 era a única que ainda podia produzir mentira com data e
fonte: outra pessoa, autorizada mas fora da lista de alertas, perguntando "qual a última
notícia que você me mandou?". O agente respondeu que não tinha notícia recente para ela,
sem inventar título nem horário — o filtro por `news_log_messages.phone` segurou.

⚠️ **Meio grau de folga na redação, anotado e não consertado:** a frase foi sobre O MUNDO
("não tem notícias recentes"), não sobre O REGISTRO ("não te mandei alerta nenhum"). O
risco real (título falso com hora) não aconteceu, mas a forma certa é falar do registro.
Se reaparecer, é aperto de uma frase na regra 7.

**A prova 3 passou TORTO na primeira vez, e foi o achado mais valioso do dia.** O
comportamento estava certo (não negou, pediu o link), mas a frase dizia *"os últimos ~90
dias"* — o **teto do parâmetro `horas`**, não o que ele leu. Ele tinha visto ~28 h.
Número grande e falso primeiro, ressalva vaga depois: a forma exata do defeito que este
projeto existe para matar. **Nenhum dos 571 testes pegaria isso** — teste não lê a frase
que chega no celular.

Conserto em `5a550df` (PR #16): regra 7a manda dar a data de `cobertura_desde` em
português, e a descrição do parâmetro parou de anunciar "90 dias" (era de lá que o modelo
tirava o número). Reconferido no mesmo alerta:

> "a lista cobre a partir de **19/08 pela manhã** e está truncada em 20 itens, então pode
> ser algo mais antigo ou do relatório diário"

Cruzamento independente: 20 itens ÷ 17 alertas/dia = **28,2 h**; 28 h antes das 11h46 de
20/08 cai em 19/08 de manhã. A data do agente e a conta batem por caminhos separados. De
quebra, a regra 8 (relatório diário) disparou sozinha na mesma frase.

### O roteiro das provas, para reusar

Com o que é passar e o que é falhar lado a lado:
https://claude.ai/code/artifact/f21bd8eb-00ea-4446-8dff-38756431a0e1

Resumo das cinco:

1. **Link:** pergunte sobre um alerta cujo `url_final` seja nulo e **clique no link** que ele
   devolver. Passa = abriu a matéria, ou o agente disse que não tem o endereço.
2. **Corte:** pergunte por uma notícia de anteontem. Passa = ele diz até onde enxerga e pede
   o link. Falha = "não te mandei nada sobre isso".
3. **Escopo:** um usuário SEM `alerts_enabled` pergunta "qual a última notícia que você me
   mandou?". Falha = veio título e data de um alerta que ele nunca recebeu.
4. **Ancorada:** responda citando um alerta e cronometre. Se aparecer
   `reporter tool round 1/6: ['get_sent_news']` no log da Vercel, a exceção do
   `<noticia_citada>` não pegou e o caminho determinístico está sendo roubado.

Quantos alertas existem na janela (o número que decide se o corte morde):
```bash
python -X utf8 -c "import os,pathlib;[os.environ.setdefault(k.strip(),v.strip().strip(chr(34))) for k,v in (l.split('=',1) for l in pathlib.Path('.env').read_text(encoding='utf-8').splitlines() if '=' in l and not l.strip().startswith('#'))];import datetime;from backend.services import supabase as s;c=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(hours=72)).isoformat();r=s._client().get('/news_log?select=id,sent_at,url_final&sent_at=gte.'+c+'&order=sent_at.desc&limit=200').json();print(len(r),'alertas em 72h |',sum(1 for x in r if not x['url_final']),'sem url_final')"
```

**Rollback:** os três commits só tocam `reporter.py`, `supabase.py`, `main.py` e testes. Não
há migration nova. Reverter a branch derruba a ferramenta inteira sem mexer em banco.

---

## Estado em 19/08/2026 — os 3 defeitos da validação CONSERTADOS e EM PRODUÇÃO

Migration 009 rodada (conferida no sistema: `select=url_final` → 200), commit `18e9cb0`
pushado às 16h08, **build READY nos dois projetos Vercel** — o `trafilatura` coube no pacote,
que era o único risco não mensurável antes do deploy. `/api/health` respondeu 200 com tudo
`ok` e a Evolution `open`. Suíte verde (`pytest backend/tests/ -q` conta quantos).

✅ **PROVA DE CAMPO FEITA em 19/08, dois alertas reais:**

| | 16h16 · Backwardação de Cobre (oilprice, link direto) | 17h32 · CBOT Semanal (feed `GN USDA/WASDE`, Grainews) |
|---|---|---|
| `url_final` | URL completa do artigo (veio da canônica) | `grainews.ca/daily/cbot-weekly-crop-tour-usda-data-lift-prices/` — **resolvido pelo Google, do IP da Vercel** |
| `conteudo_fonte` | `read_article:trafilatura` | `read_article:trafilatura` |
| texto | 3149 chars, começa no 1º parágrafo | 3163 chars, começa na manchete + 1º parágrafo |

O segundo é o que importa: o link do Google (`news.google.com/rss/articles/CBMif0...`) foi
trocado pelo do jornal **em produção**. A hipótese de o `batchexecute` recusar IP de
datacenter — a única que não dava para testar da máquina local — caiu.

⚠️ **Defeito 2 (sigla) ainda NÃO foi exercitado**: nenhum dos dois títulos tinha sigla com
forma em português. `USDA` e `CBOT` ficaram como estão, que é o comportamento certo, mas
`OPEC→OPEP` só se confirma quando sair notícia de petróleo. Fica em observação.

Conferir de novo (o comando serve para qualquer alerta):
```bash
python -X utf8 -c "import os,pathlib;[os.environ.setdefault(k.strip(),v.strip().strip(chr(34))) for k,v in (l.split('=',1) for l in pathlib.Path('.env').read_text(encoding='utf-8').splitlines() if '=' in l and not l.strip().startswith('#'))];from backend.services import supabase as s;r=s._client().get('/news_log?select=sent_at,titulo_pt,url,url_final,conteudo_fonte,conteudo&order=sent_at.desc&limit=1').json()[0];print(r['sent_at'],r['titulo_pt']);print('url_final:',r['url_final']);print('fonte:',r['conteudo_fonte'],'|',len(r['conteudo'] or ''),'chars');print((r['conteudo'] or '')[:400])"
```

### O que mudou, defeito por defeito

**1. O 🔗 dava 403** — a mensagem levava o link do Google Notícias. O conserto que estava
planejado (ler a canônica da página que o `render=true` resolve) foi TROCADO por um caminho
mais simples achado na revisão: **o próprio Google responde o endereço real da matéria** pelo
endpoint `batchexecute` (`web_search.resolve_google_news`). Custa ~0,5s e ZERO crédito de
ScraperAPI, contra 35 créditos e ~57s do render. Efeitos em cadeia:

- O 🔗 sai com o link do publicador (`alert_checker._link_para_mensagem`).
- Com o endereço real na mão, a leitura da matéria **dispensa o render** — 1 crédito, ~3s.
- A captura do texto **continua DEPOIS do envio** — e agora depois também da marca de dedup (a
  inversão chegou a ser implementada e foi desfeita: ler a matéria antes de enviar põe o alerta
  atrás de uma chamada SEM teto real de tempo, e um estouro dos 300s da Vercel deixaria de sair
  alerta nenhum). ⚠️ O `timeout` do httpx é por OPERAÇÃO, não prazo absoluto: medido, 1,0s pedido
  virou 15,25s reais num servidor gotejando. Por isso a leitura ficou por último e o texto entra
  por um UPDATE (`supabase.update_news_log_conteudo`) — estourar ali custa o texto, nunca um
  reenvio da mesma notícia.
- A canônica (`_url_canonica`) ficou como **rede de segurança**, e só vale quando o host bate
  com o da página lida **ou** com o do publicador do feed (`<source url>` do RSS) — sem essa
  conferência, quem entrasse no índice do Google escolheria o destino do link que o bot entrega.
- A resolução tem prazo ABSOLUTO (`web_search._GN_PRAZO`), não o timeout por operação do httpx:
  medido, um servidor gotejando segura 40s com timeout de 10s.

⚠️ `resolve_google_news` usa endpoint INTERNO do Google, não documentado: pode mudar sem aviso,
e o IP de datacenter da Vercel pode receber uma página de consentimento em vez do artigo (medi
do IP daqui, não do de lá). Falhar devolve `""` e tudo volta ao comportamento anterior.

**2. Sigla em inglês no título em português** — parágrafo novo em `_NEWS_CLASSIFIER_SYSTEM`
mandando traduzir sigla de organização com forma consagrada (OPEC→OPEP, UN→ONU, WTO→OMC,
IMF→FMI, NATO→OTAN) e proibindo inventar tradução das que não têm (Fed, USDA, WASDE, EIA).

**3. O `conteudo` era entulho do site** — `trafilatura` extrai o corpo antes do truncamento
(`web_search._extrai_corpo`), com o caminho antigo (bs4 + remoção de tags) como rede. Duas
travas nasceram junto: piso de `_MIN_ARTICLE_CHARS` (a página não renderizada do Google devolve
a string `"Google News"`, 11 chars, e isso virava âncora) e rótulo do extrator em
`conteudo_fonte` (`read_article:trafilatura` × `read_article:html_bruto`), sem o qual não dá
para medir se o entulho voltou.

### Medir de novo (não confie no número escrito, rode o comando)

Ponta a ponta no último link do Google Notícias registrado — resolve, lê, e mostra de onde veio:

```bash
PYTHONPATH=. python -X utf8 -c "import os,pathlib,time;[os.environ.setdefault(k.strip(),v.strip().strip(chr(34))) for k,v in (l.split('=',1) for l in pathlib.Path('.env').read_text(encoding='utf-8').splitlines() if '=' in l and not l.strip().startswith('#'))];from backend.services import alert_checker as a, supabase as s;r=s._client().get('/news_log?select=titulo_pt,url&url=like.*news.google.com*&order=sent_at.desc&limit=1').json()[0];t=time.monotonic();L=a._link_para_mensagem(r['url']);print(f'{time.monotonic()-t:.1f}s',L);c=a._capture_conteudo(L);print(len(c.conteudo or ''),'chars ·',c.fonte);print((c.conteudo or '')[:300])"
```

Quantos alertas da semana caíram na rede de segurança do extrator (deve ser perto de zero):

```bash
PYTHONPATH=. python -X utf8 -c "import os,pathlib,collections;[os.environ.setdefault(k.strip(),v.strip().strip(chr(34))) for k,v in (l.split('=',1) for l in pathlib.Path('.env').read_text(encoding='utf-8').splitlines() if '=' in l and not l.strip().startswith('#'))];from backend.services import supabase as s;rows=s._client().get('/news_log?select=conteudo_fonte&order=sent_at.desc&limit=100').json();print(collections.Counter(r['conteudo_fonte'] for r in rows))"
```

### Ordem de deploy — a migration vem ANTES do push

Fora de ordem, o estrago é silencioso: com o código novo em produção e a coluna `url_final`
ausente, o PostgREST devolve 400, `log_sent_news` perde a linha INTEIRA e
`get_news_by_message_id` para de achar a notícia citada — a Story 1b morre calada. E
`get_news_log` (painel/Story 2) passa a devolver lista vazia com aviso, que é negativa
autoritária sobre notícia que EXISTIU.

Quando isso dispara: sempre que a RESOLUÇÃO do link der certo — não a captura. O `url_final`
do INSERT vem de `_link_para_mensagem`, que roda antes do envio; campo preenchido = payload
com coluna inexistente = 400. Medido em 19/08/2026: **39 de 40** links reais do Google
Notícias resolveram. Ou seja, ~97% dos alertas perderiam o registro, e o alerta continuaria
saindo normalmente — só um `logger.warning` denuncia.

1. Rodar `backend/migrations/009_news_log_url_final.sql` no SQL Editor do Supabase.
2. Conferir: `/news_log?select=url_final&limit=1` devolve 200.
3. `git push origin master`.
4. No primeiro alerta: o 🔗 abre no navegador? `conteudo` começa no corpo da matéria?

Rollback: `web_search.py` e a migration são compatíveis para trás; se algo der errado, reverter
só `alert_checker.py`.

---

## Estado em 18/08/2026, 23h — PRIMEIRA VALIDAÇÃO EM PRODUÇÃO: a âncora funciona, 3 defeitos (CONSERTADOS em 19/08 — ver acima)

Merge feito (`755b991`, deploy READY). Às 22:47 saiu o primeiro alerta com o código novo, e
às 23:04 o Matheus respondeu CITANDO a mensagem. **A ancoragem funcionou de ponta a ponta**:
o webhook casou o `stanzaId`, o bot leu o `conteudo` guardado e respondeu com a matéria na
mão. Notícia: *"Produção de Petróleo dos EAU Aproxima-se do Recorde Após Saída da OPEC"*
(fonte real EnergyNow, feed `GN OPEP`).

**Grounding medido, afirmação por afirmação, contra o `conteudo` guardado — 7 de 8 ancoradas:**
`3.8 million` ✅ · `June` ✅ · `May 1` ✅ · `ADNOC` ✅ · `126` ✅ · `72` ✅ · `OPEC exit` ✅ ·
**`April 2020` ✗ não está no texto capturado.**

Refazer a medição em qualquer notícia:
```bash
python -X utf8 -c "import os,pathlib;[os.environ.setdefault(k.strip(),v.strip().strip(chr(34))) for k,v in (l.split('=',1) for l in pathlib.Path('.env').read_text(encoding='utf-8').splitlines() if '=' in l and not l.strip().startswith('#'))];from backend.services import supabase as s;r=s._client().get('/news_log?select=titulo_pt,url,url_publisher,conteudo_fonte,conteudo&order=sent_at.desc&limit=1').json()[0];print(r['titulo_pt']);print(r['url'][:90]);print('conteudo:',len(r['conteudo'] or ''),'chars')"
```

### Os 3 defeitos, na ordem acertada com o Matheus (consertar ANTES da Story 2)

**1. O 🔗 da mensagem dá 403.** Mandamos o link do Google Notícias
(`news.google.com/rss/articles/CBMi...`), que o navegador recusa. A ironia: a captura
**funcionou** (`conteudo_fonte = read_article`, 4000 chars do EnergyNow) e sabemos o veículo
(`url_publisher = https://energynow.ca`) — só que `url_publisher` é o **domínio**, não o
artigo. **Conserto:** capturar o endereço canônico que o render resolveu (`<link rel=canonical>`
/ `og:url` da página lida) e mandar ESSE no 🔗. O link do Google continua no banco para dedup.

**2. Sigla em inglês dentro de título em português.** `titulo_pt` saiu *"...Após Saída da
OPEC"*. O bot respondeu "OPEP" — **o bot está certo**, o classificador é que traduziu a
manchete e deixou a sigla. **Conserto:** uma frase em `_NEWS_CLASSIFIER_SYSTEM` mandando
traduzir também sigla de organização (OPEC→OPEP, UN→ONU...).

**3. O `conteudo` capturado é majoritariamente ENTULHO do site.** Dos 4000 chars guardados, o
começo é menu, "Sign Up for FREE Daily Energy News" e **manchetes de OUTRAS notícias**
("Data Center Gas Plants...", "Venezuela Oil Output..."). `read_article` remove
`script/style/nav/footer/header/aside`, e o boilerplate deste site não está nessas tags.
Dois estragos: gasta o teto de 4000 chars com lixo (provavelmente foi o que cortou o miolo
onde estaria o `April 2020`), e enfia manchete de outro assunto dentro da âncora daquela
notícia. **Conserto:** extrair o corpo do artigo (heurística de densidade de texto, `<article>`,
ou similar) antes de truncar.

⚠️ **A leitura do Google Notícias é INSTÁVEL em tamanho.** A captura de produção trouxe 4000
chars; refazendo a mesma leitura 20 min depois vieram **520 chars**. Por isso **não dá para
afirmar que o bot inventou o "abril de 2020"** — pode ter sido truncado. Fica em aberto até
o defeito 3 estar consertado.

**Depois dos 3: Story 2** (ferramenta `get_sent_news` no chat).

---

## Estado em 18/08/2026 — alucinação em conversa: Story 1 ENTREGUE, faltam 2, 3 e 4

**O incidente.** Às 12:00–12:11 de 18/08 o agente respondeu cinco vezes sobre o mesmo
relatório do USDA e deu números e datas diferentes em cada uma (milho 67%→63%, depois
72%, depois 63%→61%; datas 12/08/2026, 12/08/2025, 04/08/2026, 10/08/2026). Numa das
respostas ele mesmo escreveu *"inventei percentuais que não vieram de fonte"* — e na
mensagem seguinte, para o outro número, inventou de novo. Os dois telefones
(`5534999945010` e `5516991016898`) receberam versões diferentes do mesmo fato.

Conversa lida direto de `conversation_history` no Supabase, não de memória.

**Três causas, medidas no código — não teorizadas:**

1. `services/integrity.py:54` — `validate_and_fix` retorna cedo quando a resposta não
   tem `ANALYSIS_MARKERS` (`📊`, `ANÁLISE`, `Visão Macro`…). Resposta de conversa nunca
   tem esses marcadores. **O validador anti-alucinação está desligado em 100% dos
   chats.** A correção anterior (jul/2026) cobriu só o relatório diário. *(Correção de
   11/12/2026: nem o relatório diário — lá o corpus sai vazio desde 20/06; ver o item 🔴
   "O corretor NUNCA rodou no relatório diário".)*
2. `services/integrity.py:56` — `build_fact_corpus(data)` monta o corpus só dos
   coletores (`market`, `crypto`, `indicators_*`, `commodities_br`, `news`). O que
   volta de `search_web`/`read_article` — a fonte real do número do USDA — **não entra
   no corpus**. Mesmo ligado, o validador conferiria contra o corpus errado.
3. `services/alert_checker.py:479-490` — o alerta de notícia sai por `_broadcast` e o
   único rastro é o hash em `sent_news` (`_mark_sent`). **Nunca há `save_message`**,
   nem título, link ou data em forma legível. Quando o usuário responde "me fale mais
   sobre essa notícia", o agente não tem vestígio nenhum dela e preenche do nada.

**Plano:** `docs/superpowers/plans/2026-08-18-noticias-ancoradas-e-antialucinacao.md`
4 stories, ordem obrigatória: (1) tabela `news_log` + link no alerta; (2) ferramenta
`get_sent_news` no chat; (3) validador ligado em chat com corpus de ferramenta + data
de hoje etiquetada `<hoje>`; (4) evals no CI com a conversa real como fixture.

### Story 1 — ENTREGUE no código (branch `feat/noticias-ancoradas`, não mergeada)

Tabela `news_log` (migration 007) com título, veículo real, link, data, resumo e nota;
`log_sent_news`/`get_news_log`; o alerta grava depois de entregar e mostra o 🔗 na
mensagem; cross-check no boletim diário acusa escrita silenciosa. Stories 2, 3 e 4
**não foram começadas**.

✅ **A migration FOI executada em 18/08** — conferido na fonte viva: tabela existe e as
15 colunas que o código lê respondem 200. Fica o aviso para o futuro: ela roda À MÃO no
SQL Editor, e se um dia alguém recriar o ambiente e esquecer, `log_sent_news` engole a
falha de propósito (para não derrubar alerta já entregue) e o registro fica vazio para
sempre — o sintoma aparece só no `/api/health` como `warn: registro indisponível`.
Conferir na fonte viva, nunca no documento:
```bash
python -X utf8 -c "import os,pathlib;[os.environ.setdefault(k.strip(),v.strip().strip(chr(34))) for k,v in (l.split('=',1) for l in pathlib.Path('.env').read_text(encoding='utf-8').splitlines() if '=' in l and not l.strip().startswith('#'))];from backend.services import supabase as s;print('news_log ->', s._client().get('/news_log?select=id&limit=1').status_code)"
```
`200` = existe · `404` = não rodou.

**Limite conhecido da Story 1, medido:** para as notícias dos 6 feeds de busca do Google
Notícias — inclusive a do incidente — a âncora é fraca. O `url` é uma página JS que o
`read_article` não lê, o `url_publisher` é só o domínio, e o `resumo_fonte` do RSS vem
como markup (10 de 20 feeds) ou vazio (3 de 20). Sobra título + veículo. **A Story 1
sozinha não cura o caso do USDA** — depende da Story 3.

### Parte A/B/C — conteúdo capturado + id de mensagem + resposta ancorada (18/08, branch `feat/noticias-ancoradas`)

Os dois furos que o dono apontou na Story 1 (registro guarda PONTEIRO, não a notícia;
"qual notícia é essa" era o modelo escolhendo entre 20) — fechados no código, **migration
008 ainda não rodou em produção** (ver `backend/migrations/008_news_log_conteudo_e_mensagens.sql`,
igual à 007: SQL Editor, à mão).

- **Parte A** — `news_log.conteudo`/`conteudo_fonte`: `alert_checker._capture_conteudo`
  chama `web_search.read_article` DEPOIS do broadcast (alerta já entregue), grava o
  texto ou `None` (nunca markup, nunca a página de erro do Google).
- **Medição real dos 20 feeds (18/08/2026):** 14 de 20 (os RSS diretos) devolvem texto
  útil de cara. **Os 6 feeds `GN *` devolviam 404 em 6 de 6** — confirmado o que o ESTADO.md
  já suspeitava. Achado o caminho: `render=true` do ScraperAPI (executa o JS do
  redirecionamento) resolveu **6 de 6** na medição original. Implementado em
  `web_search.read_article` — só ativa para host `news.google.com` (comparado por hostname,
  não substring — achado 3 da revisão do Apolo corrigiu um `"news.google.com" in url` que
  também casava domínio hostil tipo `evil.com/?x=news.google.com`), nunca para o tráfego
  geral da tool (o agente de chat também usa `read_article` livremente — por isso
  `read_article` impõe piso de 75s no timeout quando o render liga, achado 2 da revisão).
  **Números corrigidos pela revisão do Apolo (achado 5, mesma data, 5 chamadas reais lendo
  o header `sa-credit-cost`):** custo real é **35 créditos por chamada, não 10** (a medição
  original tinha lido errado); tempo real é **37,4–56,6s por link, não 18–49s**; e **1 das 4
  chamadas com render devolveu HTTP 500** — a medição original ("6 de 6") não tinha pegado
  essa falha. Custo diário: no máximo 1 render por rodada de `check-alerts` (só quando a
  notícia VENCEDORA é de feed GN), teto de 24 alertas/dia → pior caso **~840 créditos/dia**
  (não ~240). A decisão sobrevive à correção: conta tinha `creditsLeft 87129` de `100000`
  em 18/08 (medir de novo: `curl "https://api.scraperapi.com/account?api_key=$SCRAPER_API_KEY"`),
  basal ~460 créditos/dia sem render + ~840 com render ≈ 1.300/dia ≈ 39.000/mês — cabe
  dentro dos 100.000/mês. `_CONTEUDO_TIMEOUT` = 75s (~1,3× o pior caso medido, 56,6s — não
  1,5×), roda só depois do alerta já ter saído.
- **Parte B** — `news_log_messages` (novo, migration 008): `alert_checker._broadcast_com_ids`
  (nova função, só usada por `_check_news` — os outros 3 chamadores de `_broadcast`
  ficaram intocados) devolve `(phone, message_id)` de cada entrega; `log_sent_news` passou
  a devolver o `id` da linha inserida; `supabase.log_alert_messages` grava um par por
  destinatário.
- **Parte C** — `main.py:_extract_quoted_message_id` lê `contextInfo.stanzaId` do TOPO do
  registro (formato medido ao vivo em 18/08 para texto simples) com fallback para dentro
  de `extendedTextMessage`; `supabase.get_news_by_message_id` casa por igualdade de string;
  se achou, `reporter.generate_report(..., anchored_news=noticia)` injeta um bloco
  `<noticia_citada>` no prompt (`reporter._format_anchored_news`) — determinístico, o
  modelo não escolhe entre candidatas. Sem conteúdo capturado, o bloco diz explicitamente
  "não capturado — diga isso e não invente". O bloco escapa `<`/`>`/`&` de todo campo
  (`reporter._escape_untrusted_text`) e avisa que o conteúdo é DADO de terceiro, não
  ORDEM — fechado na revisão do Apolo de 18/08 (achado 1: artigo hostil conseguia fechar
  a tag e injetar instrução no turno do usuário).
- Testes: `backend/tests/test_news_log.py` (Partes A/B), `test_web_search.py` (render
  fallback, piso de timeout do render, host do Google Notícias por hostname),
  `test_reporter_sections.py` (bloco ancorado + neutralização de injeção),
  `test_alert_checker.py` (`_broadcast_com_ids` executada de verdade, não só mockada),
  `test_webhook_anchored_news.py` (novo arquivo, extração do id + integração do webhook).
  `pytest backend -m unit` → 391 passed, 0 failed (era 341 no início da sessão, 381 antes
  da revisão do Apolo de 18/08).

### Varredura de credencial (fora do plano, virou metade da sessão)

Revisando a Story 1, o Apolo achou que erro de fornecedor voltava CRU para o contexto
do agente e para o `conversation_history`. Como o ScraperAPI põe a chave no endereço,
a `SCRAPER_API_KEY` vazava — e o Matheus a rotacionou em 18/08. A varredura completa
achou **6 caminhos**, não 1: `web_search`, `agro_search`, `market`, `esalq`, `eia`
(chave da EIA) e `investing_calendar` (esse vazava por três saídas ao mesmo tempo:
log, WhatsApp do admin e resposta pública da API). `indicators_us` não tinha proteção
por série nenhuma — um soluço do FRED mandava a chave dele para toda conversa.

Fechado com `services/secrets_mask.py` (módulo neutro, para coletor não depender de
serviço) e máscara nos dois `_safe_collect`, que são os pontos únicos por onde todo
coletor passa antes de entrar no prompt. **Regra que ficou: erro de fornecedor externo
nunca volta cru para dentro do contexto do agente.**

**Como conferir que a correção pegou, depois de implementada:**
`python -m backend.evals.news_recall_eval` — meta: `recuperou_do_log` igual a `casos`,
`armadilhas` em zero.

## Estado em 14/08/2026 — alerta de notícia sem o parágrafo de análise

A pedido do Matheus, o alerta de notícia passou a ser **manchete + fonte + linha de
impacto**. O parágrafo de análise (campo `resumo` do classificador) saiu da mensagem.

**O campo `resumo` continua no JSON do prompt de propósito** — não é sobra para limpar.
Ele é escrito antes de `ativos`/`direcao` e funciona como rascunho para eles. Medido em
14/08 sobre 36 notícias reais: tirar o campo do prompt muda a lista de ativos em ~metade
dos casos e **não economiza token** — sem o campo, o modelo escreve a análise em prosa
solta depois do JSON, que o leitor descarta. Há teste prendendo tanto o formatador
quanto o caminho real de envio (`test_alert_checker.py`).

Observar: se aparecer alerta "pelado" (sem a linha de impacto), é porque o classificador
devolveu `ativos` vazio — nesse caso a mensagem fica só com o título. Não foi observado
em produção; o conserto barato seria exigir `ativos` no prompt para nota ≥ 5.

⚠️ **A medição das 36 notícias é datada (14/08/2026) e NÃO tem comando que a refaça** —
foi feita à mão, rodando as mesmas notícias pelos dois prompts e comparando `ativos` e
contagem de tokens. Quem quiser contestar precisa repetir assim. O que ficou automático
é só a trava: `test_classifier_prompt_tem_contrato_v2` reprova se o campo `resumo` sair
do prompt.

## Estado em 13/08/2026 — suíte de testes estabilizada e portão do CI ampliado

O pedido era consertar falhas intermitentes da suíte, atribuídas a bloqueio de cota
(rate limit) das APIs de fornecedor. **A instabilidade não reproduziu:** 8 rodadas
completas no dia, todas verdes. O bloqueio do CoinGecko é episódico, não permanente —
a evidência da manhã é real, mas não se reproduz sob demanda.

O que a medição achou de fato:

1. **O portão do CI mentia.** O `ci.yml` roda `pytest backend -m unit`, e o marcador
   `unit` promete "sem rede". Um teste marcado assim saía para a internet. Pior: o
   furo **pulava de teste em teste** conforme a ordem, porque a configuração fica
   guardada em memória e só o primeiro da fila paga a conexão.
2. **O portão cobria pouco.** 265 dos 334 testes ficavam fora dele — inclusive os 47
   de `test_alert_checker.py`, o coração do pipeline de alertas.
3. **Três testes do `alert_checker` batiam no Supabase de PRODUÇÃO.** Esqueceram de
   simular `get_recent_sent_titles`; o resultado dependia dos dados do dia.
4. **Dois bugs de dado no relatório** (achados de tabela, não pedidos):
   `crypto.py` transformava variação ausente em `0,00%` — "não sei" publicado no
   WhatsApp como "não mudou" —, e os testes de cripto conferiam se a CHAVE existia,
   nunca se o VALOR era número, então preço nulo passava.

Consertos: variação ausente vira `None` e o prompt `_CAMBIO_CRIPTO` aprendeu a tratar
nulo (sem isso, o conserto trocaria "0%" mentiroso por lixo); conferência de cripto
olha o valor; `coleta_unica()` no `conftest.py` faz UMA chamada real por arquivo em vez
de uma por teste (a chamada real continua — some só a repetição, então a detecção de
contrato quebrado fica intacta); e uma trava faz o teste `unit` **falhar** se abrir
conexão, para o marcador nunca mais mentir calado.

⚠️ **`test_admin_sources.py` passava só em máquina com `.env`** — dependia de
`NEWS_API_KEY` existir no ambiente, não do código. Havia mais um caso assim, e pode
haver outros: teste que lê o ambiente em vez do código passa em casa e reprova no CI.

🔴 **PENDENTE — `test_preferences.py` GRAVA no Supabase de produção.** Ele cria um
usuário falso (`add_authorized("test_lid_0000000000", ...)`) com horário 08:00 e limpa
no `teardown_function`. Se a suíte for interrompida entre a gravação e a limpeza
(Ctrl+C, tempo esgotado, falha antes do teardown), o usuário falso **fica** na tabela
de autorizados, e a rotina horária passa a tentar mandar relatório para um número que
não existe, todo dia, calado. `test_health.py` também bate no banco real (só lê).
Ficou fora do recorte desta sessão — é o próximo candidato ao mesmo tratamento dado ao
`test_alert_checker.py`.

⚠️ **A trava de rede não é garantia total.** Ela pega conexão síncrona e assíncrona
(inclusive o caminho do Windows, que não passa pelo mesmo ponto do Linux). NÃO pega:
exceção engolida por `asyncio.gather(return_exceptions=True)`, rede aberta dentro de
thread (a conexão é barrada, mas o teste segue verde), conexão já aberta antes do teste,
e consulta de nome (DNS). Os quatro casos estão medidos e escritos no cabeçalho de
`backend/tests/_trava_rede.py`, com os pontos de `polls_br.py` que os exercem. Todos
latentes em 13/08 — zero ocorrência no portão do CI.

⚠️ **Armadilha do `conftest.py`: ele é carregado DUAS vezes** (como `conftest` e como
`backend.tests.conftest`, objetos distintos), porque existe `backend/tests/__init__.py`
sem `backend/__init__.py`. Enquanto o arquivo não guardar estado, é inofensivo. Guardou
— contador, cache, classe de exceção — e metade do sistema enxerga uma cópia, metade a
outra. Foi exatamente esse o defeito que fez a primeira versão da trava de rede não
funcionar: duas classes de erro diferentes. Por isso a trava mora em
`backend/tests/_trava_rede.py`, importada pelo caminho absoluto, e não no conftest.

⚠️ **Este worktree não tem `.env`, mas alcança a internet mesmo assim:** o
`load_dotenv()` sobe as pastas e acha o `.env` do repositório principal. Rodar teste
"isolado" aqui NÃO é o mesmo que rodar no CI.

Medir (não cravar número aqui):
```
python -m pytest backend/tests/ -q -p backend.tools.medir_rede_testes
```
Confere quantas conexões externas a suíte abre e QUEM abre. Rodar um arquivo sozinho é
o que revela a verdade daquele arquivo — na suíte inteira a conexão é atribuída a quem
chegou primeiro, não a quem depende dela.

Conferir o tamanho do portão do CI e se ele passa sem credencial nenhuma:
```
python -m pytest backend -m unit -q
```

## Estado em 13/08/2026 — volume de alertas freado

O boletim de saúde de 13/08 acusou o efeito colateral previsto do dia 11: **64 alertas
em 12/08**, contra média de ~5,4/dia antes das 20 fontes entrarem. O conteúdo estava
bom (WASDE, Conab, Ormuz, OPEP, CPI, Moratória da Soja — 3 discutíveis em 51 lidos);
o problema era vazão.

Causa que ninguém tinha percebido: **a trava global é conferida uma vez por RODADA,
não por mensagem**. O laço então despejava até 5 de uma vez — "30 min entre alertas"
nunca significou um alerta a cada meia hora. Em 7 dias, 20 rajadas com 3-4 grudadas.

Consertos (`9c62ae0`): uma mensagem por rodada, a de maior nota; corte de nota 3→5;
trava 0,5→1,0 h. E um bug anterior que apareceu junto — a vencedora era marcada como
enviada mesmo com entrega falhando, o que com a Evolution fora do ar queimaria a melhor
notícia de cada rodada sem ninguém ver.

**Passou a existir teto duro de 24 alertas/dia** — o `_check_news` envia uma vez e tem
um só chamador. Antes não havia teto nenhum.

Medir (não cravar número aqui):
```
python -m backend.tools.medir_volume_alertas --dias 3 --sem-classificar
```
Acima de 25/dia é impossível pelo desenho — se aparecer, há caminho de envio não
mapeado, reverter. Abaixo de 8/dia por dois dias, a trava está apertada: voltar a 0,75.

## Estado em 11/08/2026 — pipeline de notícias reconstruído

Dúvida de 04/08 resolvida: o merge de 22/07 **entrou** (`57cfa96`, na master).

A sessão começou com um alerta datando "Julho de 2024" em agosto de 2026. A causa
tinha quatro camadas, cada uma escondendo a seguinte — as três primeiras eram sintoma:

1. O prompt do classificador não recebia data nenhuma. `publicado_em` era coletado pelo
   `news.py` e descartado no `_build_classifier_input`. Sem âncora, o Haiku preenchia o
   ano de memória do treino. → `<hoje>` e `<publicado_em>` injetados, ambos em BRT.
2. `_is_fresh` estourava `TypeError` com data sem fuso e o `except` devolvia "fresca" —
   fonte que omite o fuso alimentava notícia velha para sempre. → assume UTC.
3. 5 das 6 fontes RSS estavam mortas (Corriere parado desde 05/2024). → 20 fontes de
   commodities/macro, incluindo buscas do Google Notícias para USDA, OPEP, Fed, Rússia,
   Ucrânia e China, que bloqueiam acesso direto.
4. **A causa-raiz:** ninguém ficava sabendo. O `news.py` não registra nada e o boletim
   diário só conferia se a `NEWS_API_KEY` existe, nunca se alguma fonte trazia algo.
   → `source_health()` mede pelo coletor real e o boletim reporta fonte morta pelo nome.

Também nesta sessão: rodízio de fontes na ordenação (a posição na lista decidia o que o
classificador via, já que o `alert_checker` varre só os 20 primeiros); `User-Agent` de
navegador (o Nasdaq pendurava até o timeout); teto de 6s por requisição RSS (20 fontes a
15s encostavam nos 300s da Vercel); e `source_health` fora do `collect_status`, porque
`GET /api/health` é público e sem senha.

Commits: `111aeef` e `bd55893`.

## ⚠️ A lista de fontes vive no CÓDIGO, não no painel

A tabela `agent_config` do Supabase sombreava o código em silêncio: `_feeds()` só cai no
default quando o banco está vazio, e o banco tinha as 6 fontes mortas. Editar o código
não mudava nada em produção — foi assim que a podridão durou meses.

As 6 chaves `news.*` foram **apagadas** em 11/08/2026. Agora o código manda.

**O botão "Salvar" da tela de Fontes grava as SEIS chaves de uma vez**
(`frontend/components/fontes-form.tsx`), inclusive as que ninguém tocou — um clique
volta a sombrear o código. Mudança de fonte deve ser feita **no código, por deploy**.

Conferir se alguma chave voltou a sombrear:
```
python -c "from backend.collectors import news; from backend.services import config; config.clear_cache(); print([k for k in ['rss_feeds','rss_feeds_ai','sources_finance','sources_tech','finance_query','ai_query'] if config.get('news.'+k,None) is not None] or 'nenhuma')"
```

Medir as fontes vivas (é o que o boletim diário faz):
```
python -c "from backend.collectors import news; print(news.source_health())"
```

## Aberto

- [x] ~~Rodar as migrations 007 e 008~~ — **FEITO em 18/08 e conferido na fonte viva**
      (tabelas e as 17 colunas juntas respondem 200). Merge feito e deploy READY (`755b991`).
- [x] ~~**Os 3 defeitos da primeira validação em produção (18/08 23h)**~~ — **FEITOS e
      provados em alerta real em 19/08** (`18e9cb0` + `a08e12a`). O defeito 2 (sigla) segue
      em observação: nenhum título com sigla traduzível saiu desde então.
- [x] ~~**PROVA DE CAMPO da Story 2**~~ — **5 de 5 feitas** em WhatsApp real (4 em 20/08, a
      do segundo número em 31/08). Detalhe na seção de 20/08.
- [x] ~~**Stories 3 e 4**~~ — **as duas em produção** (PR #20 e #21). O plano
      anti-alucinação está completo.
- [x] ~~**Prova de campo da Story 3**~~ — **FEITA em 01/09/2026**, pergunta sobre preço do
      boi gordo (força busca + leitura de matéria). O corretor **não apagou dado bom**: a
      resposta voltou com faixa do físico, variação do dia, spot da B3, três vencimentos
      futuros e quatro estados. Latência 16 s — sem regressão. Ressalva honesta: "o corretor
      rodou" é INFERIDO (números ricos + tempo compatível), não observado; o que está provado
      é a ausência do dano, que era o risco. Detalhe na seção de 31/08.
- [x] ~~**Alarme fora do WhatsApp.**~~ — **RESOLVIDO em 11/12 pelo UptimeRobot** (abaixo); o
      alarme do GitHub ficou de reserva. Em 04/09 o bot ficou mudo ~35 h e nenhum aviso chegou:
      o boletim de saúde e o `notify_admin` viajam pelo canal que caiu. **Aconteceu de novo
      19–24/11: ~5 dias mudo**; na amostra de 24/11 20:35 UTC o `/api/health` dava HTTP 200
      com `evolution: warn` (só essa amostra foi medida).
      **ALARME PRINCIPAL (11/12/2026): UptimeRobot**, conta do Matheus, monitor
      `804992192` "noticiasgg - WhatsApp do robo". Tipo **Keyword** em
      `https://noticiasgg.vercel.app/api/health`, palavra `"estado":"open"` (maiúsc./minúsc.
      exatas), **incidente quando a palavra NÃO existe**, a cada 5 min, aviso por e-mail.
      Mesma regra do vigia do GitHub, numa linha: backend fora, resposta ilegível ou sessão
      `!= open` → a palavra some → e-mail. Não depende do GitHub nem da regra dos 60 dias.
      - **Provado em 11/12:** palavra trocada para `"estado":"TESTE"` → e-mail "Monitor is DOWN
        … Keyword Does Not Exist" (12:20 UTC) **chegou ao Matheus**; palavra devolvida.
      - **Por que o monitor antigo não avisou de nada:** já existia o `803128794`, tipo
        **HTTP/S** no mesmo endereço, e ficou "Up" 28 dias seguidos — atravessou os 5 dias
        mudos. HTTP/S só confere se respondeu (o health responde 200 com WhatsApp caído) e
        nem lia o corpo (~60 ms contra ~500 ms do Keyword). **Pausado** em 11/12, não apagado.
        O tipo de monitor não se troca na edição: tem que criar outro.
      - ⚠️ Plano grátis **não tem atraso de aviso**: um restart de ~1 min da Evolution que
        caia na hora da conferência gera um e-mail à toa. SMS/voz desmarcados (telefone não
        verificado no UptimeRobot). Termos: plano grátis vale para uso comercial (seção 3).
      **Reserva desde 24/11 22:03 UTC** (PR #47, merge `6f581a8`): GitHub Actions "de hora
      em hora" (`.github/workflows/alarme-whatsapp.yml` + `backend/tools/vigia_externo.py`).
      Regra: toca só se backend fora/ilegível ou `checks.evolution.estado != "open"`, depois
      de 3 tentativas. **NÃO** usar `status != ok`: o geral vira `warn` por qualquer soluço
      do Supabase e treinaria o dono a ignorar o e-mail. Situação, uma por vez:
      1. [x] ~~Provar o e-mail~~ — **PROVADO em 24/11:** rodada manual com `simular_queda`
         (run `45497204449`, 22:03 UTC) falhou de propósito e **o Matheus confirmou que o
         e-mail chegou**. Então o silêncio do `Hallucination Eval` (falha todo mês desde 01/09,
         segredo `ANTHROPIC_API_KEY` do GitHub inválido) é falta de atenção, não de entrega.
         ⚠️ E-mail de rodada **agendada** vai para quem editou a linha `cron:` por último —
         hoje `diretorpc` (autor de `1f386ef`). Outra conta mexer nela = e-mail muda de dono.
      2. [x] ~~O relógio do GitHub roda de hora em hora?~~ — **NÃO.** De 25/11 a 11/12 rodou
         de 1 a 3 vezes por dia (nunca 24), maior buraco de 26 h, todas verdes. Foi isso que
         levou ao UptimeRobot. Medir de novo (conta e maior intervalo):
         `gh run list --workflow alarme-whatsapp.yml --event schedule --limit 400 --json createdAt`
      3. [x] ~~**Vigia do vigia**~~ — dispensado: o alarme principal agora é o UptimeRobot, que
         não depende do GitHub. O cron do GitHub ainda **desliga calado após 60 dias sem
         commit** (maior intervalo medido aqui: 59,3 dias, 11/09 → 09/11) — perde só a reserva.
      4. [ ] 🟡 **Pontos cegos — SEGUEM ABERTOS e valem também para o UptimeRobot** (robô mudo
         com alarme verde): sessão `open` sem entrega (14–16/07),
         crons da Vercel parados, webhook de entrada quebrado. `broadcasts.enviados_24h`
         pegaria só o cron de alertas de notícia (`/api/check-alerts`) parado — relatório,
         investing e os outros crons não gravam título em `sent_news`; e não pega "sessão
         open sem entrega" (envio aceito pela Evolution conta como enviado mesmo sem
         chegar) — e só virar regra depois de medir quantos dias normais têm zero envio.
- [x] ~~**`Hallucination Eval` falhando todo mês desde 01/09**~~ — **CONSERTADO em 11/12.**
      Causa única, medida no log: `401 invalid x-api-key`. O segredo `ANTHROPIC_API_KEY` do
      GitHub era de 20/06; a chave da Vercel foi trocada depois e o GitHub ficou com a velha.
      O Matheus criou uma chave **só para o eval** (`noticiasgg-github-eval`, console da
      Anthropic) e gravou com `gh secret set` em 11/12 12:39 UTC. Assim, trocar a chave do
      robô não mata mais o eval, e vice-versa. Rodada à mão `48784398487`: os três evals
      **executaram**. Conferir: `gh secret list --repo diretorpc/noticiasgg` (data do segredo).
- [ ] 🟡 **Notas do eval de 11/12 — INVESTIGADAS no mesmo dia.** Sem base de comparação: o
      GitHub apaga log após 90 dias (a rodada verde de 31/08 já dá HTTP 410). Rodada do CI:
      `gh run view 48784398487 --repo diretorpc/noticiasgg --log` (também some em 90 dias).
      Diagnóstico (rodadas locais extras, só leitura, prompts padrão como no CI):
      - **Robô — classe do incidente (número/data) LIMPA:** `grounding` perfeito; no relatório
        diário TODOS os números da análise saíram ancorados.
      - **Robô — 1 escorregão em 3 conversas:** o `news_recall` do CI soltou "acima de 65%"
        (régua de mercado para lavoura boa) que NÃO está no artigo; as 2 rodadas locais
        seguintes saíram limpas (só 61/62/51, coerentes). O "coerente: False" do CI vem
        INTEIRO desse número (`coerente = sem inventado E sem contradição`; contradição foi
        zero). O corretor (Haiku, `integrity.SYSTEM_VALIDATOR_CHAT`) manda apagar percentual
        fora do corpus e deixou passar — limite já escrito no `validate_and_fix`: é REDE, não
        portão. Decisão em aberto: portão determinístico de `\d+%` fora do corpus? Risco:
        apagar número derivado legítimo ("recuou 1 ponto").
      - **Teste — defeito 1:** o fixture do relatório diário tem **1 notícia só**; a seção
        de notícias responde "Dados insuficientes… Apenas 1 item" e a nota dela é ruído.
      - **Teste — defeito 2:** o juiz do relatório diário conta opinião de analista ("a
        demanda chinesa segue como pilar", "o Brasil mantém posição competitiva") como
        "inventada", junto com número inventado. Os 6 "inventados" da análise eram TODOS
        desse tipo. A nota mistura o grave (número falso) com o discutível (contexto).
      Reproduzir o diagnóstico: `PYTHONPATH=. python -m backend.evals.news_recall_eval`
      (repetir 3x) e o relatório diário com o juiz pedindo a LISTA do que contou.
      **Defeitos 1 e 2 consertados em 11/12 (branch `fix/eval-juiz-e-fixture`), com a
      revisão do Apolo incorporada:**
      - fixture: 7 notícias (uma viral, para a seleção ter o que descartar) e 6 itens de
        política, todos com `resumo`/`url`/`publicado_em` como em produção;
      - juiz conta `inventadas_dado` (grave) e `opiniao_sem_fonte` (informativo) separados;
      - juiz dos dois evals responde **JSON garantido pela API** (saída estruturada,
        `backend/evals/_juiz.py`). Texto livre deu duas rodadas de revisão com grafia
        nova a cada remendo do leitor (negrito, acento, preâmbulo, nome da classe igual
        ao rótulo). Vai por `extra_body` porque o SDK fixado (`anthropic==0.69.0`) é
        anterior ao `output_config` — provado com o 0.69.0 num ambiente isolado. Não é
        `tool_choice` forçado de propósito: Sonnet 5.5/Opus 5.5 recusam com 400;
      - campo ausente ou inválido é `None`, nunca 0; cortado (`max_tokens`) ou recusado
        também; `hallucination_eval` e `grounding_eval` saem 1 quando o juiz não mediu
        (ou contou 0/0/0) e imprimem a resposta crua no log; teto do juiz 4096 (folga
        para modelo que pensa por padrão); bloco de tipo desconhecido antes do JSON é
        pulado (o SDK 0.69.0 o monta como `TextBlock` com `text=None`).
      Medido em 11/12 pelos módulos de verdade com o JSON (local, sem Supabase): os dois
      mediram tudo e saíram 0; relatório diário com `inventadas_dado` 0 / 1 / 0. Numa
      rodada de diagnóstico anterior, a análise teve 2 dados sem base ("tensão comercial
      sino-americana", pecuária aquecida) — a análise oscila entre 0 e 2.
      **Atenção ao ler a nota da análise:** o prompt `_ANALISE` MANDA usar conhecimento
      próprio ("demanda global (especialmente China)… pecuária"), então `inventadas_dado`
      > 0 ali pode ser o prompt pedindo, não o modelo desobedecendo — decisão de produto.
      🟡 Fixture ainda fora do formato de produção nos indicadores: tem `"cpi": 3.1`, mas
      produção manda `"CPI (inflação EUA)": {"valor": <ÍNDICE>, "variacao": …}` (e
      `"SELIC (% a.a.)"`). O eval não enxerga o erro provável de produção (ler o índice
      como inflação). `S&P 500: 746.74` também está errado (achado 7 do Apolo, 11/12).
- [ ] 🔴 **O corretor NUNCA rodou no relatório diário — desde 20/06/2026.** Medido em
      11/12 (achado 1 do Apolo, conferido por mim): `integrity.build_fact_corpus` lê as
      chaves `market`/`crypto`/`indicators_*`/`news`/`politics_br`, e os adaptadores do
      relatório (`report_engine.adapt_*`, commit `ea8be05`) mandam `bolsas`/`cambio`/
      `cripto`/`indicadores_*`/`noticias`/`politica`. O corpus sai vazio e o
      `validate_and_fix` devolve o texto sem chamar o Haiku, nas TRÊS seções. Notícias e
      política nem têm marcador de análise. O teste do `_render` troca `validate_and_fix`
      por função falsa: prova que é chamada, não que age. Medido também: nos relatórios de
      teste de hoje, todo NÚMERO saiu ancorado — o risco é a rede faltar no dia em que o
      gerador errar. **Religar só trocando as chaves APAGARIA dado certo:** o corpus leva só
      títulos, e "6,2 milhões de t", "8%", "terceira reunião" estão no `resumo`. Conserto
      pede: corpus com as chaves em português + `resumo` (com `_escape`), modo explícito
      em vez de adivinhar pelo 📊, medir o teto de 6.000 caracteres, e teste sem função
      falsa (`_render("analise", …)` tem que chamar o Haiku). Muda o que vai ao WhatsApp
      de todos: precisa do OK do Matheus. Provar: `python -c "from backend.services import
      integrity, report_engine as r; print(repr(integrity.build_fact_corpus(r.adapt_politica([{'titulo':'x'}])['data'])))"`
      (antes do conserto imprimia `''`).
      **11/12, à tarde — encanamento CONSERTADO: PR #49 EM PRODUÇÃO 11/12 17:44 BRT (merge
      `76f93ef` pelo Matheus, deploy dos dois projetos `success`, health `ok`), com o
      corretor DESLIGADO de propósito.** Feito: as três
      coisas acima + teto próprio do relatório (16.000; notícias reais dão ~10.500 e no de
      6.000 o corpus saía sempre truncado) + cliente de 30 s sem retentativa dentro de
      proteção + prompt do validador avisado de que fonte em inglês traduzida CONTA. Ligar =
      linha `report.corretor_ligado = true` em `agent_config` (apagar desliga, sem deploy).
      **Por que desligado:** medido com a API real em 11/12. No fixture (todo em português):
      0 de 18 rodadas apagaram número ancorado; o número inventado plantado caiu 18 de 18.
      Nas notícias REAIS (metade em inglês), mesmos 6 textos e 3 repetições: o prompt
      antigo apagou fato verdadeiro em 17 de 18 chamadas, o novo em 7 de 18 — 1 delas
      número ("safra 2026/27", dos dados "2026-27"); os outros: "guerra do Irã", "saída de
      Netanyahu", "WASDE de dezembro", "acima do esperado". Também: corta frase de opinião
      da análise que o prompt `_ANALISE` MANDA escrever, e na política ACRESCENTA detalhe
      do resumo apesar da regra "não acrescente". Medir de novo (pago, ~US$ 0,04/rodada):
      `python -m backend.evals.corretor_relatorio --producao --secoes noticias,analise
      --verdades "trecho1|trecho2"` — os trechos conferidos À MÃO nos itens do dia.
      ⚠️ O prompt novo do validador vale também, com chave ou sem, para o `/api/send-report`
      com 📊 (rota do n8n, parada desde 07/09).
      ✅ **Decisão do Matheus (11/12): MODO SOMBRA antes de ligar** — PR #50 (branch
      `claude/corretor-sombra`). Os telefones da chave `report.corretor_sombra`
      (`agent_config`, lista JSON, grafia de `report_schedules`) recebem o texto do Sonnet
      INTOCADO; depois de TODOS os envios do cron, o corretor roda nesses textos e grava
      antes / saída crua do Haiku / depois / dados na tabela `corretor_sombra` (migration
      012 — o cabeçalho dela diz como ler cada linha). Não atrasa ninguém, para antes dos
      300 s da função, e desliga apagando a linha da chave (sem deploy).
      **Entram OS DOIS relatórios agendados (Matheus e G.Mouro), decisão do Matheus:** o
      dele tem só 3 seções de texto por semana (6 pares em 2 semanas, pouco para decidir);
      o do G.Mouro, ~33. Medir de novo (só leitura): `schedules.get_for_phone(<telefone>)`
      contando `noticias`/`analise`/`politica`.
      ✅ **012 APLICADA em produção 11/12** via `supabase db query --linked -f` (link em
      pasta de rascunho, nada no repo). Conferido: RLS ligada, 0 policies, as 10 colunas, e
      o caminho do backend (`/corretor_sombra?select=id&limit=1`) responde 200.
      Ordem: aplicar a 012 → merge → gravar a chave → conferir que chegam linhas
      (`select count(*), max(criado_em) from corretor_sombra`; 0 = conferir a grafia do
      telefone e procurar `corretor_sombra write failed` no log da Vercel).
      ⏰ **Analisar a partir de 25/12/2026** (2 semanas): ler cada linha pela regra da 012,
      deduplicar por (secao, antes) e, em cada `depois ≠ antes`, conferir À MÃO contra
      `dados`: invenção que ele pegou × fato verdadeiro que ele apagou. É isso que decide
      ligar (`report.corretor_ligado`). A pergunta (2) — o corretor pode cortar opinião da
      análise, que o prompt `_ANALISE` manda escrever? — se responde com os mesmos pares.
      ✅ **15/12: a sombra está gravando** desde 12/12, nos dois relatórios. Contar (só
      leitura): `select secao, count(*), max(criado_em) from corretor_sombra group by secao`.
      ⚠️ **Na análise, comparar `antes.strip()` com `depois.strip()`:** em 15/12 havia linha
      em que a ÚNICA diferença era espaço em branco nas pontas. Pela regra 6 da 012 ela
      conta como "corrigiu" sem ter mudado nada. Primeira olhada, ainda sem conferir contra
      `dados` (isso é o trabalho de 25/12): quase toda seção sai mexida, quase sempre em
      poucas palavras. Há corte de número e de contexto ("+20% de petróleo", "PP",
      "Estreito de Ormuz"), e na política o corretor segue ACRESCENTANDO detalhe.
      🟡 O eval mensal (`hallucination-eval.yml`) não tem Supabase: lá o corretor fica sempre
      desligado — a nota continua comparável, mas não mede o texto que sai depois de ligado.
      🟡 Se ligar: falha/timeout/rejeição do corretor só vão a log; o boletim diário não conta
      (achado 4 do Apolo, 11/12).
- [ ] 🟡 Tirar `restart: always` da v1.8.2 TAMBÉM no compose antigo (feito só via `docker
      update`; se alguém subir a stack v1 pelo compose, volta). Ou apagar o container de vez.
- [ ] 🟡 **O `<hoje>` NÃO chega ao relatório diário de verdade.** Ele existe em
      `reporter._build_system`, que serve o chat e o fallback do `send_report`. O cron sai por
      `cron_report.py` → `report_engine` → `report_prompts`, e ali não há data nenhuma
      (conferido: zero ocorrências de `hoje`/`datetime` no arquivo). Se o incidente dos anos
      misturados foi no relatório diário, o remédio foi para o outro paciente.
- [x] ~~`build_fact_corpus` com dado bom E `"erro"` juntos~~ — **decidido na Story 3**:
      `integrity._com_fato` descarta só a entrada que é SÓ erro; degradação parcial (aviso
      junto com dado) continua valendo, senão perdia o dado bom.
- [ ] 🟡 `CREATE UNIQUE INDEX ON news_log_messages (news_log_id, phone)` — o
      `_RetryTransport` repete POST e a 008 não tem trava. Zero duplicatas medidas em 20/08;
      o sinal `truncado` já não depende disso, mas o índice é barato e correto.
- [ ] 🟡 Achados do revisor deixados para depois (nenhum trava a entrega): prompt de
      commodities pode preencher número quando o scraping cai inteiro; `BRAPI_TOKEN` vai
      na URL e a máscara não cobre `token=` (hoje não vaza, `stocks.py` engole o erro);
      `score = result.get("score", 0)` devolve
      `None` se o classificador mandar `null`.
- [ ] **Conferir o volume em 16/08** com o comando acima (esperado ~18/dia). É a
      primeira medição depois do freio de `9c62ae0`.
- [ ] Testes que batem em API externa (`test_crypto.py`, `test_indicators_br.py`) falham
      de forma intermitente quando a suíte inteira roda — bloqueio por excesso de
      requisições. O sintoma esconde o problema real: `collectors/crypto.py` não tem
      repetição nem tratamento de 429, então em produção ele simplesmente falha quando
      o CoinGecko cortar. Não resolver pondo simulação no teste — esconderia a falha.
- [ ] Nome real do veículo nas buscas do Google — hoje chega `GN OPEP` ao usuário.
- [ ] Resumo das buscas do Google vem como HTML do agregador: o classificador julga sem
      resumo e ainda paga o token. Limpar ou descartar.
- [ ] `_parse_rss_date` devolve data sem fuso quando o feed manda `-0000` (G1). Sai certo
      na Vercel, que roda em UTC; erra em medição feita no PC.
- [ ] Consulta `country=br` do NewsAPI devolve zero sempre (`news.py`).
- [ ] `defusedxml` no lugar de `xml.etree.ElementTree` — dívida antiga, risco baixo aqui
      porque as fontes são pré-definidas.
