-- Read-only Radist / amoCRM identity coverage. No row-level identifiers or customer content returned.
WITH typed AS MATERIALIZED (
 SELECT f_001_id_soobshcheniya_radist id FROM public.src_17_radist_1_dannye_soobshcheniya_radist
), raw AS MATERIALIZED (
 SELECT external_id id,raw,mapped FROM radist_raw.records WHERE entity_type='messages'
), matched AS (
 SELECT t.id,r.id raw_id FROM typed t LEFT JOIN raw r ON r.id=t.id
)
SELECT count(*) typed_rows,count(raw_id) exact_raw_matches,
 count(*) FILTER(WHERE raw_id IS NULL) missing_raw,
 (SELECT count(*) FROM raw WHERE nullif(mapped->>'amocrm_message_id','') IS NOT NULL) raw_amo_message_links,
 (SELECT count(*) FROM raw WHERE raw->>'message_id'=id AND nullif(raw->>'created_at','') IS NOT NULL) verified_raw_identity_time
FROM matched;
-- The mapper intentionally stores the exact instant rather than both date representations.
SELECT f_006_id_kanala_radist channel,count(*) messages,
 count(*) FILTER(WHERE f_009_data_otpravki_at IS NOT NULL) with_timestamp,
 count(*) FILTER(WHERE nullif(btrim(f_003_id_soobshcheniya_amocrm),'') IS NOT NULL) with_amo_message_id
FROM public.src_17_radist_1_dannye_soobshcheniya_radist GROUP BY 1 ORDER BY 1;
-- Never infer CRM identity from the messenger ID or phone alone.
