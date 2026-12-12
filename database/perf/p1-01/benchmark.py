"""Repeat read-only EXPLAINs on an explicitly confirmed isolated staging host."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PROD = "yhiigmcaejbkeqprzyvi"
NAMES = (
    "p1_sr_section_updated_idx", "p1_sr_section_external_idx",
    "p1_versions_record_captured_idx", "p1_links_from_relation_status_idx",
    "p1_events_version_date_type_idx", "p1_events_version_manager_date_idx",
    "p1_events_version_deal_type_idx", "p1_mart_version_date_idx",
    "services_pk", "reverse_links",
)
PARAMS = (
    "section", "from_ts", "to_ts", "external_id", "record_id", "relation",
    "status", "version", "from_date", "to_date", "event_type", "manager",
    "deal", "sales_event_id",
)
INTS = {"section", "record_id", "version", "sales_event_id"}

def check_host(env):
    host = env.get("PGHOST", "")
    if (not host or host != env.get("P1_STAGING_HOST") or "," in host
            or host.startswith("/") or "pooler" in host.lower()
            or any(env.get(k) for k in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"))
            or any(PROD in env.get(k, "").lower()
                   for k in ("PGHOST", "PGDATABASE", "PGUSER", "P1_STAGING_HOST"))
            or not env.get("PGDATABASE") or not env.get("PGUSER")
            or "://" in env.get("PGDATABASE", "") or "=" in env.get("PGDATABASE", "")):
        raise ValueError("Unconfirmed staging connection; refusing to run")

def p95(values):
    if not values:
        raise ValueError("No samples")
    return sorted(values)[math.ceil(.95 * len(values)) - 1]

def parse_plans(raw):
    result = {}
    decoder = json.JSONDecoder()
    raw = raw.strip()
    for name in NAMES:
        label, sep, rest = raw.partition("\n")
        if not sep or label.strip() != name:
            raise ValueError("Missing or unexpected plan label")
        obj, end = decoder.raw_decode(rest.lstrip())
        if not isinstance(obj, list) or len(obj) != 1:
            raise ValueError("Invalid EXPLAIN JSON")
        result[name] = obj[0]
        if "Execution Time" not in result[name]:
            raise ValueError("Missing execution time")
        raw = rest.lstrip()[end:].strip()
    if raw:
        raise ValueError("Unexpected trailing output")
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("before", "after"), required=True)
    parser.add_argument("--params", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    check_host(os.environ)
    if args.runs < 30:
        raise ValueError("At least 30 measured runs required")
    params = json.loads(args.params.read_text())
    if set(params) != set(PARAMS):
        raise ValueError("Wrong parameter names")
    if any(type(params[k]) is not int for k in INTS):
        raise ValueError("Numeric parameters must be integers")
    if any(not isinstance(params[k], str) for k in set(PARAMS) - INTS):
        raise ValueError("Text parameters must be strings")
    command = ["psql", "-X", "-qAt", "-w", "-v", "ON_ERROR_STOP=1"]
    for k in PARAMS:
        command += ["-v", f"{k}={params[k]}"]
    command += ["-f", str(ROOT / "02_plans.sql")]
    samples = {n: [] for n in NAMES}
    first = {}
    for i in range(args.runs + 3):
        proc = subprocess.run(command, text=True, capture_output=True, timeout=650)
        if proc.returncode:
            raise RuntimeError(f"psql exit {proc.returncode}; inspect securely on staging")
        plans = parse_plans(proc.stdout)
        if i >= 3:
            if not first:
                first = plans
            for n in NAMES:
                samples[n].append(plans[n]["Execution Time"])
    result = {"phase": args.phase, "warmups": 3, "runs": args.runs,
              "p95_method": "nearest_rank; PostgreSQL execution time in ms",
              "queries": {n: {"p95_ms": p95(samples[n]), "samples_ms": samples[n],
                              "first_measured_plan": first[n]} for n in NAMES}}
    # Output can contain filter literals: use synthetic IDs only and keep it private.
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print an exception containing a DSN, query parameters, or credentials.
        print(f"Benchmark failed ({type(exc).__name__})", file=sys.stderr)
        sys.exit(1)
