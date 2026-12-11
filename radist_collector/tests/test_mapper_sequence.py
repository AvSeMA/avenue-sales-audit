from radist_collector.mapper import (
    _record_id_sequence_floor,
    _same_source_identity,
    map_chat_index_contact,
    map_message,
)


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


def test_message_keeps_timestamp_without_duplicate_calendar_date():
    mapped = map_message({"radist_message_id": "msg-1", "sent_at": "2026-11-01T10:00:00+04:00"})
    assert mapped["f_009_data_otpravki_at"].isoformat() == "2026-11-01T06:00:00+00:00"
    assert mapped["f_009_data_otpravki_date"] is None


def test_chat_index_maps_only_fields_supported_by_saved_radist_data():
    mapped = map_chat_index_contact({
        "contact_id": "contact-1",
        "contact_name": "Test contact",
        "chats": [
            {
                "connection_id": "81082",
                "phone": "+7 900 000-00-00",
                "username": "max_user",
                "profile_link": "https://max.example/profile",
                "source_chat_id": "max-chat-1",
            },
            {
                "connection_id": "76759",
                "username": "tg_user",
                "profile_link": "https://t.me/tg_user",
                "source_chat_id": "tg-chat-1",
            },
        ],
    })

    assert mapped["f_028_id_kontakta_radist"] == "contact-1"
    assert mapped["f_029_imya_kontakta_radist"] == "Test contact"
    assert mapped["f_030_telefon_kontakta_radist_original"] is None
    assert mapped["f_031_telefon_iz_chata_radist_original"] == "+7 900 000-00-00"
    assert mapped["f_032_telegram_user_id"] is None
    assert mapped["f_033_telegram_username"] == "tg_user"
    assert mapped["f_034_max_user_id"] is None
    assert mapped["f_035_ssylka_na_sotsialnyy_profil"] == "https://t.me/tg_user"
    assert len(mapped["f_036_spisok_chatov_klienta"]) == 2


def test_chat_index_does_not_invent_contact_id():
    assert map_chat_index_contact({"contact_name": "No ID", "chats": []}) is None
