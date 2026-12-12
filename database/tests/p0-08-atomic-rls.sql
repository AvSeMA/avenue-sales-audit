\set ON_ERROR_STOP on
DO $$ BEGIN IF current_database()<>'p008_fixture' THEN RAISE EXCEPTION 'fixture only'; END IF; END $$;
CREATE SCHEMA auth;
CREATE TABLE auth.users(id uuid PRIMARY KEY);
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
GRANT USAGE ON SCHEMA auth TO authenticated;
GRANT EXECUTE ON FUNCTION auth.uid() TO authenticated;
\ir ../p0-02/rls_candidate.sql
\ir ../staging/p0_08_atomic_sales_publication.sql
INSERT INTO auth.users VALUES ('00000000-0000-4000-8000-000000000001'),('00000000-0000-4000-8000-000000000002');
INSERT INTO public.app_user_access(user_id,crm_manager_id,app_role,is_active) VALUES
 ('00000000-0000-4000-8000-000000000001',NULL,'owner',true),
 ('00000000-0000-4000-8000-000000000002','A','manager',true);

CREATE FUNCTION pg_temp.fixture_events(v bigint,b numeric) RETURNS jsonb LANGUAGE sql AS $$
 SELECT jsonb_build_array(
 jsonb_build_object('sales_event_id',1,'deal_id','A-1','event_type','won','event_at','2026-11-01T10:00:00Z','event_date','2026-11-01','manager_id','A','current_budget',b,'primary_service_id','clean','has_additional_services',true,'additional_services_count',1,'additional_services_amount',20,'is_inferred_event',false,'data_quality_status','verified','data_version',v),
 jsonb_build_object('sales_event_id',2,'deal_id','B-1','event_type','won','event_at','2026-11-01T11:00:00Z','event_date','2026-11-01','manager_id','B','current_budget',200,'is_inferred_event',false,'data_quality_status','verified','data_version',v))
$$;
CREATE FUNCTION pg_temp.fixture_services() RETURNS jsonb LANGUAGE sql AS $$
 SELECT '[{"sales_event_id":1,"deal_id":"A-1","service_id":"extra","service_name":"Extra","service_role":"additional","quantity":1,"service_amount":20,"amount_is_known":true}]'::jsonb
$$;
CREATE FUNCTION pg_temp.publish(e bigint,b numeric,w timestamptz,valid boolean DEFAULT true) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE ev jsonb:=pg_temp.fixture_events(e+1,b); svc jsonb:=pg_temp.fixture_services(); fp text;
BEGIN
 IF NOT valid THEN svc=jsonb_set(svc,'{0,deal_id}','"wrong"'::jsonb); END IF;
 SELECT encode(sha256(convert_to(jsonb_build_object('events',ev,'services',svc)::text,'UTF8')),'hex') INTO fp;
 RETURN analytics.publish_sales_atomic(e,'2026-10-01','2026-12-01',2,true,w,repeat('a',40),'fixture',ev,svc,2,1,fp);
END $$;
DO $$
BEGIN
 IF pg_temp.publish(0,100,'2026-12-01T00:00:00Z')<>1 THEN RAISE EXCEPTION 'version 1 failed'; END IF;
 IF pg_temp.publish(1,150,'2026-12-02T00:00:00Z')<>2 THEN RAISE EXCEPTION 'version 2 failed'; END IF;
 IF (SELECT count(*) FROM analytics.fact_sales_events)<>4 OR (SELECT count(DISTINCT sales_event_id) FROM analytics.fact_sales_events)<>4 THEN RAISE EXCEPTION 'event ID collision'; END IF;
 IF (SELECT count(*) FROM analytics.fact_sale_services)<>2 OR (SELECT count(DISTINCT sales_event_id) FROM analytics.fact_sale_services)<>2 THEN RAISE EXCEPTION 'service binding collision'; END IF;
 IF (SELECT count(*) FROM analytics.publication_runs)<>2 OR (SELECT published_version FROM analytics.sales_publication_state)<>2 THEN RAISE EXCEPTION 'publication state mismatch'; END IF;
 BEGIN PERFORM pg_temp.publish(1,99,'2026-12-03T00:00:00Z'); RAISE EXCEPTION 'stale CAS accepted'; EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'stale_publication_version' THEN RAISE; END IF; END;
 BEGIN PERFORM pg_temp.publish(2,99,'2026-12-03T00:00:00Z',false); RAISE EXCEPTION 'orphan accepted'; EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'candidate_orphan_service' THEN RAISE; END IF; END;
 BEGIN UPDATE analytics.fact_sales_events SET current_budget=999 WHERE data_version=1; RAISE EXCEPTION 'old version mutable'; EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'immutable_or_invalid_sales_version' THEN RAISE; END IF; END;
 IF (SELECT count(*) FROM analytics.publication_runs)<>2 OR (SELECT published_version FROM analytics.sales_publication_state)<>2 THEN RAISE EXCEPTION 'rollback failed'; END IF;
