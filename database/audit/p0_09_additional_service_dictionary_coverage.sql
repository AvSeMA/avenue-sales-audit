-- Read-only additional-service dictionary coverage.
-- Do not return or commit free-text customer notes or source entity IDs.
WITH dict AS (
 SELECT DISTINCT lower(btrim(v->>'value')) label
 FROM public.source_records s
 CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(s.raw_payload->'enums')='array' THEN s.raw_payload->'enums' ELSE '[]'::jsonb END) v
 WHERE s.section_id=13 AND s.record_kind='lead_custom_fields' AND s.raw_payload->>'id'='2302383'
 AND nullif(btrim(v->>'value'),'') IS NOT NULL
), extra AS (
 SELECT lower(btrim(v->>'value')) label, nullif(v->>'enum_id','') enum_id
 FROM public.source_records s
 CROSS JOIN LATERAL jsonb_path_query(s.raw_payload,'$.custom_fields_values[*] ? (@.field_id == 2302385).values[*]') v
 WHERE s.section_id=3 AND s.record_kind='leads' AND s.analysis_run_id IS NULL
)
SELECT (SELECT count(*) FROM dict) AS primary_dictionary_labels,
 count(*) AS additional_field_values,
 count(*) FILTER(WHERE nullif(e.label,'') IS NOT NULL) AS nonblank,
 count(DISTINCT nullif(e.label,'')) AS distinct_normalized_texts,
 count(e.enum_id) AS explicit_enum_ids,
 count(d.label) AS exact_primary_label_match,
 count(*) FILTER(WHERE d.label IS NULL) AS unmatched
FROM extra e LEFT JOIN dict d USING(label);
-- Even a matching primary-service label would be a candidate, not an approved extra classification.
