-- Read-only evidence. No raw customer values or IDs in result.
-- Existing A2 rows remain immutable; missing typed values are recovered only
-- in a separate versioned analytical projection after validation.
WITH history AS (
 SELECT s.record_id,s.external_record_id,s.raw_payload,
        t.f_083_id_sobytiya_izmeneniya_sdelki typed_event_id,
        t.f_084_id_sdelki typed_deal_id,t.f_085_data_i_vremya_izmeneniya_at typed_event_at
 FROM public.source_records s
 JOIN public.src_04_amocrm_4_istoriya_izmeneniy_sdelok t USING(record_id)
 WHERE s.section_id=4 AND s.update_policy='A2' AND s.record_kind='events'
)
SELECT count(*) history_rows,
 count(*) FILTER(WHERE raw_payload->>'id'=external_record_id AND typed_event_id=external_record_id) exact_event_identity,
 count(*) FILTER(WHERE raw_payload->>'entity_type'='lead' AND coalesce(raw_payload->>'entity_id','')~'^[0-9]+$') raw_deal_identity,
 count(*) FILTER(WHERE coalesce(raw_payload->>'created_at','')~'^[0-9]+$') raw_event_time,
 count(*) FILTER(WHERE typed_deal_id IS NULL) missing_typed_deal,
 count(*) FILTER(WHERE typed_event_at IS NULL) missing_typed_time,
 count(*) FILTER(WHERE raw_payload->>'type'='lead_status_changed') raw_stage_events,
 count(*) FILTER(WHERE raw_payload->>'type'='entity_responsible_changed') raw_manager_events
FROM history;
