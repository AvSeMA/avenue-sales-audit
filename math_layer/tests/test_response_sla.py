import unittest
from datetime import date, datetime, time, timedelta
from dataclasses import replace
from math_layer.response_sla import Calendar, DEFAULT_CALENDAR, Event, Link, SAMARA, build_episodes, message_kind, working_seconds, company_calendar, attempt_sla_flag


def at(day=7, hour=10, minute=0, second=0):
    return datetime(2026, 12, day, hour, minute, second, tzinfo=SAMARA)


class ResponseSlaTests(unittest.TestCase):
    cal = Calendar({d: ((time(9),time(18)),) for d in range(5)}, {date(2026,12,8): (), date(2026,12,9): ((time(9),time(12)),)}, True, date(2026,12,1), date(2026,12,31))
    def run_events(self, events, links=(), **kw):
        return build_episodes(events, links, **dict(dict(calendar=self.cal, as_of=at(10,18), data_version='synthetic-v1', coverage_status='complete'), **kw))
    def event(self, i, t, kind, stream='chat', channel='radist', manager=None):
        return Event(i,t,channel,stream,kind,manager)
    def test_calendar(self):
        for start,end,expected in [(at(6,23,30),at(7,9,5),300),(at(5),at(7,9,5),300),(at(7,23,30),at(9,9,5),300),(at(9,11,59),at(10,9,4),300),(at(7,8),at(7,8,59),0),(at(7,10),at(7,10,5,1),301)]:
            with self.subTest(start=start,end=end): self.assertEqual(working_seconds(start,end,self.cal),expected)
    def test_boundary_and_fraction(self):
        for seconds,status in [(300,'met'),(301,'breached'),(300.1,'breached')]:
            a=self.event(1,at(),'inbound'); b=self.event(2,at()+timedelta(seconds=seconds),'response',manager='m')
            self.assertEqual(self.run_events([a,b])[0]['sla_status'],status)
    def test_bot_and_series(self):
        flags={'f_026_priznak_avtomaticheskogo_soobshche':True,'f_027_priznak_massovoy_rassylki':False}
        self.assertEqual(message_kind(flags,'m','outbound'),'ignored')
        self.assertEqual(message_kind({},'m','outbound'),'uncertain')
        self.assertEqual(message_kind(dict(flags,f_026_priznak_avtomaticheskogo_soobshche=False),None,'outbound'),'uncertain')
        events=[self.event(1,at(),'inbound'),self.event(2,at(second=5),'ignored'),self.event(3,at(minute=1),'inbound'),self.event(4,at(minute=2),'inbound'),self.event(5,at(minute=5,second=1),'response',manager='m')]
        r=self.run_events(events); self.assertEqual(len(r),1); self.assertEqual(r[0]['working_seconds'],301)
    def test_callback_and_no_action(self):
        a=self.event(1,at(),'inbound','call','pbx'); b=self.event(2,at(minute=2),'attempt','call','pbx','m')
        r=self.run_events([a,b])[0]; self.assertEqual((r['sla_status'],r['attempt_status'],r['attempt_working_seconds']),('no_response','met',120)); self.assertIsNone(r['first_human_response_at'])
        self.assertEqual(self.run_events([a])[0]['attempt_status'],'no_response')
    def test_cross_channel(self):
        a=self.event(1,at(),'inbound'); b=self.event(2,at(minute=2),'response','call','pbx','m')
        self.assertEqual(self.run_events([a,b],[Link(1,2,'confirmed',True)])[0]['sla_status'],'met')
        r=self.run_events([a,b],[Link(1,2,'ambiguous')])[0]; self.assertEqual(r['sla_status'],'ambiguous_excluded'); self.assertEqual(r['coverage_status'],'incomplete')
        self.assertEqual(self.run_events([a,b],coverage_status='incomplete')[0]['sla_status'],'unknown')
    def test_unknown_and_pending(self):
        a=self.event(1,at(),'inbound'); b=self.event(2,at(minute=1),'uncertain'); c=self.event(3,at(minute=6),'response',manager='m')
        self.assertEqual(self.run_events([a,b,c])[0]['sla_status'],'unknown')
        self.assertEqual(self.run_events([a,c],calendar=DEFAULT_CALENDAR)[0]['coverage_status'],'incomplete')
        self.assertEqual(self.run_events([a],as_of=at(minute=5))[0]['sla_status'],'unknown')
        self.assertEqual(self.run_events([replace(a,channel_id='unknown')])[0]['sla_status'],'unknown')
    def test_dedup_and_cutoff(self):
        a=self.event(1,at(),'inbound'); b=self.event(2,at(minute=5),'response',manager='m')
        r=self.run_events([b,a,a],as_of=b.at); self.assertEqual(len(r),1); self.assertIsNone(r[0]['first_human_response_at'])
        self.assertEqual(self.run_events([b,a]),self.run_events([a,b]))
    def test_invalid_times(self):
        with self.assertRaises(ValueError): working_seconds(at().replace(tzinfo=None),at(),self.cal)
        with self.assertRaises(ValueError): working_seconds(at(minute=1),at(),self.cal)
    def test_phone_classifier(self):
        from math_layer.response_sla import call_kinds
        self.assertEqual(call_kinds(direction='outbound', manager_id='m', contacted=False, human_connection_verified=False), ('attempt',))
        self.assertEqual(call_kinds(direction='outbound', manager_id='m', contacted=True, human_connection_verified=None), ('attempt','uncertain'))
        self.assertEqual(call_kinds(direction='inbound', manager_id='m', contacted=True, human_connection_verified=True), ('inbound','response'))
    def test_one_call_two_events(self):
        a=self.event(1,at(),'inbound','call','pbx')
        b=self.event(2,at(minute=2),'attempt','call','pbx','m')
        c=self.event(2,at(minute=3),'response','call','pbx','m')
        r=self.run_events([a,b,c])[0]; self.assertEqual((r['attempt_working_seconds'],r['working_seconds']),(120,180))

    def test_owner_calendar_preview_and_gates(self):
        self.assertEqual(working_seconds(at(7,20),at(7,21),DEFAULT_CALENDAR),3600)
        self.assertEqual(working_seconds(at(12,9),at(12,10),DEFAULT_CALENDAR),3600)
        self.assertEqual(working_seconds(at(13,9),at(13,10),DEFAULT_CALENDAR),3600)
        self.assertFalse(DEFAULT_CALENDAR.approved)
        args=dict(valid_from=date(2026,12,1),valid_to=date(2026,12,31))
        weekends={5: ((time(9),time(21)),),6: ((time(9),time(21)),)}
        self.assertFalse(company_calendar(**args,overrides={},weekend_windows=weekends).approved)
        self.assertFalse(company_calendar(**args,overrides={},internal_calendar_confirmed=True).approved)
        self.assertFalse(company_calendar(**args,weekend_windows=weekends,internal_calendar_confirmed=True).approved)
        self.assertFalse(company_calendar(weekend_windows=weekends,internal_calendar_confirmed=True).approved)
        with self.assertRaises(ValueError): company_calendar(**args,overrides={},weekend_windows={5: weekends[5]})
        with self.assertRaises(ValueError): company_calendar(**args,overrides={date(2027,1,1): ()},weekend_windows=weekends)

    def test_owner_calendar_weekends_and_overrides(self):
        # Synthetic attestation only; actual company holidays are not known.
        cal=company_calendar(valid_from=date(2026,12,1),valid_to=date(2026,12,31),
            overrides={date(2026,12,14): (),date(2026,12,15): ((time(9),time(12)),)},
            weekend_windows={5: ((time(9),time(21)),),6: ((time(9),time(21)),)},internal_calendar_confirmed=True)
        self.assertTrue(cal.approved)
        for start,end,expected in [(at(11,20,59),at(12,9,4),300),
                (at(12,23,30),at(13,9,5),300),(at(13,23,30),at(15,9,5),300),
                (at(15,11,59),at(16,9,4),300),(at(7,20,55),at(7,21),300)]:
            with self.subTest(start=start,end=end): self.assertEqual(working_seconds(start,end,cal),expected)
        self.assertFalse(cal.covers(at(1),datetime(2027,1,1,tzinfo=SAMARA)))

    def test_f125_first_attempt_not_live_connection(self):
        a=self.event(1,at(),'inbound','call','pbx')
        b=self.event(2,at(minute=2),'attempt','call','pbx','m')
        c=self.event(2,at(minute=10),'response','call','pbx','m2')
        r=self.run_events([a,b,c])[0]
        self.assertEqual((r['attempt_sla_met'],r['attempt_status'],r['sla_status']), (True,'met','breached'))
        self.assertEqual((r['attempt_manager_id'],r['manager_id']),('m','m2'))
        self.assertIs(self.run_events([a,b])[0]['attempt_sla_met'],True)
        self.assertIsNone(self.run_events([a])[0]['attempt_sla_met'])
        self.assertIsNone(self.run_events([a,b],coverage_status='incomplete')[0]['attempt_sla_met'])
        self.assertIsNone(self.run_events([a,b],calendar=DEFAULT_CALENDAR)[0]['attempt_sla_met'])

    def test_f125_boundary(self):
        a=self.event(1,at(),'inbound','call','pbx')
        for seconds,expected in [(300,True),(301,False),(300.1,False)]:
            b=self.event(2,at()+timedelta(seconds=seconds),'attempt','call','pbx','m')
            self.assertIs(self.run_events([a,b])[0]['attempt_sla_met'],expected)
        for status in ('unknown','no_response','ambiguous_excluded'):
            self.assertIsNone(attempt_sla_flag('complete',status))
        for coverage in ('incomplete','unavailable','no_data'):
            self.assertIsNone(attempt_sla_flag(coverage,'breached'))
