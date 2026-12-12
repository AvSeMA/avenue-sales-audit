import unittest
from datetime import datetime, timezone, timedelta
from math_layer.sales_data_adapter import (_projected_service_ids_at, _validate_projected_history, SalesDataUnavailable)

class ProjectionSafetyTests(unittest.TestCase):
    def setUp(self):
        self.at=datetime(2026,11,1,tzinfo=timezone.utc)

    def test_text_service_is_unknown_not_empty(self):
        row={"projection_additional_present":True,"f_045_dopolnitelnye_uslugi":"fixture"}
        self.assertIsNone(_projected_service_ids_at(row,"f_045_dopolnitelnye_uslugi","projection_additional_present",deal_history=[],field_id="2302385",at=self.at))

    def test_explicit_enum_rewind(self):
        row={"projection_primary_present":True,"f_044_osnovnaya_usluga_id":"101"}
        event={"f_095_id_izmenennogo_polzovatelskogo_pol":"2302383","f_085_data_i_vremya_izmeneniya_at":self.at+timedelta(days=1),"f_096_predydushchee_znachenie_polya_id":"100","f_097_novoe_znachenie_polya_id":"101","projection_old_custom_present":True,"projection_new_custom_present":True}
        self.assertEqual(_projected_service_ids_at(row,"f_044_osnovnaya_usluga","projection_primary_present",deal_history=[event],field_id="2302383",at=self.at),["100"])
        event["f_097_novoe_znachenie_polya_id"]="999"
        self.assertIsNone(_projected_service_ids_at(row,"f_044_osnovnaya_usluga","projection_primary_present",deal_history=[event],field_id="2302383",at=self.at))

    def test_invalid_or_ambiguous_event_blocks(self):
        for row in ({"source_event_type":"lead_status_changed","projection_ambiguous":True},
                    {"source_event_type":"lead_status_changed","projection_ambiguous":False}):
            with self.assertRaises(SalesDataUnavailable):
                _validate_projected_history([row])

    def test_projected_stage_requires_pipeline(self):
        row={"source_event_type":"lead_status_changed","f_083_id_sobytiya_izmeneniya_sdelki":"fixture","f_084_id_sdelki":"5","f_085_data_i_vremya_izmeneniya_at":self.at,"f_088_novyy_etap_id":"142"}
        with self.assertRaises(SalesDataUnavailable):
            _validate_projected_history([row])
        row["f_099_novaya_voronka_id"]="379278"
        _validate_projected_history([row])
