import unittest
from datetime import datetime, timezone
from math_layer.sales_fact_staging import FactBatch
from math_layer.sales_fact_dimensions import enrich_dimensions

class DimensionTests(unittest.TestCase):
    def test_rewind_and_missing_dictionary(self):
        at = datetime(2026,1,1,tzinfo=timezone.utc)
        later = datetime(2026,1,2,tzinfo=timezone.utc)
        batch = FactBatch(1, ({"deal_id":"d","event_type":"won","event_at":at,
                              "manager_id":"m","primary_service_id":"p"},),
                          ({"deal_id":"d","service_id":"p","service_role":"primary"},), {})
        args = dict(custom_by_deal={"d":{"f_043_napravlenie_uslug_id":"new"}},
                    history_by_deal={"d":[{"f_095_id_izmenennogo_polzovatelskogo_pol":"dir",
                        "f_085_data_i_vremya_izmeneniya_at":later,
                        "f_096_predydushchee_znachenie_polya_id":"old",
                        "f_097_novoe_znachenie_polya_id":"new"}]},
                    employees=[{"f_223_id_polzovatelya":"m","f_224_imya_i_familiya_polzovatelya":"Synthetic"}],
                    field_dictionary=[{"f_241_id_polya":f,"f_249_id_dopustimogo_znacheniya_polya":i,
                                       "f_250_nazvanie_dopustimogo_znacheniya_polya":n}
                                      for f,i,n in [("dir","old","Old direction"),("primary","p","Service")]],
                    field_ids={"service_direction":"dir","primary_service":"primary"})
        result=enrich_dimensions(batch,**args)
        self.assertEqual(result.events[0]["service_direction_id"],"old")
        self.assertEqual(result.events[0]["service_direction_name"],"Old direction")
        self.assertEqual(result.events[0]["manager_name"],"Synthetic")
        self.assertEqual(result.services[0]["service_name"],"Service")
        self.assertIsNone(result.events[0]["source_id"])
        self.assertIsNone(enrich_dimensions(batch,**{**args,"field_dictionary":[]}).events[0]["service_direction_id"])
