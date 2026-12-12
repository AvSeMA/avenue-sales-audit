"""P1-04 offline matcher. Input is a verified, normalized snapshot; no network writes."""
import argparse
import json
import re
from decimal import Decimal
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime

CHANNELS = {"81082": "max", "87228": "max", "76759": "telegram"}
METHOD = "p1_04_radist_crm_v1"  # stable upsert identity; exact rule is in evidence


def ident(value):
    return str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def phone(value):
    value = ident(value)
    if not re.fullmatch(r"[+0-9 ()-]+", value):
        return ""
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits[0] == "8" and not value.startswith("+"):
        digits = "7" + digits[1:]
    return digits if 10 <= len(digits) <= 15 else ""


def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else None
    except (ValueError, AttributeError):
        return None


def external(row, platform):
    # Only an adapter with verified custom-field IDs may populate this object.
    fields = row.get("verified_external") or {}
    if not isinstance(fields, dict):
        return
    for key in ("telegram_user_id", "telegram_username") if platform == "telegram" else ("max_user_id",):
        value = ident(fields.get(key))
        if key == "telegram_username":
            value = value.removeprefix("@").casefold()
        if value:
            yield key, value


def index_rows(rows):
    indexed = {}
    for row in rows:
        if row.get("deleted"):
            continue
        rid = row["record_id"]
        if type(rid) is not int or rid <= 0 or rid in indexed:
            raise ValueError("invalid or duplicate source record_id")
        indexed[rid] = row
    return indexed


