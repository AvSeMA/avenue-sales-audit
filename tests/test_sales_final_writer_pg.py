import os
import unittest
from datetime import datetime
from math_layer.calculations import SAMARA
from math_layer.sales_dashboard import SalesDeal, SalesStageEvent, SalesService
from math_layer.sales_fact_staging import prepare_facts, FactBatch
from math_layer.sales_final_fact_writer import write_final_facts

@unittest.skipUnless(os.getenv("P0_07_ISOLATED_PG")=="1","isolated CI only")
class FinalWriterTests(unittest.TestCase):
    def test_write_retry_versions_and_rollback(self):
        import psycopg
        start=datetime(2026,1,1,tzinfo=SAMARA)
        end=datetime(2026,2,1,tzinfo=SAMARA)
        deal=SalesDeal("synthetic","379278",start,"m","100.00",
            events=(SalesStageEvent("won",start,"m","e"),),
            services_at_first_won=(SalesService("p","primary"),SalesService("a","additional")),
            service_snapshot_complete=True)
        args=dict(history_start=start,history_end=end,history_verified=True)
        with psycopg.connect() as conn:
            b=prepare_facts([deal],version=1,**args)
            self.assertEqual(write_final_facts(conn,b),write_final_facts(conn,b))
            write_final_facts(conn,prepare_facts([deal],version=2,**args))
            with conn.cursor() as cur:
                cur.execute("SELECT count(*),sum(current_budget) FROM analytics.fact_sales_events WHERE data_version=1 AND event_type='won'")
                self.assertEqual(cur.fetchone(),(1,100))
                cur.execute("SELECT count(*) FROM analytics.fact_sale_services s JOIN analytics.fact_sales_events e USING(sales_event_id,deal_id) WHERE e.data_version=1")
                self.assertEqual(cur.fetchone()[0],2)
                cur.execute("SELECT published_version FROM analytics.sales_publication_state WHERE state_id=1")
                self.assertEqual(cur.fetchone()[0],0)
            conn.rollback()
            bad=prepare_facts([deal],version=3,**args)
            children=list(bad.services)
            children[-1]=dict(children[-1],service_role="invalid")
            with self.assertRaises(psycopg.errors.CheckViolation):
                write_final_facts(conn,FactBatch(3,bad.events,tuple(children),bad.coverage))
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM analytics.fact_sales_events WHERE data_version=3")
                self.assertEqual(cur.fetchone()[0],0)
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute("UPDATE analytics.sales_publication_state SET published_version=1 WHERE state_id=1")
            conn.commit()
            with self.assertRaises(ValueError):
                write_final_facts(conn,b)
