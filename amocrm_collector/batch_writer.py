"""Set-based amoCRM writer; never changes the approved identity or A2 policy."""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
import json
from psycopg import sql
from psycopg.types.json import Jsonb


def plain(value):
    if isinstance(value, Jsonb):
        return plain(value.obj)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: plain(v) for k,v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def deduplicate(rows):
    # Reject conflicting observations in a single transaction rather than
    # silently choose an arbitrary winner; identical retries are harmless.
    unique = {}
    for row in rows:
        key = (row["section"], row["kind"], row["key"])
        previous = unique.get(key)
        if previous is not None and plain(previous) != plain(row):
            raise RuntimeError("conflicting duplicate source identity")
        unique[key] = row
    return list(unique.values())


def insert_many(conn, table, columns, rows, conflict):
    if not rows:
        return
    names = sql.SQL(",").join(map(sql.Identifier,columns))
    placeholders = sql.SQL(",").join(sql.Placeholder() for _ in columns)
    for start in range(0,len(rows),100):
        batch = rows[start:start+100]
        values = sql.SQL(",").join(sql.SQL("({})").format(placeholders) for _ in batch)
        stmt = sql.SQL("INSERT INTO public.{} ({}) VALUES {} ").format(sql.Identifier(table),names,values)+conflict
        conn.execute(stmt,tuple(row[c] for row in batch for c in columns))


