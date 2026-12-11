from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Any

from .candidates import CandidateStatus, check_candidate
from .classifier import ProxyClassifier, estimated_cost_rub, estimate_tokens
from .config import Config
from .context_builder import build_payload, classification_hash
from .rules import enforce_confirmation_date, resolve_final_type
from .validator import ContractError, is_audit_eligible, validate_result


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"line {number} is not a JSON object")
            rows.append(item)
    return rows


def run(args: argparse.Namespace) -> int:
    cfg = Config.from_env()
    source_adapter = None
    if args.from_supabase:
        import os
        from .source_adapter import SupabaseSourceAdapter
        source_adapter = SupabaseSourceAdapter(os.getenv("DATABASE_URL", ""))
        try:
            start = date.fromisoformat(args.from_date) if args.from_date else None
            end = date.fromisoformat(args.to_date) if args.to_date else None
            calls = source_adapter.load(date_from=start, date_to=end)
        finally:
            source_adapter.close()
    else:
        if args.input is None:
            raise RuntimeError("--input is required unless --from-supabase is selected")
        calls = read_jsonl(args.input)
    allowed = {x.strip() for x in (args.allowed_manager_ids or "").split(",") if x.strip()}
    if args.from_date or args.to_date:
        start = date.fromisoformat(args.from_date) if args.from_date else date.min
        end = date.fromisoformat(args.to_date) if args.to_date else date.max
        if end < start:
            raise ValueError("--to-date must not precede --from-date")
        zone = ZoneInfo("Europe/Samara")
        filtered = []
        for call in calls:
            raw = call.get("filter_at") or call.get("call_at")
            if not raw:
                continue
            moment = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            moment = moment.astimezone(zone) if moment.tzinfo else moment.replace(tzinfo=zone)
            if start <= moment.date() <= end:
                filtered.append(call)
        calls = filtered
    if args.call_ids:
        selected = set(args.call_ids.split(","))
        calls = [call for call in calls if str(call.get("call_id")) in selected]
    if args.limit is not None:
        calls = calls[:args.limit]
    outputs = []
    spent = 0.0
    provider = ProxyClassifier(cfg) if args.classify else None
    store = None
    run_id = None
    if args.classify and not args.persist:
        raise RuntimeError("Paid production classification requires --persist; results must not exist only in a local file")
    if args.persist:
        import os
        from .storage import PostgresStore
        store = PostgresStore(os.getenv("DATABASE_URL", ""))
    prompt_path = Path(__file__).parent / "prompts" / "classification_v1_1.txt"
    prompt = prompt_path.read_text(encoding="utf-8")
    if args.classify:
        cfg.validate_paid_run(args.budget_rub)
        if not args.confirm_paid:
            raise RuntimeError("Paid mode requires --confirm-paid")
        if store is None:
            raise RuntimeError("production Postgres persistence is required before any paid request")
        full_contexts = [build_payload(call, 2) for call in calls]
        fingerprints = [classification_hash(item, rules_version=cfg.rules_version, prompt_version=cfg.prompt_version, model_id=cfg.model) for item in full_contexts]
        import hashlib
        run_fingerprint = hashlib.sha256("|".join(sorted(fingerprints)).encode()).hexdigest()
        run_id, is_new = store.start_run(algorithm_version="1.1.0", rules_version=cfg.rules_version,
                                         prompt_version=cfg.prompt_version, model_name=cfg.model,
                                         input_fingerprint=run_fingerprint,
                                         details={"period_from": args.from_date, "period_to": args.to_date,
                                                  "requested_limit": args.limit, "requested_call_count": len(calls), "model_calls": []})
        if not is_new:
            raise RuntimeError("identical classifier run already exists; no API request was sent")
    try:
      for call in calls:
        check = check_candidate(call, allowed)
        if check.status != CandidateStatus.READY:
            outputs.append({"call_id": call.get("call_id"), "status": check.status.value, "reason": check.reason})
            continue
        level = 1 if call.get("call_summary") else 2
        payload = build_payload(call, level)
        full_payload = build_payload(call, 2)
        current_hash = classification_hash(full_payload, rules_version=cfg.rules_version, prompt_version=cfg.prompt_version, model_id=cfg.model)
        if store and args.classify and store.has_result(str(call["call_id"]), current_hash):
            outputs.append({"call_id": call["call_id"], "status": "SKIPPED_UNCHANGED", "reason": "IDENTICAL_CONTEXT_AND_VERSIONS"})
            continue
        estimate = estimate_tokens(prompt + json.dumps(payload, ensure_ascii=False))
        per_attempt_cap = estimated_cost_rub(estimate, cfg.max_output_tokens, cfg)
        est_cost = per_attempt_cap * cfg.max_attempts
        if args.classify:
            def invoke(level_payload, *, correction=None, previous_result=None, attempt_limit=None):
                nonlocal spent
                req_estimate = estimate_tokens(prompt + json.dumps(level_payload, ensure_ascii=False) + (correction or ""))
                single_attempt_cap = estimated_cost_rub(req_estimate, cfg.max_output_tokens, cfg)
                request_attempt_limit = min(cfg.max_attempts, attempt_limit or cfg.max_attempts)
                reserve = single_attempt_cap * request_attempt_limit
                if spent + reserve > args.budget_rub:
                    raise RuntimeError("budget guard stopped before a ProxyAPI request")
                response = provider.complete(prompt, level_payload, correction=correction, previous_result=previous_result,
                                             attempt_limit=request_attempt_limit)
                # Charge actual usage and reserve the maximum for any retry whose billing is unknown.
                actual = estimated_cost_rub(response.input_tokens, response.output_tokens, cfg)
                spent += actual + max(0, response.attempts - 1) * single_attempt_cap
                return response
            response = invoke(payload)
            try:
                validated = validate_result(response.result, call_id=str(call["call_id"]), level=level,
                                            summary_sent=payload["call_summary"], transcript_sent=payload["transcript_text"])
            except ContractError as error:
                if level == 1 and str(error) == "level 1 result requires level 2":
                    payload = build_payload(call, 2)
                    level = 2
                    response = invoke(payload)
                else:
                    # One correction request is allowed within the per-level attempt ceiling.
                    remaining = max(1, cfg.max_attempts - response.attempts)
                    response = invoke(payload, correction=str(error), previous_result=response.result, attempt_limit=remaining)
                try:
                    validated = validate_result(response.result, call_id=str(call["call_id"]), level=level,
                                                summary_sent=payload["call_summary"], transcript_sent=payload["transcript_text"])
                except ContractError:
                    outputs.append({"call_id": call["call_id"], "status": "FAILED_CONTRACT", "error_code": "INVALID_RESPONSE"})
                    continue
            model_type = validated["primary_purpose"] if validated["primary_purpose"] != "SALE" else validated["call_type"]
            model_type = enforce_confirmation_date(model_type, call.get("days_until_cleaning"),
                                                   organizational_goal_proven=model_type == "LOGISTICS")
            final_type = resolve_final_type("SALE" if model_type in {"SALE", "COLD", "RETURN"} else model_type,
                                            call["direction"], call.get("has_open_deal"),
                                            call.get("has_successful_deal_350d"), bool(call.get("client_history_complete")))
            actual = estimated_cost_rub(response.input_tokens, response.output_tokens, cfg)
            outputs.append({"call_id": call["call_id"], "status": "CLASSIFIED", "input_level": level,
                            "call_type": final_type, "audit_eligible": is_audit_eligible(validated, final_type=final_type, level=level),
                            "input_tokens": response.input_tokens, "output_tokens": response.output_tokens,
                            "estimated_cost_rub": round(actual, 6), "provider_request_id": response.request_id,
                            "result": validated})
            if store:
                source_record_id = call.get("source_record_id")
                if not isinstance(source_record_id, int):
                    raise RuntimeError("source_record_id is required for production persistence")
                store.save_result(run_id=run_id, source_record_id=source_record_id, call_id=str(call["call_id"]),
                                  result=validated, final_type=final_type,
                                  audit_eligible=is_audit_eligible(validated, final_type=final_type, level=level),
                                  classification_hash=current_hash, input_tokens=response.input_tokens,
                                  output_tokens=response.output_tokens, estimated_cost_rub=actual,
                                  request_id=response.request_id, latency_ms=response.latency_ms,
                                  input_level=level, classifier_version=cfg.model)
        else:
            outputs.append({"call_id": call["call_id"], "status": "DRY_RUN_READY", "input_level": level,
                            "estimated_input_tokens_upper_bound": estimate,
                            "estimated_cost_rub_max_retries": round(est_cost, 6) if cfg.tariffs_explicit else None,
                            "tariff_verified": cfg.tariffs_explicit,
                            "payload_hash_preview": payload.get("call_id")})
      if store and run_id is not None:
          statuses = [item.get("status") for item in outputs]
          failed = any(str(status).startswith(("FAILED", "BLOCKED")) for status in statuses)
          store.finish_run(run_id, status="partial" if failed else "succeeded",
                           details={"calls_seen": len(calls), "paid_spend_rub": round(spent, 6), "result_count": len(outputs)})
    except Exception:
      if store and run_id is not None:
          store.finish_run(run_id, status="failed", details={"paid_spend_rub": round(spent, 6), "failure": "runtime_error"})
      raise
    finally:
      if store:
          store.close()
    Path(args.output).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in outputs) + "\n", encoding="utf-8")
    print(json.dumps({"calls_seen": len(calls), "results": len(outputs), "paid_spend_rub": round(spent, 6),
                      "output": str(args.output), "mode": "classify" if args.classify else "dry-run"}, ensure_ascii=False))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Avenue two-level AI call classifier")
    parser.add_argument("--input", type=Path, help="JSONL export of already mapped classifier candidates")
    parser.add_argument("--from-supabase", action="store_true", help="read exact mapped records from sections 26–29")
    parser.add_argument("--output", type=Path, default=Path("classifier-results.jsonl"))
    parser.add_argument("--from-date")
    parser.add_argument("--to-date")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--call-ids")
    parser.add_argument("--allowed-manager-ids", help="Comma-separated confirmed OnlinePBX employee IDs")
    parser.add_argument("--budget-rub", type=float)
    parser.add_argument("--classify", action="store_true", help="perform paid ProxyAPI calls")
    parser.add_argument("--persist", action="store_true", help="write run and results to approved Postgres analysis tables")
    parser.add_argument("--confirm-paid", action="store_true", help="explicit acknowledgement for paid calls")
    args = parser.parse_args()
    try:
        raise SystemExit(run(args))
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