def resolve(snapshot):
    contacts = index_rows(snapshot.get("contacts", []))
    talks = index_rows(snapshot.get("talks", []))
    deals = index_rows(snapshot.get("deals", []))
    messages = index_rows(snapshot.get("messages", []))
    all_ids = set(contacts) | set(talks) | set(deals) | set(messages)
    if len(all_ids) != len(contacts) + len(talks) + len(deals) + len(messages):
        raise ValueError("cross-section source record_id collision")
    ci, ti, pi, ei, mi, di = (defaultdict(set) for _ in range(6))
    for rid, row in contacts.items():
        if ident(row.get("id")):
            ci[ident(row["id"])].add(rid)
        for p in row.get("phones") or []:
            if phone(p):
                pi[phone(p)].add(rid)
        for platform in ("telegram", "max"):
            for key in external(row, platform):
                ei[key].add(rid)
        if ident(row.get("manager_id")):
            mi[ident(row["manager_id"])].add(rid)
    for rid, row in talks.items():
        for key in ("message_id", "talk_id", "chat_id"):
            if ident(row.get(key)):
                ti[key, ident(row[key])].add(rid)
    by_contact = defaultdict(set)
    for rid, row in deals.items():
        if ident(row.get("id")):
            di[ident(row["id"])].add(rid)
        for contact_id in row.get("contact_ids") or []:
            if ident(contact_id):
                by_contact[ident(contact_id)].add(rid)
    timed = sorted((dt.timestamp(), rid) for rid, row in talks.items()
                   if (dt := timestamp(row.get("message_at"))))
    times = [t for t, _ in timed]
    window = snapshot.get("time_window_seconds")
    if window is not None and (type(window) is not int or not 0 <= window <= 3600):
        raise ValueError("invalid candidate time window")
    links, projections = [], []
    counts = {c: Counter() for c in CHANNELS}
    available = snapshot.get("available_channels", [])
    if not isinstance(available, list) or not set(available) <= CHANNELS.keys():
        raise ValueError("invalid channel availability")
    # Repeated chats of one Radist contact are fine; different contacts claiming
    # the same verified identity are not a 1:1 mapping.
    owners = defaultdict(set)
    for msg in messages.values():
        platform = CHANNELS.get(ident(msg.get("channel_id")))
        if platform and ident(msg.get("contact_key")):
            for key in external(msg, platform):
                owners[key].add(ident(msg["contact_key"]))
    for msg in messages.values():
        channel = ident(msg.get("channel_id"))
        if channel not in CHANNELS or channel not in available:
            continue
        rid = msg["record_id"]
        counts[channel]["total"] += 1
        states = []

        def emit(relation, candidates, status, rule, signals=()):
            candidates = sorted(candidates)
            if not candidates:
                return
            states.append(status)
            if status == "confirmed":
                counts[channel]["confirmed_" + relation.removeprefix("radist_crm_")] += 1
            for target in candidates:
                if target == rid:
                    raise ValueError("source/target record_id collision")
                links.append(dict(from_record_id=rid, to_record_id=target, relation_type=relation,
                                  link_status=status, link_method=METHOD,
                                  confidence=1 if status == "confirmed" else None,
                                  evidence={"channel_id": channel, "rule": rule,
                                            "candidate_record_ids": candidates,
                                            "signals": sorted(set(signals))}))

        direct = set()
        direct_signals = []
        for key in ("message_id", "talk_id", "chat_id"):
            matches = ti.get((key, ident(msg.get("crm_" + key))), set())
            if matches:
                direct_signals.append("crm_" + key)
                direct |= matches
        exact_talk = talks[next(iter(direct))] if len(direct) == 1 else None
        strong = set()
        contact_signals = []
        if exact_talk:
            matched = ci.get(ident(exact_talk.get("contact_id")), set())
            if matched:
                contact_signals.append("crm_talk_contact")
                strong |= matched
        external_conflict = False
        for key in external(msg, CHANNELS[channel]):
            if ei.get(key):
                contact_signals.append(key[0])
            if ident(msg.get("contact_key")) and len(owners[key]) == 1:
                strong |= ei.get(key, set())
            elif ei.get(key):
                external_conflict = True
                strong |= ei[key]
        phones = set()
        for p in msg.get("phones") or []:
            phones |= pi.get(phone(p), set())
        managers = mi.get(ident(msg.get("manager_id")), set())
        weak = phones | managers
        weak_signals = (["phone"] if phones else []) + (["manager"] if managers else [])
        at = timestamp(msg.get("sent_at"))
        if at and window is not None:
            t = at.timestamp()
            for _, talk_id in timed[bisect_left(times, t-window):bisect_right(times, t+window)]:
                matches = ci.get(ident(talks[talk_id].get("contact_id")), set())
                if matches:
                    weak_signals.append("time_window")
                    weak |= matches
        contact_mismatch = exact_talk and ident(exact_talk.get("contact_id")) and any(
            ident(contacts[c].get("id")) != ident(exact_talk.get("contact_id")) for c in strong)
        conflict = bool(msg.get("identity_conflict")) or external_conflict or contact_mismatch or len(strong) > 1 or len(phones) > 1 or len(direct) > 1
        emit("radist_crm_talk", direct, "confirmed" if exact_talk and not conflict else "ambiguous", "crm_id", direct_signals)
        selected = strong | weak if conflict else strong or weak
        status = "ambiguous" if conflict or len(selected) > 1 else "confirmed" if strong else "candidate"
        emit("radist_crm_contact", selected, status, "crm_or_verified_external" if strong else "phone_time_manager", contact_signals + (weak_signals if conflict or not strong else []))
        contact = contacts[next(iter(strong))] if status == "confirmed" and len(strong) == 1 else None
        explicit = di.get(ident(exact_talk.get("deal_id")), set()) if exact_talk else set()
        open_deals = set()
        possible_deals = set()
        for cid in selected:
            possible_deals |= by_contact.get(ident(contacts[cid].get("id")), set())
        if at:
            for did in possible_deals:
                deal = deals[did]
                start, end = timestamp(deal.get("created_at")), timestamp(deal.get("closed_at"))
                if start and start <= at and (end is None and deal.get("open_interval_verified") is True or end and at < end):
                    open_deals.add(did)
        deal_candidates = explicit | open_deals
        consistent = contact and len(explicit) == 1 and ident(contact.get("id")) in {ident(x) for x in deals[next(iter(explicit))].get("contact_ids", [])}
        ds = "ambiguous" if len(deal_candidates) > 1 or conflict or status == "ambiguous" or (explicit and contact and not consistent) else "confirmed" if consistent and at and snapshot.get("deal_history_complete") is True else "candidate"
        emit("radist_crm_deal", deal_candidates, ds, "crm_talk_deal" if explicit else "open_deal_context", (["crm_talk_deal"] if explicit else []) + (["open_interval"] if open_deals else []))
        # Logical registry values only. Physical row identity and missing history are not invented.
        if exact_talk and not conflict and (not selected or contact):
            projections.append({"section": 20, "message_record_id": rid, "target_record_id": next(iter(direct)),
                                "fields": {60: exact_talk.get("talk_id"), 61: exact_talk.get("chat_id"), 62: exact_talk.get("contact_id"), 63: exact_talk.get("deal_id") if ds == "confirmed" else None, 64: exact_talk.get("created_at"), 65: exact_talk.get("updated_at"), 66: exact_talk.get("closed_at"), 67: {"display_name": exact_talk.get("status"), "reference_id": exact_talk.get("status_id")}, 68: {"reference_id": exact_talk.get("source_id")}, 69: exact_talk.get("incoming_event_id"), 70: exact_talk.get("outgoing_event_id"), 71: "crm_id", 72: 1}})
        if ds == "confirmed" and len(explicit) == 1:
            deal_id = next(iter(explicit)); deal = deals[deal_id]
            projections.append({"section": 21, "message_record_id": rid, "target_record_id": deal_id,
                                "fields": {73: deal.get("id"), 74: deal.get("name"), 75: deal.get("pipeline_id"), 77: deal.get("created_at"), 78: deal.get("closed_at"), 79: {"reference_id": deal.get("status_id"), "display_name": deal.get("status_name")}, 82: Decimal(str(deal["budget"])) if deal.get("budget") is not None else None, 89: bool(open_deals), 90: str(len(open_deals)), 104: {"display_name": "Да" if ident(deal.get("pipeline_id")) == "379278" else "Нет"} if ident(deal.get("pipeline_id")) else None, 98: exact_talk.get("deal_id"), 99: deal.get("id"), 100: "crm_talk_deal", 101: 1}})
        counts[channel]["ambiguous"] += conflict or "ambiguous" in states
        counts[channel]["confirmed"] += not conflict and "confirmed" in states and "ambiguous" not in states
        counts[channel]["candidate"] += not conflict and "candidate" in states and not ({"confirmed", "ambiguous"} & set(states))
    metrics = {}
    for channel, c in counts.items():
        total = c["total"]
        metrics[channel] = {"availability": "available" if channel in available else "unavailable", "total": total if channel in available else None,
                            "confirmed": c["confirmed"] if channel in available else None,
                            **{f"confirmed_{r}": c[f"confirmed_{r}"] if channel in available else None for r in ("talk","contact","deal")}, "ambiguous": c["ambiguous"] if channel in available else None,
                            "candidate": c["candidate"] if channel in available else None,
                            "unmatched": total - c["confirmed"] - c["ambiguous"] - c["candidate"] if channel in available else None,
                            "coverage": c["confirmed"] / total if total else None, "ambiguity": c["ambiguous"] / total if total else None}
    for projection in projections:
        first, last = (60, 72) if projection["section"] == 20 else (73, 104)
        projection["fields"] = {n: projection["fields"].get(n) for n in range(first, last + 1)}
    return links, projections, metrics


