import os
import unittest
from math_layer.sales_fact_staging import FactBatch
from math_layer.sales_fact_writer import write_staging_batch

@unittest.skipUnless(os.environ.get("P0_07_ISOLATED_PG") == "1", "isolated CI database required")
class WriterTests(unittest.TestCase):
    def test_retry_and_conflict(self):
        import psycopg
        with psycopg.connect() as conn:
            self.assertEqual(conn.info.dbname, "staging_test")
            batch = FactBatch(42, ({"deal_id":"synthetic"},), (), {"published":False})
            digest = write_staging_batch(conn,batch)
            self.assertEqual(digest,write_staging_batch(conn,batch))
            with self.assertRaises(ValueError):
                write_staging_batch(conn,FactBatch(42,(),(),{"published":False}))
            with conn.cursor() as cur:
                cur.execute("SELECT digest,count(*) FROM analytics.sales_fact_staging_batches WHERE data_version=42 GROUP BY digest")
                self.assertEqual(cur.fetchall(),[(digest,1)])
            conn.rollback()
            with self.assertRaises(Exception):
                write_staging_batch(conn,FactBatch(43,(),(),{}))
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM analytics.sales_fact_staging_batches WHERE data_version=43")
                self.assertEqual(cur.fetchone()[0],0)
