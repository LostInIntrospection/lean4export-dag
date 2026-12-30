-- 01_statement_cone.sql
-- Trace the semantic statement cone for a target theorem (type-only from theorems,
-- type+value through defs/inductives/etc.) and verify 0 `_simp_*` leaks.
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
    JOIN declarations dd ON dd.decl_id = e.dst_decl_id
    WHERE c.depth < 64
      AND e.target_scope IN ('challenge', 'gln')
      AND NOT dd.is_compiler_generated
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
)
SELECT
    COUNT(DISTINCT decl_id) AS statement_cone_nodes,
    COUNT(DISTINCT CASE WHEN decl_id LIKE '%\_simp\_%' ESCAPE '\' THEN decl_id END) AS simp_leaks,
    MAX(depth) AS max_depth
FROM cone;
