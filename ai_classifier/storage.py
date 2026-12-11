from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from psycopg.types.json import Jsonb

RESULT_FIELD_NAMES = {
    "ai_is_live_dialogue": "is_live_dialogue",
    "ai_call_type": "call_type",
    "ai_call_subtype": "call_subtype",
    "call_purpose": "primary_purpose",
    "additional_purposes": "additional_purposes",
    "classification_reason": "classification_reason",
    "ai_classification_confidence": "confidence",
    "classifier_version": "classifier_version",
    "classified_at": "classified_at",
    "classification_input_tokens": "input_tokens",
    "classification_output_tokens": "output_tokens",
}


class PostgresStore:
    """Append-only persistence over the existing approved analysis tables.

    This class refuses writes while the production field registry has not been
    verified/implemented. It does not create tables, columns, or migration state.
    """

    def __init__(self, database_url: str):
        import psycopg
        if not database_url.strip():
            raise ValueError("DATABASE_URL is required")
        self.conn = psycopg.connect(database_url.replace("postgresql+psycopg://", "postgresql://", 1), autocommit=True)

    def close(self) -> None:
        self.conn.close()

    def _registry(self) -> dict[str, dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT field_name,physical_columns,verification_status,implementation_status
               FROM public.field_registry WHERE section_id=30"""
        ).fetchall()
        registry = {}
        for field_name, columns, verification, implementation in rows:
            logical = str(field_name).strip("` ")
            registry[logical] = {"columns": columns if isinstance(columns, dict) else json.loads(columns),
                                 "verification": verification, "implementation": implementation}
        missing = set(RESULT_FIELD_NAMES) - set(registry)
        if missing:
            raise RuntimeError("section 30 field_registry is incomplete; refusing persistence")
        unverified = [name for name in RESULT_FIELD_NAMES if registry[name]["verification"] != "verified" or registry[name]["implementation"] != "implemented"]
        if unverified:
            raise RuntimeError("section 30 registry mappings are not verified/implemented; refusing persistence")
        return registry

    def start_run(self, *, algorithm_version: str, rules_version: str, prompt_version: str,
                  model_name: str, input_fingerprint: str, details: dict[str, Any]) -> tuple[int, bool]:
        self._registry()
        row = self.conn.execute(
            """INSERT INTO public.analysis_runs
               (analysis_type,algorithm_name,algorithm_version,rules_version,prompt_version,model_name,input_fingerprint,status,started_at,details)
               VALUES ('ai_call_classification','avenue_ai_classifier',%s,%s,%s,%s,%s,'running',now(),%s)
               ON CONFLICT (analysis_type,algorithm_version,rules_version,prompt_version,model_name,input_fingerprint)
               DO NOTHING RETURNING analysis_run_id""",
            (algorithm_version, rules_version, prompt_version, model_name, input_fingerprint, Jsonb(details)),
        ).fetchone()
        if row:
            return int(row[0]), True
        existing = self.conn.execute(
            """SELECT analysis_run_id,status FROM public.analysis_runs
               WHERE analysis_type='ai_call_classification' AND algorithm_version=%s AND rules_version=%s
                 AND prompt_version=%s AND model_name=%s AND input_fingerprint=%s""",
            (algorithm_version, rules_version, prompt_version, model_name, input_fingerprint),
        ).fetchone()
        if not existing:
            raise RuntimeError("could not resolve existing classifier run")
        if existing[1] == "running":
            raise RuntimeError("identical classifier run is already running; refusing concurrent duplicate")
        return int(existing[0]), False

    def has_result(self, call_id: str, classification_hash: str) -> bool:
        row = self.conn.execute(
            """SELECT 1 FROM public.analysis_outputs o
               JOIN public.source_records sr ON sr.record_id=o.record_id
               WHERE o.output_role='ai_classification' AND sr.record_kind='ai_call_classification'
                 AND sr.raw_payload->>'call_id'=%s
                 AND sr.raw_payload->>'classification_hash'=%s LIMIT 1""",
            (call_id, classification_hash),
        ).fetchone()
        return row is not None

    def save_result(self, *, run_id: int, source_record_id: int, call_id: str, result: dict[str, Any],
                    final_type: str, audit_eligible: bool, classification_hash: str, input_tokens: int,
                    output_tokens: int, estimated_cost_rub: float, request_id: str | None,
                    latency_ms: int, input_level: int, classifier_version: str) -> int:
        registry = self._registry()
        now = datetime.now(timezone.utc)
        numeric_confidence = {"HIGH": 1.0, "MEDIUM": 0.5, "LOW": 0.0}[result["confidence"]]
        payload = {**result, "call_id": call_id, "call_type": final_type,
                   "audit_eligible": bool(audit_eligible), "classification_hash": classification_hash,
                   "input_level": input_level, "input_tokens": input_tokens, "output_tokens": output_tokens,
                   "estimated_cost_rub": estimated_cost_rub, "provider_request_id": request_id,
                   "latency_ms": latency_ms, "classifier_version": classifier_version}
        logical_values = {
            "ai_is_live_dialogue": result["is_live_dialogue"],
            "ai_call_type": final_type,
            "ai_call_subtype": result["call_subtype"],
            "call_purpose": result["primary_purpose"],
            "additional_purposes": result["additional_purposes"],
            "classification_reason": result["classification_reason"],
            "ai_classification_confidence": numeric_confidence,
            "classifier_version": classifier_version,
            "classified_at": now,
            "classification_input_tokens": input_tokens,
            "classification_output_tokens": output_tokens,
        }
        columns: dict[str, Any] = {}
        for logical, value in logical_values.items():
            if value is None:
                continue
            mapping = registry[logical]["columns"]
            column = mapping.get("value") or mapping.get("display_name") or mapping.get("timestamp")
            if column:
                columns[column] = Jsonb(value) if isinstance(value, (dict, list)) else value
        record_key = f"{call_id}:{classification_hash}"
        with self.conn.transaction():
            source_ok = self.conn.execute(
                """SELECT 1 FROM public.source_records WHERE record_id=%s AND section_id=26
                   AND record_kind='summari_processed_call' AND external_record_id=%s""",
                (source_record_id, call_id),
            ).fetchone()
            if not source_ok:
                raise RuntimeError("source_record_id does not match the Summari call; refusing to attach result")
            self.conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (record_key,))
            if self.has_result(call_id, classification_hash):
                return -1
            self.conn.execute("INSERT INTO public.analysis_inputs(analysis_run_id,record_id,input_role) VALUES (%s,%s,'summari_source') ON CONFLICT DO NOTHING",
                              (run_id, source_record_id))
            row = self.conn.execute(
                """INSERT INTO public.source_records
                   (section_id,record_kind,record_key,identity_origin,external_record_id,key_registry_id,
                    update_policy,raw_payload,source_timezone,timezone_resolution,analysis_run_id)
                   VALUES (30,'ai_call_classification',%s,'derived',NULL,NULL,'A1',%s,'UTC','unknown',%s)
                   RETURNING record_id""",
                (record_key, Jsonb(payload), run_id),
            ).fetchone()
            record_id = int(row[0])
            columns.update({"record_id": record_id, "section_id": 30})
            names = list(columns)
            from psycopg import sql
            insert = sql.SQL("INSERT INTO public.src_30_summari_5_poluchaem_na_etape_ii_klassifika ({}) VALUES ({})").format(
                sql.SQL(",").join(sql.Identifier(name) for name in names),
                sql.SQL(",").join(sql.Placeholder() for _ in names),
            )
            self.conn.execute(insert, [columns[name] for name in names])
            self.conn.execute(
                """INSERT INTO public.analysis_outputs(analysis_run_id,record_id,output_role,result_key)
                   VALUES (%s,%s,'ai_classification',%s)""", (run_id, record_id, classification_hash))
            self.conn.execute(
                """UPDATE public.analysis_runs SET details=jsonb_set(coalesce(details,'{}'::jsonb),ARRAY['call_results',%s],%s,true),
                   input_tokens=coalesce(input_tokens,0)+%s, output_tokens=coalesce(output_tokens,0)+%s WHERE analysis_run_id=%s""",
                (call_id, Jsonb({"result": payload, "source_record_id": source_record_id, "saved_at": now.isoformat()}), input_tokens, output_tokens, run_id))
        return record_id

    def finish_run(self, run_id: int, *, status: str, details: dict[str, Any]) -> None:
        if status not in {"succeeded", "partial", "failed"}:
            raise ValueError("invalid analysis run status")
        self.conn.execute("UPDATE public.analysis_runs SET status=%s,completed_at=now(),details=coalesce(details,'{}'::jsonb)||%s WHERE analysis_run_id=%s",
                          (status, Jsonb(details), run_id))
