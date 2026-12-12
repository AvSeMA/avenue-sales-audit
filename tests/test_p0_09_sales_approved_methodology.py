import json
import unittest
from pathlib import Path
from datetime import datetime,timedelta
from decimal import Decimal
from math_layer.calculations import Period,SAMARA
from math_layer.sales_dashboard import SalesDeal,SalesStageEvent,compute_sales_dashboard
from math_layer.sales_fact_staging import prepare_facts
from math_layer.sales_methodology import classify_additional_services,STAGE_EVENT_MAP
from math_layer.sales_data_adapter import _projected_additional_text_at

class ApprovedMethodologyTests(unittest.TestCase):
    def setUp(self):
        self.at=datetime(2026,3,2,tzinfo=SAMARA)
        self.period=Period(self.at,self.at+timedelta(days=1))

    def deal(self,kinds,complete=True):
        return SalesDeal("test","379278",self.at-timedelta(days=2),"initial","123.45",
            events=tuple(SalesStageEvent(kind,self.at+timedelta(hours=i),f"owner{i}",f"event{i}") for i,kind in enumerate(kinds)),
            history_complete=complete)

    def test_cancellation_first_eligible_loss_only(self):
        deal=self.deal(["lost","booked","lost","booked","lost"])
        result=compute_sales_dashboard([deal],self.period,cancelled_mapping_confirmed=True)
        self.assertEqual(result.metrics[14].value,1)
        self.assertEqual(result.metrics[15].value,Decimal("123.45"))
        fact=next(f for f in result.event_facts if f.event_type=="cancelled")
        self.assertEqual(fact.responsible_id,"owner2")
        self.assertEqual(fact.source_event_id,"event2")
        self.assertFalse(fact.is_inferred)
        batch=prepare_facts([deal],version=1,history_start=datetime(2026,1,1,tzinfo=SAMARA),history_end=self.period.end,history_verified=True)
        self.assertEqual(sum(r["event_type"]=="cancelled" for r in batch.events),1)

    def test_loss_without_booking_and_loss_after_completion_not_cancelled(self):
        for kinds in (["lost"],["booked","completed","lost"],["booked","won","lost"],["booked"],["won","lost"],["cancelled"]):
            result=compute_sales_dashboard([self.deal(kinds)],self.period,cancelled_mapping_confirmed=True)
            self.assertEqual(result.metrics[14].value,0,kinds)

    def test_partial_history_not_zero(self):
        r=compute_sales_dashboard([self.deal(["booked","lost"],False)],self.period,cancelled_mapping_confirmed=True)
        self.assertIsNone(r.metrics[14].value)
        self.assertEqual(r.metrics[14].status,"incomplete")

    def test_exact_normalization_unique_ids_and_unknown(self):
        aliases={"Мытьё окон":"window","окна":"window","духовка":"oven"}
        self.assertEqual(classify_additional_services(["  ОКНА ; духовка","Мытьё окон"],aliases),["oven","window"])
        self.assertIsNone(classify_additional_services(["окна; неизвестно"],aliases))
        self.assertIsNone(classify_additional_services(["окна, духовка"],aliases))
        self.assertEqual(classify_additional_services([],aliases),[])
        with self.assertRaises(ValueError):
            classify_additional_services(["окна"],{"ОКНА":"1","окна":"2"})

    def test_historical_text_rewind_not_current_value(self):
        row={"projection_additional_present":True,"f_045_dopolnitelnye_uslugi":"[\"духовка\"]"}
        event={"f_095_id_izmenennogo_polzovatelskogo_pol":"2302385","f_085_data_i_vremya_izmeneniya_at":self.at+timedelta(hours=1),"f_096_predydushchee_znachenie_polya":"окна","f_097_novoe_znachenie_polya":"духовка","projection_old_custom_present":True,"projection_new_custom_present":True}
        aliases={"окна":"window","духовка":"oven"}
        self.assertEqual(_projected_additional_text_at(row,deal_history=[event],at=self.at,aliases=aliases),["window"])
        self.assertIsNone(_projected_additional_text_at(row,deal_history=[event],at=self.at,aliases={}))
        event["f_097_novoe_znachenie_polya"]="unrelated"
        self.assertIsNone(_projected_additional_text_at(row,deal_history=[event],at=self.at,aliases=aliases))

    def test_approved_registry_and_stage_ids(self):
        data=json.loads((Path(__file__).parents[1]/"docs/metrics/sales-registry-v1.0.0.json").read_text())
        self.assertEqual(data["approval_status"],"approved")
        self.assertEqual(data["version"],"1.0.0")
        self.assertEqual(len(data["metrics"]),37)
        self.assertTrue(all(m["status"]=="approved" and m["production_validation"]=="pending" for m in data["metrics"]))
        self.assertEqual({v:k for k,v in data["rules"]["stage_mapping"].items()},STAGE_EVENT_MAP)
