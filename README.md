# Avenue Sales Audit

Проект для сбора и аудита данных продаж из amoCRM, Radist, Summari и OnlinePBX.

## Восстановленная основа

В [архиве v0.3](avenue_sales_audit_recovery_v0.3.zip) входят доступный сборщик amoCRM, новый GET-only сборщик Radist API v2, тесты и два документа карты данных. Radist реализован по официальным API-схеме и документации: чат-index с cursor, сообщения с временной пагинацией, карточки контактов и профили мессенджеров. Начальная дата Radist — 01.01.2026 (Europe/Samara). Режим resume продолжает checkpoint; режим incremental перечитывает 24 часа с перекрытием. Полная начальная загрузка не запускалась.

Сборщики Summari и OnlinePBX и автоматические workflow в этом пакете пока не восстановлены. Код создает изолированную схему radist_raw только при запуске сборщика. Ни один внешний сбор или запись в production БД во время подготовки версии 0.3 не выполнялись.

## Проверки

- amoCRM: 17 локальных unit-тестов проходят.
- Radist: 15 локальных unit-тестов на mock-транспорте и fake storage проходят.
- compileall проходит для обоих пакетов.

Проверка полей, режимов и ограничений: COLLECTOR_COMPLIANCE.md и radist_collector/FIELD_MAP_RU.md.

## Локальный запуск

Установите зависимости соответствующего пакета и заполните .env на основе его .env.example.

Установка Radist: python -m pip install -r radist_collector/requirements.txt

Обычный запуск с продолжением: python -m radist_collector.app --mode resume

Подробности API, checkpoint, лимитов и переменных окружения — в radist_collector/README_RU.md.

Не запускайте режим initial, если не требуется полная первичная история от 01.01.2026.

Секреты и пароли в репозитории и архиве отсутствуют.
