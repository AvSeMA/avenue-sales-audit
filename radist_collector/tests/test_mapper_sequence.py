from radist_collector.mapper import _record_id_sequence_floor, _same_source_identity


def test_sequence_floor_advances_past_legacy_typed_ids():
    assert _record_id_sequence_floor(152_982, True, None, [153_026, 41_043, 145_305]) == 153_026


def test_sequence_floor_keeps_ahead_sequence_value():
    assert _record_id_sequence_floor(200_000, True, 152_000, [153_026]) == 200_000


def test_uncalled_sequence_uses_existing_records():
    assert _record_id_sequence_floor(1, False, 50, [75, None]) == 75


def test_empty_uncalled_sequence_stays_at_zero_floor():
    assert _record_id_sequence_floor(1, False, None, [None]) == 0


def test_same_source_parent_must_match_section_kind_and_key():
    assert _same_source_identity(17, "radist_message", "msg-1", 17, "radist_message", "msg-1")
    assert not _same_source_identity(3, "leads", "leads:123", 17, "radist_message", "msg-1")
    assert not _same_source_identity(17, "radist_message", "msg-2", 17, "radist_message", "msg-1")
