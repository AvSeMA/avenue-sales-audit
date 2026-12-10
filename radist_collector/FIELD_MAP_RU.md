# Поля Radist в выходе сборщика

Источник истины — разделы Radist в `Техническая_спецификация_карты_данных_v0.1.md` и `Единый_перечень_данных_по_источникам.md`. `mapped` содержит только поля, которые можно подтвердить по API ответу. Полный JSON API находится в `raw`.

| № перечня | Поле документа | Ключ `mapped` | Источник API |
|---:|---|---|---|
| 1 | ID сообщения Radist | `radist_message_id` | `message.message_id` |
| 2 | ID сообщения в мессенджере | `messenger_message_id` | `message.source_message_id` |
| 3 | ID сообщения amoCRM | `amocrm_message_id` | только если поле присутствует в payload; API v2 не гарантирует |
| 4 | ID чата Radist | `radist_chat_id` | `chat.chat_id` из inbox (передаётся также как параметр GET сообщений) |
| 5 | ID чата в мессенджере | `messenger_chat_id` | `chat.source_chat_id`; fallback `message.chat_id` из ответа Radist |
| 6–8 | ID/название подключения, мессенджер | `radist_connection_id`, `connection_name`, `messenger_type` | `chat.connection_id` + список connections (`id`, `name`, `type`) |
| 9–10 | Дата и время отправки | `sent_at`, `sent_date_samara`, `sent_time_samara` | `message.created_at`; дата/время отдельно производятся в `Europe/Samara` |
| 11–13 | Направление, текст, тип | `direction`, `message_text`, `message_type` | `message.direction`, `message.text.text`, `message.message_type` |
| 14–15 | Время доставки/прочтения | `delivered_at`, `read_at` | одноимённые поля сообщения |
| 16 | ID сообщения-родителя | `reply_to_message_id` | `reply_to.message_id` / `reply_to.source_message_id` |
| 17–20 | Наличие изображения/документа/видео/голосового | `has_image`, `has_document`, `has_video`, `has_voice` | наличие структур `image`, `file`, `video`, `voice` (`null` при отсутствии ключа API) |
| 21–24 | Имя/размер/подпись/URL вложения | `attachment_name`, `attachment_size`, `attachment_caption`, `attachment_url` | объект вложения; полный payload сохраняется в `raw` |
| 25 | Ошибка отправки | `send_error` | `error_at`, `error_type`, `error_text` |
| 26–27 | Автоматическое сообщение / массовая рассылка | `is_automated`, `is_broadcast` | `null`: вычисляются последующим слоем |
| 28–31 | ID/имя/телефон контакта и телефон чата | `radist_contact_id`, `radist_contact_name`, `radist_contact_phone`, `chat_phone` | inbox, карточка контакта (`phones[].value`) и объект чата |
| 32–35 | Telegram/MAX ID, username, ссылка | `telegram_user_id`, `telegram_username`, `max_user_id`, `social_profile_link` | `social_profiles[].social_profile_type`, `user_id`, `username`, `profile_link`; ссылка чата как доступный fallback |
| 36 | Список чатов клиента | `client_chats` | `contact.chats` из inbox/карточки; массив целиком также в `raw` |
| 37–46 | Связь с контактом amoCRM и результаты сопоставления | не заполняются | выполняются отдельным слоем объединения с amoCRM; телефон хранится оригинальным |
| 47–50 | ID, внешний ID, имя, User ID автора Radist | `author_id`, `author_external_id`, `author_name`, `author_user_id` | одноимённые ключи `message.author` |
| 51–59 | Автор/ответственный amoCRM и достоверность | не заполняются | события и справочники amoCRM + отдельный алгоритм сопоставления |
| 60–218 | Беседы amoCRM, сделки, состояние на момент сообщения, интервалы, смысловые диалоги, аудит | не заполняются сборщиком Radist | другие источники, сопоставление/расчёт/ИИ по правилам общего документа |

Статусы пропущенных источником полей не заменяются фиктивными значениями. Если API дал явный `null` в media-поле, соответствующий признак может быть `false`; если самого ключа в payload нет, признак остаётся `null`.
