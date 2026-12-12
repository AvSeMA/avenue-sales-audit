"""Regression at the typed SQL boundary, not just the intermediate mapper."""
import unittest
from datetime import datetime, date, timezone
from decimal import Decimal
from unittest.mock import Mock
from amocrm_collector.mapper import map_record
from amocrm_collector.mapper_storage import AmoCRMMapperStore, _doc_values, _projection_value, _date_pair

class TypedProjectionTests(unittest.TestCase):
    def payload(self, section, entity, raw, spec, types):
        table=f"src_{section:02d}_amocrm_fixture"
        store=object.__new__(AmoCRMMapperStore)
        store.section_tables={section:table}
        store.section_policy={section:"A2" if section==4 else "A1"}
        store.metadata={(section,n):mapping for n,mapping in spec.items()}
        store.table_types={(table,col):typ for col,typ in types.items()}
        store.conn=Mock()
        store.fill_missing=False
        store._find_existing_typed_record=Mock(return_value=None)
        store._ensure_source_record=Mock(return_value=701)
        store._reference_label=Mock(return_value=None)
        row=map_record(entity,raw).records[0]
        values={k:v for k,v in _doc_values(row,section).items() if k in spec}
        store._upsert(section,entity,row.external_id,values,raw)
        query,args=store.conn.execute.call_args.args
        statement=query.as_string()
        columns=[part.strip().strip('"') for part in statement.split("(",1)[1].split(")",1)[0].split(",")]
        return dict(zip(columns,args))

    def test_scalar_values_and_both_timestamp_columns(self):
        spec={22:{"value":"deal_id"},24:{"value":"budget"},25:{"value":"pipeline"},27:{"value":"manager"},30:{"timestamp":"created_at","date":"created_date"},40:{"value":"deleted"}}
        types={"deal_id":"text","budget":"numeric","pipeline":"text","manager":"text","created_at":"timestamp with time zone","created_date":"date","deleted":"boolean"}
        raw={"id":5,"price":0,"pipeline_id":379278,"responsible_user_id":9,"created_at":1793476800,"is_deleted":False}
        got=self.payload(2,"leads",raw,spec,types)
        self.assertEqual(got["budget"],Decimal("0"))
        self.assertEqual(got["pipeline"],"379278")
        self.assertEqual(got["manager"],"9")
        self.assertEqual(got["created_at"],datetime.fromtimestamp(1793476800,timezone.utc))
        self.assertIsNone(got["created_date"])
        self.assertIs(got["deleted"],False)

    def test_history_id_and_stage_reference_are_not_dropped(self):
        raw={"id":"ev-1","type":"lead_status_changed","entity_type":"lead","entity_id":5,"created_at":1793476800,"created_by":9,
             "value_before":[{"lead_status":{"id":10,"pipeline_id":379278}}],
             "value_after":[{"lead_status":{"id":142,"pipeline_id":379278}}]}
        spec={83:{"value":"event_id"},84:{"value":"deal_id"},85:{"timestamp":"event_at","date":"event_date"},86:{"value":"actor"},87:{"display_name":"old_name","reference_id":"old_stage"},88:{"display_name":"new_name","reference_id":"new_stage"}}
        types={col:"text" for m in spec.values() for col in m.values()}
        types.update(event_at="timestamp with time zone",event_date="date")
        got=self.payload(4,"events",raw,spec,types)
        self.assertEqual(got["event_id"],"ev-1")
        self.assertEqual(got["deal_id"],"5")
        self.assertEqual(got["old_stage"],"10")
        self.assertEqual(got["new_stage"],"142")
        self.assertIsNotNone(got["event_at"])
        self.assertNotIn("new_name",got)

    def test_service_labels_are_not_substituted_for_ids(self):
        raw={"id":5,"custom_fields_values":[{"field_id":2302383,"values":[{"value":"Cleaning","enum_id":101}]},{"field_id":2302385,"values":[{"value":"Extra","enum_id":201},{"value":"Unknown"}]}]}
        values=_doc_values(map_record("leads",raw).records[0],3)
        self.assertEqual(values[44]["reference_id"],["101"])
        self.assertIsNone(values[45]["reference_id"])
        self.assertIsNone(_projection_value("label","reference_id"))
        self.assertEqual(_projection_value(False,"value"),False)

    def test_explicit_date_only_is_not_invented_midnight(self):
        self.assertEqual(_date_pair("2026-11-01"),(None,date(2026,11,1)))
        self.assertEqual(_date_pair({"date":"2026-11-01"}),(None,date(2026,11,1)))
        self.assertEqual(_date_pair(1793476800),(datetime.fromtimestamp(1793476800,timezone.utc),None))

    def test_pipeline_status_keeps_parent_pipeline_id(self):
        raw={"id":142,"name":"Won","pipeline_id":379278}
        spec={230:{"value":"pipeline"},232:{"value":"stage"}}
        got=self.payload(12,"pipeline_statuses",raw,spec,{"pipeline":"text","stage":"text"})
        self.assertEqual(got["pipeline"],"379278")
        self.assertEqual(got["stage"],"142")

    def test_real_sale_field_value_shape_preserves_zero_and_decimal(self):
        raw={"id":"ev-2","type":"sale_field_changed","entity_type":"lead","entity_id":5,
             "created_at":1793476800,
             "value_before":[{"sale_field_value":{"sale":0,"sale_with_minor_units":0}}],
             "value_after":[{"sale_field_value":{"sale":125.25,"sale_with_minor_units":12525}}]}
        spec={83:{"value":"event_id"},91:{"value":"old_budget"},92:{"value":"new_budget"}}
        got=self.payload(4,"events",raw,spec,{"event_id":"text","old_budget":"numeric","new_budget":"numeric"})
        self.assertEqual(got["old_budget"],Decimal("0"))
        self.assertEqual(got["new_budget"],Decimal("125.25"))
