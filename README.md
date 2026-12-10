# Avenue Sales Audit

Проект для сбора исходных данных из amoCRM, Radist, Summari и OnlinePBX, их сопоставления и аудита продаж.

## Состояние восстановления

В новый репозиторий добавлен архив доступной основы проекта: сборщик amoCRM версии 0.1, его тестовые файлы и техническая карта данных на 821 строку. Код сборщиков Radist, Summari и OnlinePBX в доступных материалах не найден; их нужно восстановить отдельно. Автоматические workflow, подключение к базе и загрузка данных пока не настроены и не запускались.

Архив исходников: [avenue_sales_audit_recovery.zip](avenue_sales_audit_recovery.zip). Секреты и пароли в архив не включены.

## Локальный запуск сборщика amoCRM

Требуется Python 3.11+. Скопируйте `amocrm_collector/.env.example` в `amocrm_collector/.env`, задайте URL аккаунта amoCRM, OAuth-токен с правами чтения и строку подключения новой PostgreSQL базы. Затем выполните:

```bash
python -m pip install -r amocrm_collector/requirements.txt
python -m amocrm_collector --mode full
```

Подробности по режимам, схеме и ограничениям API находятся в `amocrm_collector/README_RU.md` внутри архива.
