-- 01_statement_cone.sql
-- Trace the UNFILTERED semantic statement cone for a target theorem (type-only from theorems,
-- type+value through defs/inductives/etc.), counting `_simp_*` leaks BEFORE any compiler-generated
-- filtering so the check can genuinely detect leaks.
-- Replace 'Results.automorphic_to_galois' with any declaration ID.

WITH RECURSIVE cone(decl_id, depth) AS (
    SELECT 'Results.automorphic_to_galois' AS decl_id, 0 AS depth
    UNION
    SELECT e.dst_decl_id, c.depth + 1
    FROM cone c
    JOIN declarations ds ON ds.decl_id = c.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = c.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE c.depth < 64
      AND e.target_scope IN ('challenge', 'project', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
)
SELECT
    COUNT(DISTINCT c.decl_id) AS raw_statement_cone_nodes,
    COUNT(DISTINCT CASE WHEN NOT d.is_compiler_generated THEN c.decl_id END) AS non_compiler_cone_nodes,
    COUNT(DISTINCT CASE WHEN c.decl_id LIKE '%\_simp\_%' ESCAPE '\' THEN c.decl_id END) AS unfiltered_simp_leaks,
    MAX(c.depth) AS max_depth
FROM cone c
JOIN declarations d ON d.decl_id = c.decl_id;
