-- P0-08 staging proposal, NOT a production migration. Requires P0-04/07/11.
-- Apply only to isolated PostgreSQL with baseline schema and approved roles.
begin;
-- Do not silently adopt legacy published data without a manifest.
do $$ begin
  if not exists (select 1 from analytics.sales_publication_state where state_id=1 and published_version=0)
     or exists (select 1 from analytics.fact_sales_events)
     or exists (select 1 from analytics.fact_sale_services)
     or exists (select 1 from analytics.mart_sales_daily) then
    raise exception 'P0-08 requires explicit legacy version migration';
  end if;
end $$;
create table analytics.publication_runs (
 version bigint primary key check(version>0),
 expected_version bigint not null check(expected_version>=0 and version=expected_version+1),
 code_sha text not null check(code_sha ~ '^[0-9a-f]{40}$'),
 calculation_version text not null check(length(calculation_version)>0),
 watermark timestamptz not null,
 fingerprint text not null check(fingerprint ~ '^[0-9a-f]{64}$'),
 status text not null check(status in ('published')),
 reason text,
 history_start date not null,
 history_end date not null check(history_end>=history_start),
 source_event_count bigint not null check(source_event_count>0),
 event_count bigint not null check(event_count>=0),
 service_count bigint not null check(service_count>=0),
 mart_count bigint not null check(mart_count>=0),
 started_at timestamptz not null,
 published_at timestamptz not null
);
alter table analytics.publication_runs enable row level security;
revoke all on analytics.publication_runs from public, anon, authenticated, service_role;
-- Existing server-side reader only; P0-03 must replace this legacy reader role before release.
grant select on analytics.publication_runs to avenue_dashboard;
create policy dashboard_publication_versions on analytics.publication_runs for select to avenue_dashboard using (version <= (select published_version from analytics.sales_publication_state where state_id=1));
alter table analytics.fact_sales_events drop constraint fact_sales_events_deal_id_event_type_key;
alter table analytics.fact_sales_events add unique(data_version, deal_id, event_type);
alter table analytics.mart_sales_daily drop constraint mart_sales_daily_report_date_manager_id_event_type_primary__key;
alter table analytics.mart_sales_daily add unique nulls not distinct(data_version, report_date, manager_id, event_type, primary_service_id, source_id, sales_direction);
-- Services inherit immutable version through globally unique event ID and existing composite FK.
-- Legacy clients must not write or change state directly after cutover.
revoke insert, update, delete, truncate on analytics.fact_sales_events, analytics.fact_sale_services,
 analytics.mart_sales_daily, analytics.sales_publication_state from service_role, anon, authenticated, public;

create function analytics.guard_sales_version() returns trigger
language plpgsql security invoker set search_path=pg_catalog,analytics as $$
declare v bigint; old_v bigint; new_v bigint;
begin
 select published_version into strict v from analytics.sales_publication_state where state_id=1 for update;
 if tg_table_name='fact_sale_services' then
   if tg_op<>'INSERT' then select data_version into strict old_v from analytics.fact_sales_events where sales_event_id=old.sales_event_id; end if;
   if tg_op<>'DELETE' then select data_version into strict new_v from analytics.fact_sales_events where sales_event_id=new.sales_event_id; end if;
 else
   if tg_op<>'INSERT' then old_v:=old.data_version; end if;
   if tg_op<>'DELETE' then new_v:=new.data_version; end if;
 end if;
 if (old_v is not null and old_v<=v) or (new_v is not null and new_v<>v+1) then
   raise exception 'immutable_or_invalid_sales_version';
 end if;
 if tg_op='DELETE' then return old; end if;
 return new;
end $$;
revoke all on function analytics.guard_sales_version() from public,anon,authenticated,service_role;
create trigger guard_sales_event_version before insert or update or delete on analytics.fact_sales_events for each row execute function analytics.guard_sales_version();
create trigger guard_sales_service_version before insert or update or delete on analytics.fact_sale_services for each row execute function analytics.guard_sales_version();
create trigger guard_sales_mart_version before insert or update or delete on analytics.mart_sales_daily for each row execute function analytics.guard_sales_version();

CREATE OR REPLACE FUNCTION analytics.build_sales_daily_candidate(p_date_from date, p_date_to date, p_version bigint)
 RETURNS bigint
 LANGUAGE plpgsql
 SET search_path TO 'pg_catalog', 'analytics'
AS $function$
declare
  refreshed_rows bigint;
