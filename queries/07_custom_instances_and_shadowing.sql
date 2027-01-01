-- 07_custom_instances_and_shadowing.sql
-- Surface (A) non-library typeclass instances (`inst*`) reachable in statement cones and
-- (B) bare-name shadowing where a project/challenge declaration shares a leaf identifier
-- with a Mathlib or Lean core declaration present in the export.

WITH project_decls AS (
    SELECT DISTINCT d.decl_id, d.kind, d.wing_folder
    FROM declarations d
    JOIN dep_edges e
      ON (e.dst_decl_id = d.decl_id OR e.src_decl_id = d.decl_id)
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE d.ingest_stage = 2
      AND NOT d.is_compiler_generated
      AND (
          (e.dst_decl_id = d.decl_id AND e.target_scope IN ('challenge', 'project', 'gln'))
          OR d.wing_folder NOT IN ('Mathlib', 'Init', 'Std', 'Lean', 'Lake', 'Batteries')
      )
),
library_decls AS (
    SELECT DISTINCT e.dst_decl_id AS decl_id, d.kind
    FROM dep_edges e
    JOIN declarations d ON d.decl_id = e.dst_decl_id
    WHERE e.edge_source = 'stage2_kernel_ndjson'
      AND e.target_scope IN ('mathlib', 'lean_core')
      AND NOT d.is_compiler_generated
),
custom_instances AS (
    SELECT
        'CUSTOM_INSTANCE' AS check_type,
        decl_id AS project_decl,
        kind AS decl_kind,
        wing_folder AS reference_detail
    FROM project_decls
    WHERE split_part(decl_id, '.', -1) LIKE 'inst%'
),
shadowing AS (
    SELECT
        'BARE_NAME_SHADOW' AS check_type,
        p.decl_id AS project_decl,
        p.kind AS decl_kind,
        'Shadows library: ' || l.decl_id AS reference_detail
    FROM project_decls p
    JOIN library_decls l
      ON split_part(p.decl_id, '.', -1) = split_part(l.decl_id, '.', -1)
    WHERE p.decl_id != l.decl_id
      AND length(split_part(p.decl_id, '.', -1)) >= 4
)
SELECT * FROM custom_instances
UNION ALL
SELECT * FROM shadowing
ORDER BY check_type ASC, project_decl ASC;
