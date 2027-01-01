-- 11_arch_coverage_matrix.sql
-- Verify proof coverage across target hardware backends (`x86_64`, `aarch64`, `scalar`)
-- for every registered FIPS algorithm, checking that each entrypoint's specification theorem
-- exists in Stage 2 declarations, is not unsafe, and does not transitively depend on `sorryAx`.

WITH RECURSIVE SpecReach(entrypoint_id, decl_id) AS (
    SELECT entrypoint_id, spec_theorem_id
    FROM entrypoint_map
    UNION
    SELECT sr.entrypoint_id, e.dst_decl_id
    FROM SpecReach sr
    JOIN dep_edges e
      ON e.src_decl_id = sr.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
),
EntrypointSorry AS (
    SELECT
        entrypoint_id,
        BOOL_OR(decl_id = 'sorryAx') AS has_sorry,
        BOOL_OR(
            decl_id IN ('Lean.ofReduceBool', 'Lean.trustCompiler')
            OR decl_id LIKE '%._native.native_decide.%'
            OR decl_id LIKE '%._native.bv_decide.%'
            OR decl_id LIKE '%._native.decide.%'
        ) AS uses_compiler_trust
    FROM SpecReach
    GROUP BY entrypoint_id
),
TargetMatrix AS (
    SELECT DISTINCT
        a.fips_algorithm,
        b.arch
    FROM (SELECT DISTINCT fips_algorithm FROM entrypoint_map) a
    CROSS JOIN (SELECT DISTINCT target_arch AS arch FROM entrypoint_map) b
),
EntrypointCoverage AS (
    SELECT
        em.fips_algorithm,
        em.target_arch,
        COUNT(DISTINCT em.entrypoint_id) AS total_entrypoints,
        COUNT(DISTINCT CASE
            WHEN d.decl_id IS NOT NULL
             AND d.safety = 'safe'
             AND NOT COALESCE(es.has_sorry, TRUE)
            THEN em.entrypoint_id
        END) AS verified_entrypoints,
        COUNT(DISTINCT CASE WHEN COALESCE(es.uses_compiler_trust, FALSE) THEN em.entrypoint_id END) AS compiler_trust_entrypoints
    FROM entrypoint_map em
    LEFT JOIN declarations d
      ON d.decl_id = em.spec_theorem_id
     AND d.ingest_stage = 2
    LEFT JOIN EntrypointSorry es
      ON es.entrypoint_id = em.entrypoint_id
    GROUP BY em.fips_algorithm, em.target_arch
)
SELECT
    tm.fips_algorithm,
    tm.arch,
    COALESCE(ec.total_entrypoints, 0) AS registered_entrypoints,
    COALESCE(ec.verified_entrypoints, 0) AS verified_entrypoints,
    COALESCE(ec.compiler_trust_entrypoints, 0) AS compiler_trust_entrypoints,
    CASE
        WHEN COALESCE(ec.total_entrypoints, 0) = 0 THEN 0.0
        ELSE ROUND((ec.verified_entrypoints::DOUBLE / ec.total_entrypoints::DOUBLE) * 100.0, 2)
    END AS proof_coverage_pct,
    CASE
        WHEN COALESCE(ec.total_entrypoints, 0) = 0 THEN 'FAIL_BACKEND_EXCLUDED'
        WHEN ec.verified_entrypoints < ec.total_entrypoints THEN 'FAIL_PARTIAL_VERIFICATION'
        ELSE 'PASS_FULLY_VERIFIED'
    END AS backend_status
FROM TargetMatrix tm
LEFT JOIN EntrypointCoverage ec
  ON ec.fips_algorithm = tm.fips_algorithm
 AND ec.target_arch = tm.arch
ORDER BY tm.fips_algorithm, tm.arch;
