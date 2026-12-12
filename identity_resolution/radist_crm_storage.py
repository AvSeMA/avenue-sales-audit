"""Staging-only batch writer; the caller owns a locked, consistent full snapshot."""
from .radist_crm import UPSERT, METHOD, batch_parameters

RELATIONS = ('radist_crm_talk', 'radist_crm_contact', 'radist_crm_deal')


def batch_upsert(conn, links, identities, *, full_snapshot_verified=False, batch_size=500):
    """No commit, no DDL, no connection opening. Roll back on any exception.

    identities: mapping of record_id to (section_id, record_kind, record_key).
    Caller must lock affected typed sections (including Radist mapper locks) and
    read complete corpus in same staging transaction before computing links.
    """
    if full_snapshot_verified is not True:
        raise RuntimeError('full locked staging snapshot required')
    if type(batch_size) is not int or batch_size < 1:
        raise ValueError('invalid batch size')
    desired = {}
    confirmed = set()
    sections = {'radist_crm_talk':10, 'radist_crm_contact':1, 'radist_crm_deal':2}
    for link in links:
        a,b,relation = (link[k] for k in ('from_record_id','to_record_id','relation_type'))
        if (a,b,relation) in desired or relation not in RELATIONS or link['link_method'] != METHOD:
            raise ValueError('invalid/duplicate link key')
        if identities[a][0] != 17 or identities[b][0] != sections[relation]:
            raise ValueError('cross-section identity mismatch')
        status = link['link_status']
        if status not in ('candidate','ambiguous','confirmed'):
            raise ValueError('invalid automatic status')
        if status == 'confirmed':
            if (a,relation) in confirmed:
                raise ValueError('nonunique confirmation')
            confirmed.add((a,relation))
        desired[a,b,relation] = status
    # Fail closed on a rekey or stale IDs; never adjust sequence or snapshot flags.
    for rid in sorted({i for a,b,_ in desired for i in (a,b)}):
        current = conn.execute('''SELECT section_id,record_kind,record_key FROM public.source_records
            WHERE record_id=%s AND analysis_run_id IS NULL AND is_deleted IS NOT TRUE FOR SHARE''',(rid,)).fetchone()
        if current is None or tuple(current) != tuple(identities[rid]):
            raise RuntimeError('source identity changed; recompute after rekey')
    existing = conn.execute('''SELECT from_record_id,to_record_id,relation_type,link_status,link_method,reviewed_at,reviewed_by
        FROM public.record_links WHERE relation_type=ANY(%s) FOR UPDATE''',(list(RELATIONS),)).fetchall()
    for a,b,relation,status,method,reviewed_at,reviewed_by in existing:
        key = (a,b,relation)
        if method == METHOD and key not in desired and status != 'rejected':
            raise RuntimeError('stale link requires reviewed reconciliation')
        if status == 'confirmed' and (method != METHOD or desired.get(key) != 'confirmed'):
            raise RuntimeError('stale confirmation requires reviewed reconciliation')
        if key in desired and (reviewed_at is not None or reviewed_by is not None or method != METHOD or status == 'rejected'):
            raise RuntimeError('protected link requires reviewed reconciliation')
    rows = batch_parameters(links)
    with conn.cursor() as cur:
        for i in range(0,len(rows),batch_size):
            cur.executemany(UPSERT, rows[i:i+batch_size])
    return len(rows)