begin
  if p_date_from is null or p_date_to is null or p_date_from > p_date_to then
    raise exception 'Invalid sales refresh date range';
  end if;

  delete from analytics.mart_sales_daily
   where data_version=p_version and report_date between p_date_from and p_date_to;

  insert into analytics.mart_sales_daily (
    report_date, manager_id, event_type, primary_service_id, source_id, sales_direction,
    deals_count, budget_sum, known_budget_count, deals_with_addons, deals_with_known_services,
    addons_count, addons_amount_sum, known_addons_amount_count, budget_with_addons,
    known_budget_with_addons_count, budget_without_addons, known_budget_without_addons_count,
    area_sum, known_area_count, comparable_area_sum, comparable_budget_sum, data_version, updated_at
  )
  select e.event_date, e.manager_id, e.event_type, e.primary_service_id, e.source_id, e.sales_direction,
         count(*)::bigint, sum(e.current_budget), count(e.current_budget)::bigint,
         count(*) filter (where e.has_additional_services is true)::bigint,
         count(*) filter (where e.has_additional_services is not null)::bigint,
         sum(e.additional_services_count)::bigint, sum(e.additional_services_amount),
         count(e.additional_services_amount)::bigint,
         sum(e.current_budget) filter (where e.has_additional_services is true),
         count(e.current_budget) filter (where e.has_additional_services is true)::bigint,
         sum(e.current_budget) filter (where e.has_additional_services is false),
         count(e.current_budget) filter (where e.has_additional_services is false)::bigint,
         sum(e.area_m2), count(e.area_m2)::bigint,
         sum(e.area_m2) filter (where e.area_m2 > 0 and e.current_budget is not null and e.primary_service_id is not null),
         sum(e.current_budget) filter (where e.area_m2 > 0 and e.current_budget is not null and e.primary_service_id is not null),
         p_version, now()
  from analytics.fact_sales_events e
  where e.data_version=p_version and e.event_date between p_date_from and p_date_to and e.data_quality_status='verified'
  group by e.event_date, e.manager_id, e.event_type, e.primary_service_id, e.source_id, e.sales_direction;

  get diagnostics refreshed_rows = row_count;
  return refreshed_rows;
end;
$function$;
revoke all on function analytics.build_sales_daily_candidate(date,date,bigint) from public,anon,authenticated,service_role;