UPSERT = """INSERT INTO public.record_links (from_record_id,to_record_id,relation_type,link_method,link_status,confidence,evidence)
VALUES (%(from_record_id)s,%(to_record_id)s,%(relation_type)s,%(link_method)s,%(link_status)s,%(confidence)s,%(evidence)s::jsonb)
ON CONFLICT (from_record_id,to_record_id,relation_type,link_method) DO UPDATE
SET link_status=EXCLUDED.link_status, confidence=EXCLUDED.confidence, evidence=EXCLUDED.evidence
WHERE record_links.reviewed_at IS NULL AND record_links.reviewed_by IS NULL AND record_links.link_status <> 'rejected'
AND (record_links.link_status,record_links.confidence,record_links.evidence) IS DISTINCT FROM
(EXCLUDED.link_status,EXCLUDED.confidence,EXCLUDED.evidence)"""


def batch_parameters(links):
    return [{**link, "evidence": json.dumps(link["evidence"], sort_keys=True)} for link in links]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--snapshot")
    mode.add_argument("--database", action="store_true")
    args = parser.parse_args()
    try:
        if args.database:
            from .radist_crm_reader import read_database
            snapshot = read_database()
        else:
            with open(args.snapshot, encoding="utf-8") as source:
                snapshot = json.load(source, parse_float=Decimal)
        links, projections, metrics = resolve(snapshot)
        if "registry" in snapshot:
            from .radist_crm_registry import physical_rows
            physical_rows(projections, links, snapshot["registry"])
        if snapshot.get("input_diagnostics") is not None:
            for channel, values in metrics.items():
                if channel not in snapshot.get("available_channels", []):
                    values["availability"] = "not_verified"
                values["observed_coverage"] = values.pop("coverage")
                values["observed_ambiguity"] = values.pop("ambiguity")
                values["coverage"] = values["ambiguity"] = None
            print(json.dumps({"channels": metrics, "input_diagnostics": snapshot["input_diagnostics"], "provisional": True}, sort_keys=True))
            return
    except Exception:  # no exception payload/DSN/PII on the CLI
        parser.exit(2, "Invalid snapshot; details suppressed\n")
    print(json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main()
