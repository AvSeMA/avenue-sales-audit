# ИИ-классификатор звонков Avenue

Реализация ядра ТЗ `AI_Classifier_TZ_Avenue_v1_1`: два смысловых уровня, строгая схема ответа, проверка цитат, фильтры OnlinePBX, маскирование текста, разрешение продающего типа по CRM-фактам, правило D1/D2, лимит бюджета и append-only запись результатов в существующие таблицы `analysis_runs`, `analysis_inputs`, `analysis_outputs`, `source_records` и раздел 30. Новые таблицы/колонки не создаются.

## Текущее ограничение интеграции

CLI принимает JSONL из проверенного адаптера источников. Такой адаптер для production связи Summari → amoCRM → OnlinePBX ещё не готов. В production Supabase сейчас загружены исходные Summari и OnlinePBX записи, но `source_records` не содержит records разделов 27–30 и 32; `field_registry` для раздела 30 помечен `verification_status=check`, `implementation_status=not_started`. Поэтому storage перед любыми платными запросами блокирует запись, а сам модуль нельзя использовать на боевой выборке до готовности адаптера и проверки полей.

Поля каждой JSONL строки: `source_record_id` (ID первичной строки Summari в `source_records`), `call_id`, `is_missed`, `call_summary`, `transcript_text`, `direction`, `manager_id`, `call_at`, `talk_time`, исторические поля CRM (`has_open_deal`, `has_successful_deal_350d`, `client_history_complete`, `days_until_cleaning` и др.). CLI передаёт модели только allowlisted контекст; исходные raw payload и персональные идентификаторы не входят в запрос.

## Проверка без платного вызова

```bash
python -m ai_classifier.app --input mapped_calls.jsonl --output dry-run.jsonl --from-date 2026-12-01 --to-date 2026-12-11 --allowed-manager-ids ID1,ID2
```

Dry-run не обращается к ProxyAPI и не пишет в базу. Пока тариф не указан явно, стоимость в dry-run выводится как неизвестная.

## Платная команда

Требует установленного `AI_CLASSIFIER_ENABLED=true`, `PROXY_API_KEY`, явных подтверждённых тарифов `AI_CLASSIFIER_INPUT_RUB_PER_M`/`AI_CLASSIFIER_OUTPUT_RUB_PER_M`, проверенного раздела 30, `DATABASE_URL`, подтверждённых OnlinePBX ID и бюджета. Каждый запуск требует `--budget-rub`, `--confirm-paid` и `--persist`:

```bash
AI_CLASSIFIER_ENABLED=true python -m ai_classifier.app --input mapped_calls.jsonl --classify --confirm-paid --persist --budget-rub 10 --limit 5 --allowed-manager-ids ID1,ID2
```

Команда не имеет расписания и не включает основной аудит или уведомления. Проверка лимита резервирует максимум по числу возможных попыток; системные ошибки останавливают текущий запуск. Модель зафиксирована как `openai/gpt-6.1-terra`; поддержка JSON Schema/параметров и тариф аккаунта должны быть проверены синтетическим запросом до платной выборки.

## Проверки

```bash
python -m compileall -q ai_classifier
python -m unittest discover -s ai_classifier/tests -v
```

Тесты локальные, без ProxyAPI и production DB. Для полной приёмки ещё нужны адаптер источников, независимый эталон на декабрьской выборке, проверка реального SDK/модели/тарифа, обработка retry/idempotency в integration-тестах и подключение аудита к актуальному `audit_eligible` результату.
