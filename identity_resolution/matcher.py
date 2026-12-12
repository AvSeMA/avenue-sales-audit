from collections import Counter, defaultdict
from dataclasses import dataclass
from .normalizer import Call

RELATION = 'amocrm_onlinepbx_call'
METHOD = 'identity_resolution_v1'
STATUSES = ('confirmed','candidate','ambiguous','unresolved','coverage_gap')

@dataclass(frozen=True)
class Decision:
    source: int
    targets: tuple[int, ...]
    status: str
    evidence: dict


def resolve(crm, pbx, *, excluded, tolerance_seconds=60):
    if not 0 <= tolerance_seconds <= 300:
        raise ValueError('invalid time tolerance')
    if len({c.record_id for c in crm}) != len(crm) or len({p.record_id for p in pbx}) != len(pbx):
        raise ValueError('duplicate record IDs in input')
    if {c.record_id for c in crm} & {p.record_id for p in pbx}:
        raise ValueError('source and target record IDs overlap')
    crm_ids = Counter(u for c in crm for u in set(c.uuid_claims or ((c.uuid,) if c.uuid else ())))
    by_uuid, by_phone = defaultdict(list), defaultdict(list)
    for p in pbx:
        for u in set(p.uuid_claims or ((p.uuid,) if p.uuid else ())):
            by_uuid[u].append(p)
        if p.customer and p.at:
            by_phone[p.customer].append(p)
    def delta(c,p):
        return abs((c.at-p.at).total_seconds()) if c.at and p.at else None
    def agree(c,p):
        dt=delta(c,p)
        return dt is not None and dt <= tolerance_seconds and c.direction is not None and c.direction==p.direction
    result=[]
    for c in crm:
        claims = c.uuid_claims or ((c.uuid,) if c.uuid else ())
        exact = sorted({p.record_id:p for u in claims for p in by_uuid[u]}.values(),key=lambda p:p.record_id)
        evidence={'algorithm':METHOD,'uuid_sources':list(c.uuid_sources),'uuid_exact':bool(c.uuid and any(p.uuid==c.uuid for p in exact)), 'crm_uuid_count':max((crm_ids[u] for u in claims),default=0),'pbx_uuid_count':len(exact),'tolerance_seconds':tolerance_seconds,'gateway_known':bool(c.gateway)}
        targets=exact
        if c.gateway in excluded or (len(exact)==1 and not c.conflict and not exact[0].conflict and c.uuid and exact[0].uuid==c.uuid and crm_ids[c.uuid]==1 and exact[0].gateway in excluded):
            status, reason='coverage_gap','excluded_gateway'
            targets=[]
            evidence['gateway_known']=True
        elif c.conflict or any(p.conflict for p in exact) or any(crm_ids[u]>1 for u in claims) or len(exact)>1:
            status, reason='ambiguous','conflict_or_duplicate'
        elif len(exact)==1:
            p=exact[0]; evidence.update(time_delta_seconds=delta(c,p),direction_agrees=bool(c.direction and c.direction==p.direction),gateway_known=bool(c.gateway or p.gateway))
            if agree(c,p) and c.uuid and p.uuid==c.uuid:
                status,reason='confirmed','uuid_1_to_1_time_direction'
            else:
                status,reason='candidate','uuid_without_consistent_time_direction'
        else:
            targets=[p for p in by_phone.get(c.customer,[]) if not p.conflict and p.gateway not in excluded and agree(c,p) and not (c.uuid and p.uuid and c.uuid!=p.uuid)] if c.customer else []
            status,reason=('ambiguous','multiple_phone_time') if len(targets)>1 else ('candidate','phone_time_only') if targets else ('unresolved','no_supported_target')
        evidence['reason']=reason
        result.append(Decision(c.record_id,tuple(sorted(p.record_id for p in targets)),status,evidence))
    return result


def metrics(decisions):
    counts=Counter(d.status for d in decisions)
    denominator=len(decisions)-counts['coverage_gap']
    return {'total':len(decisions),'denominator':denominator,'confirmed':counts['confirmed'],'match_rate':counts['confirmed']/denominator if denominator else None,'statuses':{s:counts[s] for s in STATUSES},'unknown_gateway':sum(not d.evidence['gateway_known'] for d in decisions)}
