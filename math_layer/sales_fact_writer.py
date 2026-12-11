"""DB-API writer for isolated staging; no production publication."""
import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from .sales_fact_staging import FactBatch

def _encode(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(type(value).__name__)

def write_staging_batch(connection, batch: FactBatch):
    """Owns the transaction; use a dedicated non-autocommit staging connection."""
    if connection.autocommit or batch.version <= 0 or batch.coverage.get("published"):
        raise ValueError("unpublished batch and transactional connection required")
    payload = json.dumps(dict(events=batch.events, services=batch.services,
                              coverage=batch.coverage), default=_encode,
                         sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    try:
        with connection.cursor() as cur:
            cur.execute("INSERT INTO analytics.sales_fact_staging_batches (data_version, digest, payload) VALUES (%s,%s,%s::jsonb) ON CONFLICT (data_version) DO NOTHING", (batch.version,digest,payload))
            cur.execute("SELECT digest FROM analytics.sales_fact_staging_batches WHERE data_version=%s", (batch.version,))
            stored = cur.fetchone()
            if stored is None or stored[0] != digest:
                raise ValueError("version already exists with different content")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    return digest
