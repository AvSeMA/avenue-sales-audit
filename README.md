# Avenue Sales Audit

Сборщики данных amoCRM, Radist, Summari и OnlinePBX.

GitHub Actions uses `amocrm_collector_v0.9.zip` for the amoCRM collector package.

## amoCRM

Сбор amoCRM запускается вручную через GitHub Actions `Collect amoCRM from start date`; дата по умолчанию — `2026-11-01` в `Europe/Samara`. Сделки ограничены воронкой «Физ. отдел» (`379278`); клиентская база контактов загружается целиком.

Сборщик раскладывает API-страницы сразу в уже существующие таблицы `public.src_01`–`public.src_14` по `public.field_registry`. Он проверяет целевые таблицы до сбора и не создаёт схемы, таблицы или staging. Разделы `src_15` и `src_16` не меняются. Отдельный `map_app` выключен, поскольку утверждённая схема не содержит raw staging-таблицы. Детали — в `amocrm_collector/README_RU.md` и `amocrm_collector/MAP_FIELDS_RU.md`.

## Другие сборщики

- OnlinePBX хранит звонки и события в собственных целевых таблицах по правилам `onlinepbx_collector/MAP_FIELDS_RU.md`.
- Radist начинает с `2026-01-01` (Europe/Samara); `resume` продолжает неполные checkpoint.
- Полная загрузка amoCRM не выполняется автоматически; workflow запускается вручную.

## Проверки

- amoCRM: unit-тесты маппинга и фильтров на mock API/storage.
- Radist и OnlinePBX: unit-тесты на mock API/storage.
- Тесты не запускают внешние API и production-загрузки.