def flush(store, prepared):
    from .mapper_storage import _source_timestamp
    conn = store.conn
    groups = defaultdict(list)
    for r in deduplicate(prepared):
        groups[(r["section"],r["kind"],r["table"],r["identity_column"])].append(r)
    for (section,kind,table,identity), rows in groups.items():
        keys = [r["key"] for r in rows]
        policy = store.section_policy[section]
        def parents():
            return {key:(int(rid),p) for key,rid,p in conn.execute(
                """SELECT record_key,record_id,update_policy FROM public.source_records
                   WHERE section_id=%s AND record_kind=%s AND record_key=ANY(%s)
                   AND analysis_run_id IS NULL""",(section,kind,keys)).fetchall()}
        canonical = parents()
        if any(p!=policy for _,p in canonical.values()):
            raise RuntimeError("source update policy mismatch")
        # Batch lookup on the typed external identity (or legacy derived PK).
        # A known parent of another kind in shared sections is not a match.
        by_value = defaultdict(list)
        identities = [r["payload"][identity] for r in rows]
        if identity != "record_id":
            identities = [str(v) for v in identities]
        cast = sql.SQL("::text") if identity != "record_id" else sql.SQL("")
        # Use native indexed equality for the ordinary text identity columns.
        dtype = store.table_types.get((table,identity))
        if identity != "record_id" and dtype in {"text","character varying"}:
            cast = sql.SQL("")
        query = sql.SQL("""SELECT t.record_id,t.{}{},s.section_id,s.record_kind,s.record_key,s.analysis_run_id
                          FROM public.{} t LEFT JOIN public.source_records s ON s.record_id=t.record_id
                          WHERE t.{}{}=ANY(%s)""").format(sql.Identifier(identity),cast,sql.Identifier(table),sql.Identifier(identity),cast)
        for rid,value,sid,skind,skey,analysis in conn.execute(query,(identities,)).fetchall():
            if sid is not None and (sid!=section or skind!=kind or analysis is not None):
                # Multiple record kinds share sections 10,12,13,14.
                if section not in {10,12,13,14}:
                    raise RuntimeError("typed identity belongs to unexpected parent")
                continue
            by_value[str(value)].append((int(rid),skey))
        explicit = []
        fresh = []
        selected = {}
        for r in rows:
            key = r["key"]
            known = canonical.get(key)
            candidates = by_value.get(str(r["payload"][identity]),[])
            if identity=="record_id" and known:
                # A derived source's deterministic legacy ID is not its canonical PK.
                candidates=[v for v in candidates if v[0]==known[0] or v[1] is None]
            if len(candidates)>1:
                raise RuntimeError("ambiguous typed identity")
            candidate=candidates[0] if candidates else None
            if candidate and candidate[1] is not None and candidate[1]!=key:
                raise RuntimeError("typed identity conflicts with canonical key")
            if known and candidate and known[0]!=candidate[0]:
                raise RuntimeError("typed identity conflicts with canonical record_id")
            rid=known[0] if known else candidate[0] if candidate else None
            registry=r["registry"]
            raw=r["raw"]
            values={"section_id":section,"record_kind":kind,"record_key":key,
                    "identity_origin":"source" if registry is not None else "derived",
                    "external_record_id":r["external_id"] if registry is not None else None,
                    "key_registry_id":registry,"update_policy":policy,"raw_payload":Jsonb(raw),
                    "source_created_at":_source_timestamp(raw.get("created_at")),
                    "source_updated_at":_source_timestamp(raw.get("updated_at")),
                    "timezone_resolution":"unix_epoch"}
            if rid is None:
                fresh.append(values)
            else:
                selected[key]=rid
                if not known or policy!="A2":
                    explicit.append(dict(values,record_id=rid))
        columns=("section_id","record_kind","record_key","identity_origin","external_record_id","key_registry_id",
                 "update_policy","raw_payload","source_created_at","source_updated_at","timezone_resolution")
        # Explicit legacy IDs are retained, never rekeyed; existing A2 never updated.
        if len(set(selected.values()))!=len(selected):
            raise RuntimeError("duplicate canonical record_id in batch")
        if policy=="A2":
            conflict=sql.SQL("ON CONFLICT (record_id) DO NOTHING")
        else:
            if store.fill_missing:
                raw_expr="CASE WHEN source_records.raw_payload='{}'::jsonb THEN EXCLUDED.raw_payload ELSE source_records.raw_payload END"
                updated_expr="COALESCE(source_records.source_updated_at,EXCLUDED.source_updated_at)"
            else:
                raw_expr="EXCLUDED.raw_payload"
                updated_expr="EXCLUDED.source_updated_at"
            # Expressions are constant, never derived from source content.
            conflict=sql.SQL("""ON CONFLICT (record_id) DO UPDATE SET raw_payload={raw},
                source_created_at=COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),
                source_updated_at={updated}
                WHERE source_records.section_id=EXCLUDED.section_id AND source_records.record_kind=EXCLUDED.record_kind
                AND source_records.record_key=EXCLUDED.record_key AND source_records.analysis_run_id IS NULL
                AND source_records.update_policy=EXCLUDED.update_policy AND source_records.update_policy<>'A2'
                AND (source_records.raw_payload,source_records.source_created_at,source_records.source_updated_at)
                IS DISTINCT FROM ({raw},COALESCE(source_records.source_created_at,EXCLUDED.source_created_at),{updated})""").format(raw=sql.SQL(raw_expr),updated=sql.SQL(updated_expr))
        insert_many(conn,"source_records",("record_id",)+columns,explicit,conflict)
        insert_many(conn,"source_records",columns,fresh,sql.SQL("ON CONFLICT (section_id,record_kind,record_key) WHERE analysis_run_id IS NULL DO NOTHING"))
        resolved=parents()
        if set(resolved)!=set(keys) or any(p!=policy for _,p in resolved.values()) or any(resolved[k][0]!=v for k,v in selected.items()):
            raise RuntimeError("bulk canonical identity verification failed")
        existing={int(row[0]):row[1] for row in conn.execute(sql.SQL("SELECT record_id,{} FROM public.{} WHERE record_id=ANY(%s)").format(sql.Identifier(identity),sql.Identifier(table)),([rid for rid,_ in resolved.values()],)).fetchall()}
        typed=defaultdict(list)
        for r in rows:
            rid=resolved[r["key"]][0]
            if rid in existing:
                if identity!="record_id" and existing[rid] is not None and str(existing[rid])!=str(r["payload"][identity]):
                    raise RuntimeError("canonical typed identity mismatch")
                if policy=="A2":
                    continue
            payload=dict(r["payload"],record_id=rid)
            typed[tuple(sorted(payload))].append(payload)
        for cols,batch in typed.items():
            updates=[c for c in cols if c not in {"record_id","section_id"}]
            conflict=sql.SQL("ON CONFLICT (record_id) DO NOTHING")
            if updates and policy!="A2":
                def desired(c):
                    ex=sql.SQL("EXCLUDED.{}").format(sql.Identifier(c))
                    if store.fill_missing:
                        current=sql.SQL("{}.{}").format(sql.Identifier(table),sql.Identifier(c))
                        pair=store._paired_column(section,c)
                        if pair:
                            return sql.SQL("CASE WHEN {}.{} IS NOT NULL THEN {} ELSE COALESCE({}, {}) END").format(
                                sql.Identifier(table),sql.Identifier(pair),current,current,ex)
                        return sql.SQL("COALESCE({}, {})").format(current,ex)
                    return ex
                assignments=sql.SQL(",").join(sql.SQL("{}={}").format(sql.Identifier(c),desired(c)) for c in updates)
                left=sql.SQL(",").join(sql.SQL("{}.{}").format(sql.Identifier(table),sql.Identifier(c)) for c in updates)
                right=sql.SQL(",").join(desired(c) for c in updates)
                conflict=sql.SQL("ON CONFLICT (record_id) DO UPDATE SET {} WHERE {}.section_id=EXCLUDED.section_id AND ({}) IS DISTINCT FROM ({})").format(assignments,sql.Identifier(table),left,right)
            insert_many(conn,table,cols,batch,conflict)
