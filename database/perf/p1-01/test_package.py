import json
import unittest
from pathlib import Path
from benchmark import check_host, p95, parse_plans, NAMES

ROOT = Path(__file__).resolve().parent

class PackageTests(unittest.TestCase):
    def test_p95(self):
        self.assertEqual(p95(list(range(1, 31))), 29)
        self.assertEqual(p95([3]), 3)
        with self.assertRaises(ValueError):
            p95([])
    def test_host_guard(self):
        env = dict(PGHOST="stage.example.invalid", P1_STAGING_HOST="stage.example.invalid",
                   PGDATABASE="postgres", PGUSER="tester")
        check_host(env)
        for changes in ({"PGHOST":"db.yhiigmcaejbkeqprzyvi.supabase.co"},
                        {"PGSERVICE":"production"}, {"PGHOSTADDR":"192.0.2.1"},
                        {"PGUSER":"postgres.yhiigmcaejbkeqprzyvi"},
                        {"PGDATABASE":"host=production dbname=postgres"},
                        {"PGHOST":"pooler.example.invalid","P1_STAGING_HOST":"pooler.example.invalid"}):
            with self.assertRaises(ValueError):
                check_host({**env, **changes})
    def test_plan_parser(self):
        mock = "\n".join(n + "\n" + json.dumps([{"Execution Time": 1.0}]) for n in NAMES)
        self.assertEqual(len(parse_plans(mock)), 10)
        with self.assertRaises(ValueError):
            parse_plans(mock.replace(NAMES[0], "unexpected", 1))
    def test_sql_read_only(self):
        for name in ("01_inventory.sql", "02_plans.sql"):
            text = (ROOT / name).read_text()
            self.assertIn("BEGIN READ ONLY;", text)
            self.assertTrue(text.rstrip().endswith("ROLLBACK;"))
    def test_migration_disabled(self):
        text = (ROOT / "20261212_index_candidates.sql").read_text()
        self.assertTrue(all(not l.strip() or l.lstrip().startswith("--") for l in text.splitlines()))
        self.assertEqual(text.count("-- CREATE INDEX CONCURRENTLY"), 8)
        self.assertEqual(text.count("-- DROP INDEX CONCURRENTLY"), 8)

if __name__ == "__main__":
    unittest.main()
