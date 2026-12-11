# ИИ-классификатор звонков Avenue

Реализация ядра ТЗ `AI_Classifier_TZ_Avenue_v1_1`: два смысловых уровня, строгая схема ответа, проверка цитат, фильтры OnlinePBX, маскирование текста, разрешение продающего типа по CRM-фактам, правило D1/D2, лимит бюджета и append-only запись результатов в существующие таблицы `analysis_runs`, `analysis_inputs`, `analysis_outputs`, `source_records` и раздел 30. Новые таблицы/колонки не создаются.

## Production adapter и ограничения подключения

Есть read-only адаптер `source_adapter.py` для точного маппинга разделов 26–29. Он связывает Summari с amoCRM по `note_id`, затем с OnlinePBX по UUID, и читает историю/правила из разделов 27 и 29. Совпадения по телефону, времени, имени или ответственному сделки не используются. Адаптер требует одну запись на звонок и блокирует неполные связи. CLI можно запускать через `--from-supabase`; источник открывается только на чтение.

Production Supabase пока не готов к выборке: `source_records` содержит Summari (раздел 26) и OnlinePBX (раздел 33), но не записи классификационного контура 27–30. Поля раздела 30 в `field_registry` всё ещё помечены `verification_status=check`, `implementation_status=not_started`. Поэтому данный адаптер сейчас вернёт неполный контекст, а `PostgresStore` блокирует платную запись до принятия полей. Код не меняет production-схему и не запускает сборщики.

Перед запуском dry-run можно выполнить агрегированный preflight через GitHub Actions → `AI classifier source preflight`. Workflow выполняет только SELECT в сессии PostgreSQL с `default_transaction_read_only=on`, выводит количества звонков/связей и статусы раздела 30 без текстов, телефонов, ID звонков или содержимого CRM. Если проверка находит неполные карты или непринятые поля, workflow завершается кодом 2; это ожидаемый блокирующий сигнал, а не ошибка данных.

Поля каждой JSONL строки: `source_record_id` (ID первичной строки Summari в `source_records`), `call_id`, `is_missed`, `call_summary`, `transcript_text`, `direction`, `manager_id`, `call_at`, `talk_time`, исторические поля CRM (`has_open_deal`, `has_successful_deal_350d`, `client_history_complete`, `days_until_cleaning` и др.). CLI передаёт модели только allowlisted контекст; исходные raw payload и персональные идентификаторы не входят в запрос.

## Проверка без платного вызова

```bash
python -m ai_classifier.app --input mapped_calls.jsonl --output dry-run.jsonl --from-date 2026-12-01 --to-date 2026-12-11 --allowed-manager-ids ID1,ID2
```

Dry-run не обращается к ProxyAPI и не пишет в базу. Пока тариф не указан явно, стоимость в dry-run выводится как неизвестная.

Read-only проверка production-карт:

```bash
DATABASE_URL=... python -m ai_classifier.app --from-supabase --output dry-run.jsonl --from-date 2026-12-01 --to-date 2026-12-11 --allowed-manager-ids ID1,ID2
```

Пока разделы 27–29 не заполнены и проверены, команда должна показать заблокированные кандидаты и не отправляет платные запросы.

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

Тесты локальные, без ProxyAPI и production DB. Для полной приёмки ещё нужны заполнение и проверка маппингов 27–29, независимый эталон на декабрьской выборке, проверка реального SDK/модели/тарифа, integration-проверки retry/idempotency и потребитель актуального `audit_eligible` результата в основном аудите. В текущем репозитории отдельный исполнитель основного аудита не обнаружен; классификатор не включает расписания, аудит или уведомления.
