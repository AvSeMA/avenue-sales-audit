# Avenue Sales Audit

Проект для сбора и аудита данных продаж из amoCRM, Radist, Summari и OnlinePBX.

## Восстановленная основа v0.4

В [архиве v0.4](avenue_sales_audit_recovery_v0.4.zip) находятся сборщики amoCRM, Radist и OnlinePBX, тесты, документы карты данных и отчёт о соответствии. Сборщик OnlinePBX загружает историю по явно заданному диапазону, разбитому на окна до шести дней, сохраняет сырой JSON, выполняет upsert по UUID и продолжает с незавершённых окон.

Для OnlinePBX требуются секрет ONLINEPBX_API_KEY формата key_id:key, параметры базы и три утверждённых значения исключаемых линий в ONLINEPBX_EXCLUDED_LINES. Спецификация требует исключать три линии, но их значения в документах не указаны. Поля направления и менеджера не угадываются, пока их семантика не проверена. Записи аудио не скачиваются.

Сборщик Radist начинает с 01.01.2026 (Europe/Samara), режим resume продолжает checkpoint; сбор amoCRM ограничивает сделки воронкой «Физ. отдел» и сохраняет полный справочник контактов. Сборщик Summari и автоматические workflow ещё не восстановлены. Ни один полный сбор или запрос к production не запускался при подготовке версии 0.4.

## Проверки

- OnlinePBX: 12 unit-тестов на mock HTTP/fake storage.
- amoCRM и Radist: 32 unit-теста.
- compileall проходит для всех трёх сборщиков.

Запуск OnlinePBX: заполнить .env на основе onlinepbx_collector/.env.example, установить onlinepbx_collector/requirements.txt, затем задать --start YYYY-MM-DD --end YYYY-MM-DD. Подробности и ограничения — в onlinepbx_collector/README_RU.md и COLLECTOR_COMPLIANCE.md.
