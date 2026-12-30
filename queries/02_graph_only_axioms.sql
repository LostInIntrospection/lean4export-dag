-- 02_graph_only_axioms.sql
-- Verify the complete global set of exported axioms and unsafe/partial declarations
-- across all 2,375,809 Stage 2 declarations in Results-solution.ndjson.zst.

SELECT
    decl_id,
    kind
FROM declarations
WHERE ingest_stage = 2
  AND kind IN ('axiom', 'unsafe', 'partial')
ORDER BY kind, decl_id;
