-- Migration 012: corretor_sombra
-- Modo sombra do corretor do relatório diário (11/12/2026). Para os telefones da
-- chave `report.corretor_sombra` em agent_config, o usuário recebe o texto do Sonnet
-- INTOCADO; depois que o cron terminou todos os envios, o corretor roda nesses textos
-- e cada seção vira uma linha aqui. Serve para medir, com relatório de verdade,
-- quanta invenção o corretor pega e quanto fato verdadeiro ele apaga, antes de
-- decidir ligá-lo para todos (`report.corretor_ligado`).
--
-- Colunas:
--   antes: o que foi ENVIADO. Se o envio de um usuário falha no meio, NENHUMA
--     seção dele entra naquela hora (perde amostra, não grava dado errado).
--   depois: o que iria ao WhatsApp se o corretor estivesse ligado.
--   saida_haiku: a resposta crua do Haiku. `depois` igual a `antes` sozinho não diz
--     o que aconteceu; leia cada linha nesta ordem:
--       1. erro preenchido                          → a chamada falhou;
--       2. stop_reason max_tokens ou refusal        → o Haiku parou no meio;
--       3. stop_reason NULL e erro NULL             → o Haiku nem foi chamado
--                                                     (corpus vazio);
--       4. saida_haiku NULL                         → respondeu sem texto;
--       5. saida_haiku IS DISTINCT FROM depois      → o piso de tamanho rejeitou;
--       6. senão: depois = antes → concordou; depois ≠ antes → corrigiu.
--   dados: o que o corretor viu (o `data` da seção); NULL quando não viraram JSON.
--     O corpus sai dele com
--     `integrity.build_fact_corpus(dados, teto_corpus=integrity._TETO_CORPUS_RELATORIO)`.
--
-- Pode haver linha duplicada: se o INSERT grava e a resposta estoura o timeout, o
-- `_RetryTransport` repete o POST (mesmo mecanismo da 011). Na análise, deduplicar
-- por (secao, antes).
-- Sem telefone de propósito: a tabela não precisa saber de quem é o relatório.
--
-- ORDEM: aplicar esta migration ANTES de gravar a chave `report.corretor_sombra`.
-- Com a chave e sem a tabela, cada seção gasta um Haiku e só loga
-- "corretor_sombra write failed". Aplicar via Supabase SQL Editor ou
-- `supabase db query --linked`. Fim do teste: apagar a linha da chave em
-- agent_config (sem deploy; para em até 60 s, o cache da config).

CREATE TABLE IF NOT EXISTS corretor_sombra (
    id          BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    secao       TEXT        NOT NULL,
    antes       TEXT        NOT NULL,
    saida_haiku TEXT,
    depois      TEXT        NOT NULL,
    stop_reason TEXT,
    erro        TEXT,
    haiku_seg   NUMERIC,
    dados       JSONB,
    criado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Sem policy: o backend usa service_role, que ignora RLS; anon e authenticated não
-- enxergam nada.
ALTER TABLE corretor_sombra ENABLE ROW LEVEL SECURITY;
