-- Read-only preflight for legacy typed rows. Never reconstruct raw API payloads.
-- Four A1 sections have source identities proven by their existing typed keys.
-- Section 13 requires external reconciliation: entity type cannot be inferred.
WITH identities AS (
 SELECT 1 section_id,'contacts'::text record_kind,record_id,f_001_id_kontakta_amocrm::text record_key FROM public.src_01_amocrm_1_kontakty_vsya_klientskaya_baza
 UNION ALL SELECT 2,'leads',record_id,f_022_id_sdelki::text FROM public.src_02_amocrm_2_sdelki
 UNION ALL SELECT 17,'radist_message',record_id,f_001_id_soobshcheniya_radist::text FROM public.src_17_radist_1_dannye_soobshcheniya_radist
 UNION ALL SELECT 19,'radist_author',record_id,f_047_id_avtora_soobshcheniya_radist::text FROM public.src_19_radist_3_dannye_menedzhera
), checked AS (
 SELECT i.*,count(*) OVER(PARTITION BY section_id,record_kind,record_key) key_count,
 count(*) OVER(PARTITION BY record_id) id_count
 FROM identities i
), candidate AS (
 SELECT c.*,r.registry_id,
 CASE WHEN c.record_key IS NULL OR btrim(c.record_key)='' THEN 'missing_key'
      WHEN c.key_count<>1 OR c.id_count<>1 THEN 'duplicate_identity'
      WHEN c.record_id<=0 THEN 'invalid_record_id'
      WHEN r.registry_id IS NULL THEN 'missing_registry'
      WHEN EXISTS(SELECT 1 FROM public.source_records p WHERE p.section_id=c.section_id AND p.record_kind=c.record_kind AND p.record_key=c.record_key AND p.analysis_run_id IS NULL) THEN 'key_already_exists'
      WHEN c.record_id>=(SELECT last_value FROM public.source_records_record_id_seq) THEN 'sequence_collision_risk'
      ELSE 'eligible_metadata_only' END status
 FROM checked c
 LEFT JOIN public.record_identity_fields r ON r.section_id=c.section_id
 WHERE NOT EXISTS(SELECT 1 FROM public.source_records p WHERE p.record_id=c.record_id)
)
SELECT section_id,status,count(*) AS records FROM candidate GROUP BY 1,2
UNION ALL
SELECT 13,'unresolved_dictionary_entity',count(*) FROM public.src_13_amocrm_13_spravochnik_polzovatelskih_poley t WHERE NOT EXISTS(SELECT 1 FROM public.source_records p WHERE p.record_id=t.record_id)
ORDER BY 1,2;
