-- Synthetic CI fixture, never apply to production.
CREATE TABLE analytics.sales_publication_state (
 state_id smallint PRIMARY KEY, published_version bigint NOT NULL DEFAULT 0
);
INSERT INTO analytics.sales_publication_state VALUES (1,0);
CREATE TABLE analytics.fact_sales_events (
 sales_event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 data_version bigint NOT NULL DEFAULT 0, deal_id text NOT NULL,
 event_type text NOT NULL CHECK(event_type IN ('created','booked','completed','won','lost','cancelled')),
 event_at timestamptz, event_date date NOT NULL,
 client_id text, manager_id text, manager_name text, current_budget numeric,
 primary_service_id text, primary_service_name text, service_direction_id text,
 service_direction_name text, premises_type_id text, premises_type_name text,
 area_m2 numeric CHECK(area_m2>=0), source_id text, source_name text,
 sales_direction text CHECK(sales_direction IN ('inbound','outbound','unknown')),
 has_additional_services boolean, additional_services_count integer CHECK(additional_services_count>=0),
 additional_services_amount numeric CHECK(additional_services_amount>=0),
 is_inferred_event boolean NOT NULL DEFAULT false, source_event_id text,
 deal_name text, current_stage_id text, current_stage_name text, deal_url text,
 data_quality_status text NOT NULL DEFAULT 'unverified' CHECK(data_quality_status IN ('unverified','verified','incomplete_history','unresolved_manager','unresolved_services')),
 updated_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT fact_sales_events_deal_id_event_type_key UNIQUE(deal_id,event_type),
 UNIQUE(sales_event_id,deal_id),
 CHECK(event_at IS NULL OR event_date=(event_at AT TIME ZONE 'Europe/Samara')::date)
);
CREATE TABLE analytics.fact_sale_services (
 sales_event_id bigint NOT NULL, deal_id text NOT NULL, service_id text NOT NULL,
 service_name text, service_role text NOT NULL CHECK(service_role IN ('primary','additional')),
 quantity numeric CHECK(quantity>=0), service_amount numeric CHECK(service_amount>=0),
 amount_is_known boolean NOT NULL DEFAULT false,
 PRIMARY KEY(sales_event_id,service_id,service_role),
 FOREIGN KEY(sales_event_id,deal_id) REFERENCES analytics.fact_sales_events(sales_event_id,deal_id) ON DELETE CASCADE,
 CHECK(amount_is_known=(service_amount IS NOT NULL))
);
ALTER TABLE analytics.fact_sales_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.fact_sale_services ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics.sales_publication_state ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON analytics.fact_sales_events,analytics.fact_sale_services,analytics.sales_publication_state FROM PUBLIC,anon,authenticated,service_role;