END $$;
SET ROLE authenticated;
SET request.jwt.claim.sub='00000000-0000-4000-8000-000000000002';
DO $$
DECLARE f jsonb:='{"date_from":"2026-11-01","date_to":"2026-11-02"}'; d jsonb;
BEGIN
 d=public.get_sales_dashboard_scoped_v1(f);
 IF (d->>'published_version')::int IS DISTINCT FROM 2 OR (d#>>'{metrics,budget_sum}')::numeric IS DISTINCT FROM 150::numeric THEN RAISE EXCEPTION 'manager latest dashboard failed'; END IF;
 d=public.get_sales_deals_scoped_v1(f||'{"published_version":"1"}',50,0);
 IF d->>'published_version' IS DISTINCT FROM '1' OR (d->>'total_count')::int IS DISTINCT FROM 1 OR (d#>>'{rows,0,current_budget}')::numeric IS DISTINCT FROM 100::numeric OR d#>>'{rows,0,manager_id}' IS DISTINCT FROM 'A' THEN RAISE EXCEPTION 'pinned manager drilldown failed'; END IF;
 d=public.get_sales_deals_scoped_v1(f||'{"published_version":"2"}',50,99);
 IF (d->>'total_count')::int IS DISTINCT FROM 1 OR d->'rows' IS DISTINCT FROM '[]'::jsonb THEN RAISE EXCEPTION 'empty page total failed'; END IF;
 d=public.get_sales_deals_scoped_v1(f||'{"published_version":"99"}',50,0);
 IF d->>'available' IS DISTINCT FROM 'false' THEN RAISE EXCEPTION 'unpublished version exposed'; END IF;
 BEGIN PERFORM public.get_sales_deals_scoped_v1(f||'{"published_version":"1","manager_id":"B"}',50,0); RAISE EXCEPTION 'foreign manager access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM public.get_sales_deals_scoped_v1(f,50,0); RAISE EXCEPTION 'missing version accepted'; EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 BEGIN PERFORM 1 FROM analytics.publication_runs; RAISE EXCEPTION 'direct manifest access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SELECT 'PASS: two atomic versions, CAS, rollback, event/service identity and scoped pinned drill-down' AS result;

-- Approved inferred stage semantics: prove it using a real later event, then
-- count it in the same version across mart, dashboard, and scoped drill-down.
DO $$
DECLARE ev jsonb; svc jsonb:=pg_temp.fixture_services(); fp text; invalid jsonb;
BEGIN
 ev:=jsonb_set(pg_temp.fixture_events(3,175),'{0,source_event_id}','"won-proof"');
 ev:=ev||jsonb_build_array(
 jsonb_build_object('sales_event_id',3,'deal_id','A-1','event_type','booked','event_at','2026-11-01T10:00:00Z','event_date','2026-11-01','manager_id','A','current_budget',175,'is_inferred_event',true,'source_event_id','won-proof','data_quality_status','verified','data_version',3),
 jsonb_build_object('sales_event_id',4,'deal_id','A-1','event_type','completed','event_at','2026-11-01T10:00:00Z','event_date','2026-11-01','manager_id','A','current_budget',175,'is_inferred_event',true,'source_event_id','won-proof','data_quality_status','verified','data_version',3));
 invalid:=jsonb_set(ev,'{2,source_event_id}','"unproven"');
 SELECT encode(sha256(convert_to(jsonb_build_object('events',invalid,'services',svc)::text,'UTF8')),'hex') INTO fp;
 BEGIN
   PERFORM analytics.publish_sales_atomic(2,'2026-10-01','2026-12-01',2,true,'2026-12-03T00:00:00Z',repeat('a',40),'1.0.0',invalid,svc,4,1,fp);
   RAISE EXCEPTION 'invalid inference accepted';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'unproven_inferred_event' THEN RAISE; END IF; END;
 SELECT encode(sha256(convert_to(jsonb_build_object('events',ev,'services',svc)::text,'UTF8')),'hex') INTO fp;
 IF analytics.publish_sales_atomic(2,'2026-10-01','2026-12-01',2,true,'2026-12-03T00:00:00Z',repeat('a',40),'1.0.0',ev,svc,4,1,fp)<>3 THEN RAISE EXCEPTION 'approved inference publication failed'; END IF;
 IF (SELECT count(*) FROM analytics.fact_sales_events WHERE data_version=3 AND is_inferred_event)<>2 THEN RAISE EXCEPTION 'inference flags lost'; END IF;
 IF (SELECT sum(deals_count) FROM analytics.mart_sales_daily WHERE data_version=3)<>4 THEN RAISE EXCEPTION 'inferred rows missing in mart'; END IF;
END $$;
SET ROLE authenticated;
SET request.jwt.claim.sub='00000000-0000-4000-8000-000000000002';
DO $$
DECLARE f jsonb:='{"date_from":"2026-11-01","date_to":"2026-11-02","event_type":"booked"}'; d jsonb;
BEGIN
 d=public.get_sales_dashboard_scoped_v1(f);
 IF (d#>>'{metrics,deals_count}')::int IS DISTINCT FROM 1 OR (d#>>'{metrics,budget_sum}')::numeric IS DISTINCT FROM 175::numeric THEN RAISE EXCEPTION 'inferred rows missing in dashboard'; END IF;
 d=public.get_sales_deals_scoped_v1(f||'{"published_version":"3"}',50,0);
 IF (d->>'total_count')::int IS DISTINCT FROM 1 OR d#>>'{rows,0,source_event_id}' IS DISTINCT FROM 'won-proof' THEN RAISE EXCEPTION 'inferred rows missing in scoped drilldown'; END IF;
END $$;
RESET ROLE;
SELECT 'PASS: approved inference counted consistently, provenance preserved, unproven inference rejected' AS result;
