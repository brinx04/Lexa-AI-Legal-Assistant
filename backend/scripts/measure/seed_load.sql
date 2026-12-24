-- 2,000 people with 5 finished documents each; 20 segments and 15 findings a document.
CREATE TEMP TABLE d AS
  SELECT gen_random_uuid() AS id, gen_random_uuid() AS run, 'load' || p || '@lexa.invalid' AS who, n
  FROM generate_series(1, 2000) p, generate_series(1, 5) n;
INSERT INTO documents (id, filename, user_email, status, stage, created_at)
  SELECT id, 'Lease ' || n, who, 'COMPLETED', 'COMPLETED', now() FROM d;
INSERT INTO analysis_runs (id, document_id, status, pipeline_version, prompt_version, metrics, created_at)
  SELECT run, id, 'COMPLETED', 'm', 'm', '{}', now() FROM d;
INSERT INTO source_segments (id, document_id, ordinal, text, char_start, char_end)
  SELECT gen_random_uuid(), id, i, repeat('The tenant pays the rent on the first day. ', 8), 0, 344 FROM d, generate_series(0, 19) i;
INSERT INTO findings (id, run_id, document_id, ordinal, category, explicitness, title, plain_explanation, why_it_matters, attention, confidence)
  SELECT gen_random_uuid(), run, id, i, 'financial', 'stated', 'Rent is due monthly', repeat('x', 300), repeat('x', 200), 'review', 'high'
  FROM d, generate_series(0, 14) i;
INSERT INTO evidence (id, finding_id, segment_id, segment_ordinal, quote, verified)
  SELECT gen_random_uuid(), f.id, s.id, s.ordinal, 'The tenant pays the rent', true
  FROM findings f JOIN source_segments s ON s.document_id = f.document_id AND s.ordinal = f.ordinal;
ANALYZE;
SELECT json_agg(json_build_object('user', who, 'id', id)) FROM d;