create function analytics.publish_sales_atomic(
 p_expected_version bigint, p_history_start date, p_history_end date,
 p_source_event_count bigint, p_history_complete boolean, p_watermark timestamptz,
 p_code_sha text, p_calculation_version text, p_events jsonb, p_services jsonb,
 p_expected_event_count bigint, p_expected_service_count bigint, p_expected_fingerprint text
) returns bigint language plpgsql security invoker set search_path=pg_catalog,analytics as $$
declare v bigint; n bigint; ec bigint; sc bigint; mc bigint; fp text; started timestamptz:=clock_timestamp();
begin
 select published_version into strict v from analytics.sales_publication_state where state_id=1 for update;
 if p_expected_version is distinct from v then raise exception 'stale_publication_version'; end if;
 if p_history_complete is distinct from true or p_source_event_count is null or p_source_event_count<=0
    or p_history_start is null or p_history_end is null or p_history_start>p_history_end then
   raise exception 'blocked_missing_history';
 end if;
 if p_watermark is null or exists(select 1 from analytics.publication_runs where watermark>=p_watermark) then
   raise exception 'stale_watermark';
 end if;
 if jsonb_typeof(p_events) is distinct from 'array' or jsonb_typeof(p_services) is distinct from 'array' then
   raise exception 'invalid_candidate_payload';
 end if;
 n:=v+1;
 if exists(select 1 from analytics.fact_sales_events where data_version=n) or
    exists(select 1 from analytics.mart_sales_daily where data_version=n) then
   raise exception 'candidate_already_exists';
 end if;
 -- Fingerprint contract: PostgreSQL canonical jsonb text, sorted by natural keys.
 select encode(sha256(convert_to(jsonb_build_object(
   'events',coalesce((select jsonb_agg(x order by (x->>'sales_event_id')::bigint) from jsonb_array_elements(p_events) x),'[]'::jsonb),
   'services',coalesce((select jsonb_agg(x order by (x->>'sales_event_id')::bigint,x->>'service_id',x->>'service_role') from jsonb_array_elements(p_services) x),'[]'::jsonb)
 )::text,'UTF8')),'hex') into fp;
 if fp is distinct from p_expected_fingerprint then raise exception 'candidate_fingerprint_mismatch'; end if;
 if exists(select 1 from jsonb_array_elements(p_events) x where
    (x->>'data_version')::bigint is distinct from n or
    x->>'data_quality_status' is distinct from 'verified' or
    (x->>'event_date')::date not between p_history_start and p_history_end) then
   raise exception 'invalid_candidate_events';
 end if;
 -- Inferred booking/completion must point to a later-stage fact at the same
 -- timestamp and owner. No inferred cancellation, loss or success is allowed.
 if exists(select 1 from jsonb_array_elements(p_events) i
   where (i->>'is_inferred_event')::boolean is true and (
     i->>'event_type' not in ('booked','completed')
     or nullif(i->>'source_event_id','') is null
     or not exists(select 1 from jsonb_array_elements(p_events) e
       where e->>'deal_id'=i->>'deal_id'
         and (e->>'event_at')::timestamptz=(i->>'event_at')::timestamptz
         and e->>'manager_id' is not distinct from i->>'manager_id'
         and e->>'source_event_id'=i->>'source_event_id'
         and (e->>'is_inferred_event')::boolean is false
         and (e->>'event_type'='won' or (i->>'event_type'='booked' and e->>'event_type'='completed'))
     ))) then raise exception 'unproven_inferred_event'; end if;
 -- Incoming sales_event_id is a candidate-local positive key, never a database ID.
 if exists(select 1 from jsonb_array_elements(p_events) x
           where (x->>'sales_event_id')::bigint is null or (x->>'sales_event_id')::bigint<=0)
    or exists(select 1 from jsonb_array_elements(p_events) x
              group by (x->>'sales_event_id')::bigint having count(*)>1) then
   raise exception 'invalid_candidate_event_key';
 end if;
 if exists(select 1 from jsonb_array_elements(p_services) s
   where not exists(select 1 from jsonb_array_elements(p_events) e
     where (e->>'sales_event_id')::bigint=(s->>'sales_event_id')::bigint
       and e->>'deal_id'=s->>'deal_id')) then
   raise exception 'candidate_orphan_service';
 end if;
 -- Omit the GENERATED ALWAYS identity column; PostgreSQL allocates a fresh ID.
 insert into analytics.fact_sales_events (deal_id,client_id,event_type,event_at,event_date,manager_id,manager_name,current_budget,primary_service_id,primary_service_name,service_direction_id,service_direction_name,premises_type_id,premises_type_name,area_m2,source_id,source_name,sales_direction,has_additional_services,additional_services_count,additional_services_amount,is_inferred_event,source_event_id,deal_name,current_stage_id,current_stage_name,deal_url,data_quality_status,data_version,updated_at)
 select e.deal_id,e.client_id,e.event_type,e.event_at,e.event_date,e.manager_id,e.manager_name,e.current_budget,e.primary_service_id,e.primary_service_name,e.service_direction_id,e.service_direction_name,e.premises_type_id,e.premises_type_name,e.area_m2,e.source_id,e.source_name,e.sales_direction,e.has_additional_services,e.additional_services_count,e.additional_services_amount,e.is_inferred_event,e.source_event_id,e.deal_name,e.current_stage_id,e.current_stage_name,e.deal_url,e.data_quality_status,e.data_version,clock_timestamp()
 from jsonb_array_elements(p_events) x
 cross join lateral jsonb_populate_record(null::analytics.fact_sales_events,x) e;
 get diagnostics ec=row_count;
 -- Resolve candidate key -> natural event key -> persisted ID in version n only.
 insert into analytics.fact_sale_services
   (sales_event_id,deal_id,service_id,service_name,service_role,quantity,service_amount,amount_is_known)
 select persisted.sales_event_id,svc.deal_id,svc.service_id,svc.service_name,
        svc.service_role,svc.quantity,svc.service_amount,svc.amount_is_known
 from jsonb_array_elements(p_services) x
 cross join lateral jsonb_populate_record(null::analytics.fact_sale_services,x) svc
 join jsonb_array_elements(p_events) local_event
   on (local_event->>'sales_event_id')::bigint=svc.sales_event_id
   and local_event->>'deal_id'=svc.deal_id
 join analytics.fact_sales_events persisted
   on persisted.data_version=n
   and persisted.deal_id=svc.deal_id
   and persisted.event_type=local_event->>'event_type';
 get diagnostics sc=row_count;
 if ec is distinct from p_expected_event_count or sc is distinct from p_expected_service_count then
   raise exception 'candidate_count_mismatch';
 end if;
 mc:=analytics.build_sales_daily_candidate(p_history_start,p_history_end,n);
 if (select coalesce(sum(deals_count),0) from analytics.mart_sales_daily where data_version=n)
    <> (select count(*) from analytics.fact_sales_events where data_version=n and data_quality_status='verified') then
   raise exception 'candidate_mart_count_mismatch';
 end if;
 insert into analytics.publication_runs values(n,v,p_code_sha,p_calculation_version,p_watermark,fp,
   'published',null,p_history_start,p_history_end,p_source_event_count,ec,sc,mc,started,clock_timestamp());
 update analytics.sales_publication_state set published_version=n,status='ready',history_start=p_history_start,
   history_end=p_history_end,source_event_count=p_source_event_count,last_successful_refresh_at=clock_timestamp(),updated_at=clock_timestamp()
 where state_id=1 and published_version=v;
 if not found then raise exception 'stale_publication_version'; end if;
 return n;
