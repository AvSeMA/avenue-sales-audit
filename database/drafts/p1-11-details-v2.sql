-- CANDIDATE ONLY; no production execution or grants.
BEGIN;
CREATE FUNCTION analytics.get_sales_deals_v2(p_filters jsonb,p_data_version bigint DEFAULT NULL,p_limit integer DEFAULT 50,p_offset integer DEFAULT 0)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path TO pg_catalog,analytics AS $$
WITH state AS (SELECT published_version,status,history_start,history_end FROM analytics.sales_publication_state WHERE state_id=1),
f AS (SELECT (p_filters->>'date_from')::date lo,(p_filters->>'date_to')::date hi,coalesce(p_filters->>'event_type','won') event_type,coalesce(p_filters->>'additional_service_id',p_filters->>'addon_service_id') addon),
gate AS (SELECT st.published_version,CASE
 WHEN st.published_version IS NULL OR st.published_version<=0 OR st.status IS NULL OR st.status NOT IN ('ready','published_with_gaps') OR st.history_start IS NULL OR st.history_end IS NULL THEN 'unavailable'
 WHEN (p_data_version IS NOT NULL AND p_data_version<>st.published_version) OR (coalesce(p_offset,0)>0 AND p_data_version IS NULL) THEN 'version_conflict'
 WHEN f.lo IS NULL OR f.hi IS NULL OR f.lo>f.hi THEN 'invalid_period'
 WHEN st.history_start>f.lo OR st.history_end<f.hi THEN 'unavailable' ELSE 'ready' END status FROM f LEFT JOIN state st ON true),
matched AS MATERIALIZED (
 SELECT e.sales_event_id,e.deal_id,e.deal_name,e.event_at,e.event_date,e.manager_id,e.manager_name,e.current_budget,e.primary_service_id,e.primary_service_name,e.current_stage_id,e.current_stage_name,e.source_event_id,e.deal_url
 FROM analytics.fact_sales_events e CROSS JOIN f CROSS JOIN gate g
 WHERE g.status='ready' AND e.data_version=g.published_version AND e.data_quality_status='verified' AND NOT e.is_inferred_event
 AND e.event_date>=f.lo AND e.event_date<f.hi+1 AND e.event_type=f.event_type
 AND (p_filters->>'manager_id' IS NULL OR e.manager_id=p_filters->>'manager_id')
 AND (p_filters->>'primary_service_id' IS NULL OR e.primary_service_id=p_filters->>'primary_service_id')
 AND (p_filters->>'service_direction_id' IS NULL OR e.service_direction_id=p_filters->>'service_direction_id')
 AND (p_filters->>'premises_type_id' IS NULL OR e.premises_type_id=p_filters->>'premises_type_id')
 AND (p_filters->>'source_id' IS NULL OR e.source_id=p_filters->>'source_id')
 AND (p_filters->>'sales_direction' IS NULL OR e.sales_direction=p_filters->>'sales_direction')
 AND (f.addon IS NULL OR EXISTS (SELECT 1 FROM analytics.fact_sale_services s WHERE s.sales_event_id=e.sales_event_id AND s.service_role='additional' AND s.service_id=f.addon))),
page AS (SELECT * FROM matched ORDER BY event_at DESC NULLS LAST,sales_event_id DESC LIMIT least(100,greatest(1,coalesce(p_limit,50))) OFFSET greatest(0,coalesce(p_offset,0))),
projected AS (SELECT e.sales_event_id::text sales_event_id,e.deal_id,e.deal_name,e.event_date,e.manager_id,e.manager_name,e.current_budget,e.primary_service_id,e.primary_service_name,
 ARRAY(SELECT coalesce(s.service_name,s.service_id) FROM analytics.fact_sale_services s WHERE s.sales_event_id=e.sales_event_id AND s.service_role='additional' ORDER BY s.service_id) additional_service_names,
 e.current_stage_id,e.current_stage_name,e.source_event_id,coalesce(e.deal_url,'https://avenue1.amocrm.ru/leads/detail/'||e.deal_id) deal_url,e.event_at FROM page e)
SELECT jsonb_build_object('status',g.status,'data_version',g.published_version::text,'total_count',CASE WHEN g.status='ready' THEN (SELECT count(*) FROM matched) END,
'rows',coalesce((SELECT jsonb_agg(to_jsonb(p)-'event_at' ORDER BY p.event_at DESC NULLS LAST,p.sales_event_id::bigint DESC) FROM projected p),'[]'::jsonb)) FROM gate g;
$$;
REVOKE ALL ON FUNCTION analytics.get_sales_deals_v2(jsonb,bigint,integer,integer) FROM PUBLIC,anon,authenticated,service_role;
COMMIT;
