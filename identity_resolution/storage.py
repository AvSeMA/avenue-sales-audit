"""Database writes require an isolated staging transaction; no production auto-write."""
from .matcher import METHOD, RELATION

UPSERT = '''INSERT INTO public.record_links
(from_record_id,to_record_id,relation_type,link_method,link_status,evidence)
VALUES (%s,%s,%s,%s,%s,%s::jsonb)
ON CONFLICT (from_record_id,to_record_id,relation_type,link_method)
DO UPDATE SET link_status=EXCLUDED.link_status,evidence=EXCLUDED.evidence
WHERE record_links.reviewed_at IS NULL AND record_links.reviewed_by IS NULL
AND record_links.link_status <> 'rejected'
AND (record_links.link_status,record_links.evidence) IS DISTINCT FROM (EXCLUDED.link_status,EXCLUDED.evidence)'''


def batch_upsert(conn, decisions, *, batch_size=500):
    import json
    if batch_size < 1:
        raise ValueError('invalid batch size')
    rows=[(d.source,t,RELATION,METHOD,d.status,json.dumps(d.evidence,sort_keys=True)) for d in decisions for t in d.targets]
    if len({r[:4] for r in rows})!=len(rows):
        raise ValueError('duplicate link keys')
    # Caller must own a single transaction and lock/snapshot of full corpus.
    # Fail closed on existing reviewed or stale confirmed links: never silently
    # keep a previously confirmed link after cardinality changes.
    desired={(r[0],r[1]):r[4] for r in rows}
    existing=conn.execute('SELECT from_record_id,to_record_id,link_status,reviewed_at,reviewed_by,link_method FROM public.record_links WHERE relation_type=%s FOR UPDATE',(RELATION,)).fetchall()
    for a,b,status,reviewed_at,reviewed_by,method in existing:
        if status=='confirmed' and (method!=METHOD or desired.get((a,b))!='confirmed'):
            raise RuntimeError('existing confirmed link requires reviewed reconciliation')
        if (a,b) in desired and (reviewed_at is not None or reviewed_by is not None or status=='rejected' or method!=METHOD):
            raise RuntimeError('existing protected link requires reviewed reconciliation')
    with conn.cursor() as cur:
        for i in range(0,len(rows),batch_size):
            cur.executemany(UPSERT,rows[i:i+batch_size])
    return len(rows)
