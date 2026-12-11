"""Write a candidate version into both final fact tables on isolated staging.

Production use remains disabled until P0-08 version-pinned readers and the
shared publication transaction are approved. Never updates publication state.
"""
from .sales_fact_staging import FactBatch

EVENT_COLUMNS = (
    "data_version", "deal_id", "event_type", "event_at", "event_date",
    "client_id", "manager_id", "manager_name", "current_budget",
    "primary_service_id", "primary_service_name", "service_direction_id",
    "service_direction_name", "premises_type_id", "premises_type_name",
    "area_m2", "source_id", "source_name", "sales_direction",
    "has_additional_services", "additional_services_count",
    "additional_services_amount", "is_inferred_event", "source_event_id",
    "deal_name", "current_stage_id", "current_stage_name", "deal_url",
    "data_quality_status",
)
SERVICE_COLUMNS = (
    "sales_event_id", "deal_id", "service_id", "service_name",
    "service_role", "quantity", "service_amount", "amount_is_known",
)


def _key(row):
    return row["deal_id"], row["event_type"]


def _insert(cur, table, columns, values, returning=""):
    placeholders = ",".join(["%s"] * len(columns))
    # All identifiers are internal constants, never supplied by a caller.
    cur.execute(f"INSERT INTO analytics.{table} ({','.join(columns)}) "
                f"VALUES ({placeholders}) {returning}", values)


def write_final_facts(connection, batch: FactBatch):
    """Owns the transaction. Only the dedicated CI/staging database is allowed."""
    if connection.autocommit or connection.info.dbname != "staging_test":
        raise ValueError("isolated staging_test connection required")
    if batch.version <= 0 or batch.coverage.get("published") is not False or not batch.events:
        raise ValueError("nonempty unpublished version required")
    expected = {}
    for row in batch.events:
        if row.get("data_version") != batch.version or _key(row) in expected:
            raise ValueError("invalid or duplicate event key")
        if set(row) - set(EVENT_COLUMNS):
            raise ValueError("unsupported event column")
        expected[_key(row)] = tuple(row.get(c) for c in EVENT_COLUMNS)
    children = {}
    for row in batch.services:
        key = _key(row)
        if row.get("data_version") != batch.version or key not in expected:
            raise ValueError("orphan service")
        if set(row) - (set(SERVICE_COLUMNS) | {"event_type", "data_version"}):
            raise ValueError("unsupported service column")
        child_key = (*key, row["service_id"], row["service_role"])
        if child_key in children:
            raise ValueError("duplicate service")
        children[child_key] = row
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT published_version FROM analytics.sales_publication_state WHERE state_id=1 FOR UPDATE")
            state = cur.fetchone()
            if state is None or batch.version <= state[0]:
                raise ValueError("cannot modify a published or historical version")
            cur.execute("SELECT sales_event_id," + ",".join(EVENT_COLUMNS) +
                        " FROM analytics.fact_sales_events WHERE data_version=%s", (batch.version,))
            existing = cur.fetchall()
            parent_ids = {}
            if existing:
                actual = {}
                for row in existing:
                    values = tuple(row[1:])
                    key = (values[1], values[2])
                    parent_ids[key] = row[0]
                    actual[key] = values
                if actual != expected:
                    raise ValueError("existing version differs from candidate")
            else:
                for key, values in sorted(expected.items()):
                    _insert(cur, "fact_sales_events", EVENT_COLUMNS, values, "RETURNING sales_event_id")
                    parent_ids[key] = cur.fetchone()[0]
            service_values = set()
            for row in children.values():
                values = tuple(parent_ids[_key(row)] if c == "sales_event_id" else row.get(c)
                               for c in SERVICE_COLUMNS)
                service_values.add(values)
                if not existing:
                    _insert(cur, "fact_sale_services", SERVICE_COLUMNS, values)
            cur.execute("SELECT " + ",".join("s."+c for c in SERVICE_COLUMNS) +
                        " FROM analytics.fact_sale_services s JOIN analytics.fact_sales_events e "
                        "ON e.sales_event_id=s.sales_event_id AND e.deal_id=s.deal_id "
                        "WHERE e.data_version=%s", (batch.version,))
            if set(map(tuple, cur.fetchall())) != service_values:
                raise ValueError("service version differs from candidate")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    return {"data_version": batch.version, "events": len(expected), "services": len(children)}
