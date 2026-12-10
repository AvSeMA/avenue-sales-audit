# Avenue Sales Audit

Проект для сбора и аудита данных продаж из amoCRM, Radist, Summari и OnlinePBX.

## Восстановленная основа v0.5

В [архиве v0.5](avenue_sales_audit_recovery_v0.5.zip) находятся сборщики amoCRM, Radist и OnlinePBX, тесты, документы карты данных и отчёт о соответствии. Сборщик OnlinePBX загружает историю по явно заданному диапазону, разбитому на окна до шести дней, сохраняет сырой JSON, выполняет upsert по UUID и продолжает с незавершённых окон.

Для OnlinePBX по умолчанию исключаются линии `78462192121`, `79699992750`, `73412278095` по точному совпадению поля `gateway`. Направление и менеджер не угадываются, пока семантика источника не проверена; записи аудио не скачиваются.

Сборщик Radist начинает с 01.01.2026 (Europe/Samara), режим resume продолжает checkpoint; сбор amoCRM ограничивает сделки воронкой «Физ. отдел» и сохраняет полный справочник контактов. Сборщик Summari и автоматические workflow ещё не восстановлены. Ни один полный сбор или запрос к production не запускался при подготовке версии 0.5.

## Проверки

- OnlinePBX: 12 unit-тестов на mock HTTP/fake storage.
- amoCRM и Radist: 32 unit-теста.
- compileall проходит для всех трёх сборщиков.

Запуск OnlinePBX: заполнить `.env` на основе `onlinepbx_collector/.env.example`, установить `onlinepbx_collector/requirements.txt`, затем задать `--start YYYY-MM-DD --end YYYY-MM-DD`. Подробности и ограничения — в `onlinepbx_collector/README_RU.md` и `COLLECTOR_COMPLIANCE.md` внутри архива.
