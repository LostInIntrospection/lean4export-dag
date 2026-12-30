-- 04_interface_callers.sql
-- Inspect direct Stage 2 callers and edge_role counts for key Challenge.lean interface predicates.

SELECT
    d.decl_id,
    d.kind,
    COUNT(DISTINCT e.src_decl_id) AS distinct_s2_callers,
    COUNT(DISTINCT CASE WHEN e.edge_role = 'type' THEN e.src_decl_id END) AS type_role_callers,
    COUNT(DISTINCT CASE WHEN e.edge_role = 'value' THEN e.src_decl_id END) AS value_role_callers
FROM declarations d
JOIN dep_edges e
  ON e.dst_decl_id = d.decl_id
 AND e.edge_source = 'stage2_kernel_ndjson'
WHERE d.decl_id IN (
    'ReciprocityAllWeights.EtaleCohomologyOfVarieties.IsVariety',
    'MainClauses.ArithmeticGeometry.Proper.IsSmoothProper',
    'LocalCorrespondence.IsLocalLanglandsData',
    'LocalLanglandsTheory.Datum.IsLanglands',
    'GaussianFoundations.Places.Smith',
    'AutomorphicRepresentation.Rep.Cuspidal'
)
GROUP BY d.decl_id, d.kind
ORDER BY distinct_s2_callers DESC;