end $$;
revoke all on function analytics.publish_sales_atomic(bigint,date,date,bigint,boolean,timestamptz,text,text,jsonb,jsonb,bigint,bigint,text) from public,anon,authenticated,service_role;
-- Writer role grants intentionally deferred to P0-04 approved role.
create or replace function analytics.publish_sales_v1(p_history_start date,p_history_end date,p_source_event_count bigint,p_has_history_gaps boolean default false)
returns bigint language plpgsql set search_path=pg_catalog,analytics as $$ begin raise exception 'legacy_publication_disabled'; end $$;
create or replace function analytics.refresh_sales_daily(p_date_from date,p_date_to date)
returns bigint language plpgsql set search_path=pg_catalog,analytics as $$ begin raise exception 'legacy_refresh_disabled'; end $$;
CREATE OR REPLACE FUNCTION analytics.get_sales_dashboard_v1(p_filters jsonb)
 RETURNS jsonb
 LANGUAGE sql
 STABLE
 SET search_path TO 'pg_catalog', 'analytics'
AS $function$
with state as (
  select status, published_version, history_start, history_end, source_event_count,
         last_successful_refresh_at
  from analytics.sales_publication_state where state_id = 1
), version_events as (
  select e.* from analytics.fact_sales_events e cross join state st
  where st.status='ready' and st.published_version>0 and e.data_version=st.published_version
), version_services as (
  select s.* from analytics.fact_sale_services s join version_events e using(sales_event_id)
), filter_values as (
  select (p_filters->>'date_from')::date as date_from,
         (p_filters->>'date_to')::date as date_to,
         coalesce(p_filters->>'event_type', 'won') as event_type,
         p_filters->>'manager_id' as manager_id,
         p_filters->>'primary_service_id' as primary_service_id,
         p_filters->>'additional_service_id' as additional_service_id,
         p_filters->>'service_direction_id' as service_direction_id,
         p_filters->>'premises_type_id' as premises_type_id,
         p_filters->>'source_id' as source_id,
         p_filters->>'sales_direction' as sales_direction
), current_rows as (
  select e.* from version_events e cross join filter_values f
  where e.data_quality_status = 'verified'
    and e.event_type = f.event_type
    and e.event_date between f.date_from and f.date_to
    and (f.manager_id is null or e.manager_id = f.manager_id)
    and (f.primary_service_id is null or e.primary_service_id = f.primary_service_id)
    and (f.service_direction_id is null or e.service_direction_id = f.service_direction_id)
    and (f.premises_type_id is null or e.premises_type_id = f.premises_type_id)
    and (f.source_id is null or e.source_id = f.source_id)
    and (f.sales_direction is null or e.sales_direction = f.sales_direction)
    and (f.additional_service_id is null or exists (
      select 1 from version_services s
      where s.sales_event_id = e.sales_event_id and s.service_role = 'additional'
        and s.service_id = f.additional_service_id
    ))
), days as (
  select (date_to - date_from + 1)::integer day_count,
         (date_from - (date_to - date_from + 1))::date previous_from,
         (date_from - 1)::date previous_to
  from filter_values
), previous_rows as (
  select e.* from version_events e cross join filter_values f cross join days d
  where e.data_quality_status = 'verified'
    and e.event_type = f.event_type
    and e.event_date between d.previous_from and d.previous_to
    and (f.manager_id is null or e.manager_id = f.manager_id)
    and (f.primary_service_id is null or e.primary_service_id = f.primary_service_id)
    and (f.service_direction_id is null or e.service_direction_id = f.service_direction_id)
    and (f.premises_type_id is null or e.premises_type_id = f.premises_type_id)
    and (f.source_id is null or e.source_id = f.source_id)
    and (f.sales_direction is null or e.sales_direction = f.sales_direction)
    and (f.additional_service_id is null or exists (
      select 1 from version_services s
      where s.sales_event_id = e.sales_event_id and s.service_role = 'additional'
        and s.service_id = f.additional_service_id
    ))
), current_metrics as (
  select count(*)::bigint as deals_count,
         sum(current_budget) as budget_sum,
         count(current_budget)::bigint as known_budget_count,
         avg(current_budget) as average_check,
         count(*) filter (where has_additional_services is true)::bigint as deals_with_addons,
         count(*) filter (where has_additional_services is not null)::bigint as deals_with_known_services,
         sum(additional_services_count)::bigint as addons_count,
         sum(additional_services_amount) as addons_amount_sum,
         count(additional_services_amount)::bigint as known_addons_amount_count,
         sum(current_budget) filter (where has_additional_services is true) as budget_with_addons,
         count(current_budget) filter (where has_additional_services is true)::bigint as known_budget_with_addons_count,
         sum(current_budget) filter (where has_additional_services is false) as budget_without_addons,
         count(current_budget) filter (where has_additional_services is false)::bigint as known_budget_without_addons_count,
         sum(area_m2) as area_sum,
         count(area_m2)::bigint as known_area_count,
         sum(area_m2) filter (where area_m2 > 0 and current_budget is not null and primary_service_id is not null) as comparable_area_sum,
         sum(current_budget) filter (where area_m2 > 0 and current_budget is not null and primary_service_id is not null) as comparable_budget_sum
  from current_rows
), previous_metrics as (
  select count(*)::bigint as deals_count,
         sum(current_budget) as budget_sum,
         count(current_budget)::bigint as known_budget_count,
         avg(current_budget) as average_check
  from previous_rows
), event_rollup as (
  select e.event_type,
         count(*)::bigint deals_count,
         sum(current_budget) budget_sum,
         count(current_budget)::bigint known_budget_count
  from version_events e cross join filter_values f
  where e.data_quality_status = 'verified'
    and e.event_date between f.date_from and f.date_to
    and (f.event_type is null or e.event_type = f.event_type)
    and (f.manager_id is null or e.manager_id = f.manager_id)
    and (f.primary_service_id is null or e.primary_service_id = f.primary_service_id)
    and (f.service_direction_id is null or e.service_direction_id = f.service_direction_id)
    and (f.premises_type_id is null or e.premises_type_id = f.premises_type_id)
    and (f.source_id is null or e.source_id = f.source_id)
    and (f.sales_direction is null or e.sales_direction = f.sales_direction)
    and (f.additional_service_id is null or exists (
      select 1 from version_services s where s.sales_event_id=e.sales_event_id
        and s.service_role='additional' and s.service_id=f.additional_service_id
    ))
  group by e.event_type
), daily_rollup as (
  select event_date, count(*)::bigint deals_count, sum(current_budget) budget_sum
  from current_rows group by event_date order by event_date
), service_rollup as (
  select s.service_id, max(s.service_name) service_name, count(distinct e.deal_id)::bigint deals_count,
         sum(e.current_budget) budget_sum, count(e.current_budget)::bigint known_budget_count
  from current_rows e join version_services s
    on s.sales_event_id=e.sales_event_id and s.service_role='primary'
  group by s.service_id
), addon_rollup as (
  select s.service_id, max(s.service_name) service_name, count(distinct e.deal_id)::bigint deals_count,
         sum(s.quantity) quantity_sum
  from current_rows e join version_services s
    on s.sales_event_id=e.sales_event_id and s.service_role='additional'
  group by s.service_id
), manager_rollup as (
  select manager_id, max(manager_name) manager_name, count(*)::bigint deals_count,
         sum(current_budget) budget_sum, count(current_budget)::bigint known_budget_count,
         count(*) filter (where has_additional_services is true)::bigint deals_with_addons,
         count(*) filter (where has_additional_services is not null)::bigint deals_with_known_services
  from current_rows group by manager_id
), assembled as (
  select jsonb_build_object(
    'status', st.status,
    'published_version', st.published_version,
    'last_successful_refresh_at', st.last_successful_refresh_at,
    'history_start', st.history_start,
    'history_end', st.history_end,
    'source_event_count', st.source_event_count,
    'filters', jsonb_build_object('date_from', f.date_from, 'date_to', f.date_to,
      'event_type', f.event_type, 'previous_from', d.previous_from, 'previous_to', d.previous_to),
    'metrics_available', st.status in ('ready','published_with_gaps') and st.history_start <= f.date_from and st.history_end >= f.date_to,
    'comparison_available', st.status in ('ready','published_with_gaps') and st.history_start <= d.previous_from and st.history_end >= d.previous_to,
    'metrics', case when st.status not in ('ready','published_with_gaps') or st.history_start > f.date_from or st.history_end < f.date_to then null else jsonb_build_object(
      'deals_count', cm.deals_count,
      'budget_sum', cm.budget_sum,
      'known_budget_count', cm.known_budget_count,
      'average_check', cm.average_check,
      'deals_with_addons', cm.deals_with_addons,
      'deals_with_known_services', cm.deals_with_known_services,
      'addons_count', cm.addons_count,
      'addons_amount_sum', case when cm.deals_with_addons > 0 and cm.known_addons_amount_count = cm.deals_with_addons then cm.addons_amount_sum end,
      'addons_amount_available', cm.deals_with_addons > 0 and cm.known_addons_amount_count = cm.deals_with_addons,
      'addons_revenue_share_pct', case when cm.deals_with_addons > 0 and cm.known_addons_amount_count = cm.deals_with_addons then (cm.addons_amount_sum / nullif(cm.budget_sum,0)) * 100 end,
      'share_deals_with_addons', cm.deals_with_addons::numeric / nullif(cm.deals_with_known_services,0),
      'average_check_with_addons', cm.budget_with_addons / nullif(cm.known_budget_with_addons_count,0),
      'average_check_without_addons', cm.budget_without_addons / nullif(cm.known_budget_without_addons_count,0),
      'average_check_delta', cm.budget_with_addons / nullif(cm.known_budget_with_addons_count,0)
        - cm.budget_without_addons / nullif(cm.known_budget_without_addons_count,0),
      'area_sum', cm.area_sum,
      'average_area', cm.area_sum / nullif(cm.known_area_count,0),
      'price_per_m2', case when f.primary_service_id is not null then cm.comparable_budget_sum / nullif(cm.comparable_area_sum,0) end,
      'average_daily_sales', cm.budget_sum / nullif(d.day_count,0),
      'previous_deals_count', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then pm.deals_count end,
      'previous_budget_sum', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then pm.budget_sum end,
      'previous_average_check', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then pm.average_check end,
      'change_budget', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then cm.budget_sum - pm.budget_sum end,
      'change_budget_pct', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then (cm.budget_sum / nullif(pm.budget_sum,0) - 1) * 100 end,
      'change_average_check_pct', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then (cm.average_check / nullif(pm.average_check,0) - 1) * 100 end,
      'change_deals_count_pct', case when st.history_start <= d.previous_from and st.history_end >= d.previous_to then (cm.deals_count::numeric / nullif(pm.deals_count,0) - 1) * 100 end
    ) end,
    'events', coalesce((select jsonb_agg(to_jsonb(er) order by er.event_type) from event_rollup er),'[]'::jsonb),
    'daily', coalesce((select jsonb_agg(to_jsonb(dr) order by dr.event_date) from daily_rollup dr),'[]'::jsonb),
    'services', coalesce((select jsonb_agg(to_jsonb(sr) order by sr.service_id) from service_rollup sr),'[]'::jsonb),
    'additional_services', coalesce((select jsonb_agg(to_jsonb(ar) order by ar.service_id) from addon_rollup ar),'[]'::jsonb),
    'managers', coalesce((select jsonb_agg(to_jsonb(mr) order by mr.manager_name nulls last, mr.manager_id) from manager_rollup mr),'[]'::jsonb),
    'filter_options', jsonb_build_object(
      'managers', coalesce((select jsonb_agg(jsonb_build_object('id', x.manager_id, 'label', coalesce(x.manager_name,x.manager_id)) order by x.manager_name nulls last, x.manager_id) from (select distinct manager_id, manager_name from version_events where data_quality_status='verified' and manager_id is not null) x),'[]'::jsonb),
      'primary_services', coalesce((select jsonb_agg(jsonb_build_object('id', x.primary_service_id, 'label', coalesce(x.primary_service_name,x.primary_service_id)) order by x.primary_service_name nulls last, x.primary_service_id) from (select distinct primary_service_id, primary_service_name from version_events where data_quality_status='verified' and primary_service_id is not null) x),'[]'::jsonb),
      'additional_services', coalesce((select jsonb_agg(jsonb_build_object('id', x.service_id, 'label', coalesce(x.service_name,x.service_id)) order by x.service_name nulls last, x.service_id) from (select distinct service_id, service_name from version_services where service_role='additional') x),'[]'::jsonb),
      'service_directions', coalesce((select jsonb_agg(jsonb_build_object('id', x.service_direction_id, 'label', coalesce(x.service_direction_name,x.service_direction_id)) order by x.service_direction_name nulls last, x.service_direction_id) from (select distinct service_direction_id, service_direction_name from version_events where data_quality_status='verified' and service_direction_id is not null) x),'[]'::jsonb),
      'premises_types', coalesce((select jsonb_agg(jsonb_build_object('id', x.premises_type_id, 'label', coalesce(x.premises_type_name,x.premises_type_id)) order by x.premises_type_name nulls last, x.premises_type_id) from (select distinct premises_type_id, premises_type_name from version_events where data_quality_status='verified' and premises_type_id is not null) x),'[]'::jsonb),
      'sources', coalesce((select jsonb_agg(jsonb_build_object('id', x.source_id, 'label', coalesce(x.source_name,x.source_id)) order by x.source_name nulls last, x.source_id) from (select distinct source_id, source_name from version_events where data_quality_status='verified' and source_id is not null) x),'[]'::jsonb),
      'sales_directions', '[{"id":"inbound","label":"Входящая"},{"id":"outbound","label":"Исходящая"},{"id":"unknown","label":"Не определено"}]'::jsonb,
      'event_types', '[{"id":"created","label":"Новая сделка"},{"id":"booked","label":"Записан на уборку"},{"id":"completed","label":"Уборка состоялась"},{"id":"won","label":"Успешно реализовано"},{"id":"lost","label":"Проигранная сделка"},{"id":"cancelled","label":"Отменённая уборка"}]'::jsonb
    )
  ) payload
  from state st cross join filter_values f cross join days d
  cross join current_metrics cm cross join previous_metrics pm
)
select payload from assembled;
$function$;
CREATE OR REPLACE FUNCTION analytics.get_sales_deals_v1(p_filters jsonb, p_limit integer DEFAULT 50, p_offset integer DEFAULT 0)
 RETURNS TABLE(total_count bigint, deal_id text, deal_name text, event_at timestamp with time zone, event_date date, manager_id text, manager_name text, current_budget numeric, primary_service_id text, primary_service_name text, additional_service_names text[], current_stage_id text, current_stage_name text, source_event_id text, deal_url text)
 LANGUAGE plpgsql
 STABLE
 SET search_path TO 'pg_catalog', 'analytics'
