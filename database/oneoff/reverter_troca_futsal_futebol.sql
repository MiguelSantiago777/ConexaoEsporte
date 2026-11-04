-- =====================================================================
-- Reverte a troca de modalidade feita pelo "Editar turma" (Futsal ->
-- Futebol de Campo): devolve as turmas, o interesse dos beneficiários e
-- as inscrições pendentes da lista de espera para a modalidade antiga.
--
-- COMO USAR (no servidor):
--   1) Rode só o PASSO 1 (diagnóstico) e confira os nomes exatos das
--      modalidades e as datas de criação. Ajuste as duas linhas \set
--      abaixo se os nomes forem diferentes.
--   2) Rode o arquivo inteiro. Ele termina em ROLLBACK, ou seja, NÃO grava
--      nada: só mostra como ficaria.
--   3) Se o resultado estiver certo, troque o ROLLBACK do final por COMMIT
--      e rode de novo.
--
--   psql -h localhost -U conexao_esporte_app -d conexao_esporte \
--        -f database/oneoff/reverter_troca_futsal_futebol.sql
--
-- ATENÇÃO: o script move TODAS as turmas da modalidade nova pra antiga.
-- Isso só está certo se a modalidade nova (Futebol de Campo) passou a ser
-- usada por causa da troca. Se já existiam turmas de Futebol de Campo de
-- verdade antes, NÃO rode: me mande a saída do PASSO 1.
-- =====================================================================

\set antiga 'Futsal'
\set nova   'Futebol de Campo'

-- ---------------------------------------------------------------------
-- PASSO 1 — diagnóstico (só leitura)
-- ---------------------------------------------------------------------
\echo '== Modalidades parecidas com futsal/futebol =='
SELECT id, nome, criado_em FROM modalidades
WHERE nome ILIKE '%futsal%' OR nome ILIKE '%futebol%'
ORDER BY criado_em;

\echo '== Turmas por polo e modalidade (antes) =='
SELECT p.nome AS polo, m.nome AS modalidade, t.id AS turma_id, t.dias_semana,
       t.horario_inicio, t.horario_fim, t.criado_em
FROM turmas t
JOIN polos p ON p.id = t.polo_id
JOIN modalidades m ON m.id = t.modalidade_id
WHERE m.nome IN (:'antiga', :'nova')
ORDER BY p.nome, m.nome, t.horario_inicio;

-- ---------------------------------------------------------------------
-- PASSO 2 — reversão (em transação)
-- ---------------------------------------------------------------------
BEGIN;

CREATE TEMP TABLE _ids ON COMMIT DROP AS
SELECT (SELECT id FROM modalidades WHERE nome = :'antiga') AS antiga_id,
       (SELECT id FROM modalidades WHERE nome = :'nova')   AS nova_id;

-- Para tudo se algum dos nomes não existir.
DO $$
BEGIN
  IF (SELECT antiga_id IS NULL OR nova_id IS NULL FROM _ids) THEN
    RAISE EXCEPTION 'Modalidade não encontrada: confira os nomes nas linhas \set do topo.';
  END IF;
END $$;

\echo '== Turmas devolvidas para a modalidade antiga =='
UPDATE turmas SET modalidade_id = (SELECT antiga_id FROM _ids)
WHERE modalidade_id = (SELECT nova_id FROM _ids)
RETURNING id;

\echo '== Inscrições pendentes da lista de espera devolvidas =='
UPDATE inscricoes_lista_espera SET modalidade_id = (SELECT antiga_id FROM _ids)
WHERE beneficiario_id IS NULL
  AND modalidade_id = (SELECT nova_id FROM _ids)
RETURNING id, nome_completo;

\echo '== Interesses dos beneficiários devolvidos =='
INSERT INTO beneficiario_interesses (beneficiario_id, modalidade_id)
SELECT bi.beneficiario_id, (SELECT antiga_id FROM _ids)
FROM beneficiario_interesses bi
WHERE bi.modalidade_id = (SELECT nova_id FROM _ids)
ON CONFLICT (beneficiario_id, modalidade_id) DO NOTHING;

DELETE FROM beneficiario_interesses
WHERE modalidade_id = (SELECT nova_id FROM _ids)
RETURNING beneficiario_id;

\echo '== Turmas por polo e modalidade (depois) =='
SELECT p.nome AS polo, m.nome AS modalidade, count(*) AS turmas
FROM turmas t
JOIN polos p ON p.id = t.polo_id
JOIN modalidades m ON m.id = t.modalidade_id
WHERE m.nome IN (:'antiga', :'nova')
GROUP BY p.nome, m.nome
ORDER BY p.nome, m.nome;

-- Troque por COMMIT depois de conferir a saída acima.
ROLLBACK;
