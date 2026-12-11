import unittest
from datetime import datetime, timezone
from math_layer.sales_data_adapter import _owner_at

class OwnerTests(unittest.TestCase):
    def test_owner_chain(self):
        at=datetime(2026,1,1,tzinfo=timezone.utc)
        later=datetime(2026,1,2,tzinfo=timezone.utc)
        deal={"f_027_id_otvetstvennogo_menedzhera":"b"}
        transfer={"f_085_data_i_vremya_izmeneniya_at":later,
                  "f_089_predydushchiy_otvetstvennyy_id":"a",
                  "f_090_novyy_otvetstvennyy_id":"b"}
        self.assertEqual(_owner_at(deal,[transfer],at),"a")
        self.assertIsNone(_owner_at(deal,[transfer],later))
        self.assertIsNone(_owner_at(deal,[transfer,transfer],at))
        self.assertIsNone(_owner_at(deal,[dict(transfer,f_090_novyy_otvetstvennyy_id="c")],at))
        self.assertIsNone(_owner_at(deal,[dict(transfer,f_089_predydushchiy_otvetstvennyy_id=None)],at))