AS $function$
#variable_conflict use_column
declare
  v bigint;
begin
  if coalesce(p_filters->>'published_version','') !~ '^[1-9][0-9]{0,17}$' then
    raise exception 'publication_version_required';
  end if;
  v := (p_filters->>'published_version')::bigint;
  if not exists (select 1 from analytics.publication_runs r
    where r.version=v and r.status='published'
    and r.history_start <= (p_filters->>'date_from')::date
    and r.history_end >= (p_filters->>'date_to')::date) then
    raise exception 'publication_unavailable';
  end if;
  return query
  with version_events as (
    select e.* from analytics.fact_sales_events e where e.data_version=v
  ), version_services as (
    select s.* from analytics.fact_sale_services s join version_events e using(sales_event_id)
  )
  select count(*) over (), e.deal_id, e.deal_name, e.event_at, e.event_date, e.manager_id, e.manager_name,
         e.current_budget, e.primary_service_id, e.primary_service_name,
         array(select coalesce(s.service_name,s.service_id) from version_services s
               where s.sales_event_id=e.sales_event_id and s.service_role='additional' order by s.service_id),
         e.current_stage_id, e.current_stage_name, e.source_event_id,
         coalesce(e.deal_url, 'https://avenue1.amocrm.ru/leads/detail/' || e.deal_id)
  from version_events e
  where e.data_quality_status='verified'
    and e.event_date between (p_filters->>'date_from')::date and (p_filters->>'date_to')::date
    and e.event_type=coalesce(p_filters->>'event_type','won')
    and (p_filters->>'manager_id' is null or e.manager_id=p_filters->>'manager_id')
    and (p_filters->>'primary_service_id' is null or e.primary_service_id=p_filters->>'primary_service_id')
    and (p_filters->>'service_direction_id' is null or e.service_direction_id=p_filters->>'service_direction_id')
    and (p_filters->>'premises_type_id' is null or e.premises_type_id=p_filters->>'premises_type_id')
    and (p_filters->>'source_id' is null or e.source_id=p_filters->>'source_id')
    and (p_filters->>'sales_direction' is null or e.sales_direction=p_filters->>'sales_direction')
    and (p_filters->>'additional_service_id' is null or exists (
      select 1 from version_services s where s.sales_event_id=e.sales_event_id
       and s.service_role='additional' and s.service_id=p_filters->>'additional_service_id'
    ))
  order by e.event_at desc, e.deal_id
  limit least(greatest(p_limit,1),100) offset greatest(p_offset,0);
