-- 03_mathlib_leaves.sql
-- Walk backward from a target theorem through custom/project definitions until hitting
-- Mathlib / Lean core leaves (strictly type-only from theorems on BOTH the walk and the
-- boundary join so proof-body leaves never leak into statement counts), and reproduce the
-- exact subject-bucket columns shown in docs/gln_all29_headlines.md.
-- Replace 'Results.ramanujan_selberg' with any declaration ID.

WITH RECURSIVE walk(decl_id, hop) AS (
    SELECT 'Results.ramanujan_selberg' AS decl_id, 0 AS hop
    UNION
    SELECT e.dst_decl_id, w.hop + 1
    FROM walk w
    JOIN declarations ds ON ds.decl_id = w.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE w.hop < 64
      AND e.target_scope IN ('challenge', 'project', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
),
boundary AS (
    SELECT DISTINCT e.dst_decl_id AS leaf_id, e.target_scope AS scope
    FROM walk w
    JOIN declarations ds ON ds.decl_id = w.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE e.target_scope IN ('mathlib', 'lean_core')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
),
bucketed AS (
    SELECT
        leaf_id,
        CASE
            WHEN leaf_id LIKE '%riemannZeta%' OR leaf_id LIKE '%LSeries%' OR leaf_id LIKE '%DirichletCharacter%' THEN 'NumberTheory.LSeries/Zeta'
            WHEN leaf_id LIKE 'NumberField.%' OR leaf_id LIKE 'IsDedekindDomain.%' OR leaf_id LIKE '%AdeleRing%' OR leaf_id LIKE '%HeightOneSpectrum%' OR leaf_id LIKE 'Ideal.%' THEN 'NumberField'
            WHEN leaf_id LIKE 'AlgebraicGeometry.%' OR leaf_id LIKE 'CategoryTheory.%' OR leaf_id LIKE '%Scheme%' THEN 'AlgebraicGeometry/Category'
            WHEN leaf_id LIKE 'MeasureTheory.%' OR leaf_id LIKE '%Measure%' THEN 'MeasureTheory'
            WHEN leaf_id LIKE 'Complex.%' OR leaf_id LIKE 'Real.%' OR leaf_id LIKE '%ContDiff%' OR leaf_id LIKE '%Continuous%' OR leaf_id LIKE '%Norm%' THEN 'Complex/Analysis'
            WHEN leaf_id LIKE 'Matrix.%' OR leaf_id LIKE 'LinearMap.%' OR leaf_id LIKE 'Module.%' OR leaf_id LIKE 'Submodule.%' OR leaf_id LIKE 'Polynomial.%' OR leaf_id LIKE 'RingHom.%' OR leaf_id LIKE 'MonoidHom.%' OR leaf_id LIKE 'AlgEquiv.%' THEN 'Algebra/LinearAlgebra'
            WHEN leaf_id LIKE 'TopologicalSpace%' OR leaf_id LIKE 'Filter.%' OR leaf_id LIKE '%IsOpen%' OR leaf_id LIKE '%Topology%' THEN 'Topology'
            ELSE 'Logic/Core/Order'
        END AS subject_bucket
    FROM boundary
)
SELECT
    subject_bucket,
    COUNT(*) AS leaf_count
FROM bucketed
GROUP BY subject_bucket
ORDER BY leaf_count DESC;
