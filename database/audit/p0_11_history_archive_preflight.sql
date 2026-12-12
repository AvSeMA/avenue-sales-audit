-- P0-11.1 read-only candidate inventory. No source payloads or customer IDs returned.
WITH ranked AS MATERIALIZED (
 SELECT v.version_id,v.record_id,v.version_no,s.section_id,s.update_policy,
 pg_column_size(v)::bigint row_bytes,
 row_number() OVER(PARTITION BY v.record_id ORDER BY v.version_no DESC) rn
 FROM public.source_record_versions v JOIN public.source_records s USING(record_id)
), classified AS (
 SELECT *, CASE WHEN update_policy='A1' AND section_id IN (8,17,18,19,26) AND rn>1
 THEN 'cold_candidate' ELSE 'hot' END AS tier FROM ranked
)
SELECT tier,count(*) versions,sum(row_bytes)::bigint row_bytes,
 count(*) FILTER(WHERE rn=1) latest_versions,
 count(*) FILTER(WHERE update_policy='A2') a2_versions,
 count(*) FILTER(WHERE section_id IN (1,2,3,11,12,13,14)) sales_related_versions
FROM classified GROUP BY tier ORDER BY tier;
-- Row-byte sum is a logical estimate, not guaranteed filesystem savings.
-- No deletion or modification; no production cutover authorization.