end;
$function$;

-- Preserve P0-02 user JWT boundary and restrict prior versions by existing manager RLS.
GRANT CREATE ON SCHEMA avenue_private TO avenue_dashboard;
SET LOCAL ROLE avenue_dashboard;
CREATE OR REPLACE FUNCTION avenue_private.authorized_sales_filters(p_filters jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path=pg_catalog AS $fn$
DECLARE mapping record; k text; v jsonb; date_from date; date_to date;
BEGIN
 IF auth.uid() IS NULL THEN RAISE EXCEPTION 'authentication required' USING ERRCODE='42501'; END IF;
 SELECT a.app_role,a.crm_manager_id INTO mapping FROM public.app_user_access a
 WHERE a.user_id=auth.uid() AND a.is_active;
 IF NOT FOUND OR mapping.app_role NOT IN ('owner','sales_head','manager') THEN
   RAISE EXCEPTION 'sales access denied' USING ERRCODE='42501';
 END IF;
 IF jsonb_typeof(p_filters) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'invalid filters' USING ERRCODE='22023'; END IF;
 FOR k,v IN SELECT key,value FROM jsonb_each(p_filters) LOOP
   IF k NOT IN ('date_from','date_to','event_type','manager_id','primary_service_id','additional_service_id','service_direction_id','premises_type_id','source_id','sales_direction','published_version')
      OR jsonb_typeof(v) IS DISTINCT FROM 'string' OR length(v#>>'{}')>128 OR (v#>>'{}')~'[[:cntrl:]]' THEN
      RAISE EXCEPTION 'invalid filters' USING ERRCODE='22023';
   END IF;
 END LOOP;
 IF coalesce(p_filters->>'date_from','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' OR coalesce(p_filters->>'date_to','') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN
   RAISE EXCEPTION 'invalid dates' USING ERRCODE='22023';
 END IF;
 BEGIN
   date_from=(p_filters->>'date_from')::date; date_to=(p_filters->>'date_to')::date;
 EXCEPTION WHEN datetime_field_overflow OR invalid_datetime_format THEN
   RAISE EXCEPTION 'invalid dates' USING ERRCODE='22023';
 END;
 IF date_from>date_to OR to_char(date_from,'YYYY-MM-DD')<>p_filters->>'date_from' OR to_char(date_to,'YYYY-MM-DD')<>p_filters->>'date_to' THEN
   RAISE EXCEPTION 'invalid dates' USING ERRCODE='22023';
 END IF;
 IF coalesce(p_filters->>'event_type','won') NOT IN ('created','booked','completed','won','lost','cancelled') THEN
   RAISE EXCEPTION 'invalid event type' USING ERRCODE='22023';
 END IF;
 IF p_filters ? 'published_version' AND coalesce(p_filters->>'published_version','') !~ '^[1-9][0-9]{0,17}$' THEN RAISE EXCEPTION 'invalid version' USING ERRCODE='22023'; END IF;
 IF mapping.app_role='manager' THEN
   IF nullif(p_filters->>'manager_id','') IS NOT NULL AND p_filters->>'manager_id'<>mapping.crm_manager_id THEN
     RAISE EXCEPTION 'manager scope denied' USING ERRCODE='42501';
   END IF;
   p_filters=jsonb_set(p_filters,'{manager_id}',to_jsonb(mapping.crm_manager_id),true);
 END IF;
 RETURN p_filters;
END $fn$;
CREATE OR REPLACE FUNCTION avenue_private.sales_dashboard(p_filters jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fn$
DECLARE checked jsonb; result jsonb; scoped_role text;
BEGIN
 checked=avenue_private.authorized_sales_filters(p_filters);
 IF checked ? 'published_version' THEN RAISE EXCEPTION 'dashboard uses current version' USING ERRCODE='22023'; END IF;
 SELECT app_role INTO scoped_role FROM public.app_user_access WHERE user_id=auth.uid();
 result=analytics.get_sales_dashboard_v1(checked);
 IF scoped_role='manager' AND result IS NOT NULL THEN
   result=jsonb_set(result,'{source_event_count}','null'::jsonb,true);
 END IF;
 RETURN result;
END $fn$;
CREATE OR REPLACE FUNCTION avenue_private.sales_deals(p_filters jsonb,p_limit integer,p_offset integer)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fn$
DECLARE checked jsonb; result jsonb; total bigint; publication record; v bigint;
BEGIN
 checked=avenue_private.authorized_sales_filters(p_filters);
 IF p_limit IS NULL OR p_limit<1 OR p_limit>100 OR p_offset IS NULL OR p_offset<0 THEN
   RAISE EXCEPTION 'invalid pagination' USING ERRCODE='22023';
 END IF;
 IF NOT checked ? 'published_version' THEN RAISE EXCEPTION 'publication_version_required' USING ERRCODE='22023'; END IF;
 v=(checked->>'published_version')::bigint;
 SELECT r.status,r.version,r.history_start,r.history_end INTO publication FROM analytics.publication_runs r WHERE r.version=v;
 IF NOT FOUND OR publication.status<>'published' OR publication.history_start>(checked->>'date_from')::date OR publication.history_end<(checked->>'date_to')::date THEN
   RETURN jsonb_build_object('rows','[]'::jsonb,'total_count',NULL,'available',false,'status','publication_unavailable','published_version',v::text);
 END IF;
 SELECT coalesce(jsonb_agg(to_jsonb(d)),'[]'::jsonb),coalesce(max(d.total_count),0)
 INTO result,total FROM analytics.get_sales_deals_v1(checked,p_limit,p_offset) d;
 IF total=0 AND p_offset>0 THEN
   SELECT coalesce(max(d.total_count),0) INTO total FROM analytics.get_sales_deals_v1(checked,1,0) d;
 END IF;
 RETURN jsonb_build_object('rows',result,'total_count',total,'available',true,'status','ready','data_version',v,'published_version',v::text);
END $fn$;
RESET ROLE;
REVOKE CREATE ON SCHEMA avenue_private FROM avenue_dashboard;
commit;
