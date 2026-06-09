# Спецификация публикации в Notion (CourseCraft AI)

Этот документ — детальное руководство для **этапа 5** (Notion Publisher) скилла `course-craft`.

---

## КРИТИЧЕСКИЕ ПРАВИЛА (из глобального CLAUDE.md)

1. **Ничего не удалять** в Notion ни при каких обстоятельствах. Никаких страниц, БД, блоков, файлов, комментариев.
2. **Вместо удаления — архивирование**: переводи устаревший материал в статус **"Архив"** в той же БД (цвет: gray).
3. **Любое изменение согласовывается** с пользователем перед публикацией.
4. **Не смешивать курсы** — каждый курс изолирован.
5. Перед обновлением — всегда сделать `GET` и убедиться, что не теряем данные.

---

## Технические настройки

### Headers для всех запросов

```
Authorization: Bearer ${NOTION_TOKEN}
Notion-Version: 2022-06-28
Content-Type: application/json
```

### Параметры из `.env`

| Переменная | Назначение |
|------------|------------|
| `NOTION_TOKEN` | Bearer-токен интеграции |
| `NOTION_PARENT_PAGE_ID` | ID родительской страницы (где создаются курсы) |
| `NAME_SPACE` | Method Claude / ZeroCoder — отображаемое имя |

---

## Структура страницы курса

```
<Название курса> [CourseCraft AI]  📚
│
├── 📋 Описание курса
│   └── (параграф с описанием)
│
├── (divider)
│
├── 📚 Модули
│   ├── 📖 Модуль 1: <Тема>  (link_to_page)
│   ├── 📖 Модуль 2: <Тема>  (link_to_page)
│   └── ...
│
├── (divider)
│
├── 🏆 Финальный проект
│   ├── (название)
│   ├── (описание)
│   └── Критерии оценки
│       ├── • критерий 1
│       └── • критерий 2
│
└── (divider)
│
└── 🛠 Материалы и инструменты
    ├── Материалы
    │   ├── • материал 1
    │   └── ...
    └── Инструменты
        ├── • инструмент 1
        └── ...
```

## Структура страницы модуля

```
Модуль <N>: <Тема>  📖
│
├── 🎯 Цель
│   └── (параграф)
│
├── 📌 Результаты
│   ├── • результат 1
│   ├── • результат 2
│   └── ...
│
├── 📋 Темы
│   ├── 1. урок 1
│   ├── 2. урок 2
│   └── ...
│
└── ⏱ Длительность и формат
    └── Тип: <тип> | Длительность: <часы>
```

---

## API: основные операции

### 1. Создание страницы курса

```http
POST /v1/pages
{
  "parent": {"page_id": "<NOTION_PARENT_PAGE_ID>"},
  "properties": {
    "title": {"title": [{"text": {"content": "<course_title> [CourseCraft AI]"}}]}
  },
  "icon": {"emoji": "📚"}
}
```

### 2. Создание страницы модуля (вложенная)

```http
POST /v1/pages
{
  "parent": {"page_id": "<course_page_id>"},
  "properties": {
    "title": {"title": [{"text": {"content": "Модуль 1: <Тема>"}}]}
  },
  "icon": {"emoji": "📖"}
}
```

### 3. Добавление блоков

```http
PATCH /v1/blocks/<block_id>/children
{
  "children": [<block_1>, <block_2>, ..., <block_N>]
}
```

**Лимит**: 100 блоков за запрос. Если блоков больше — разбивай на чанки.

### 4. Типы блоков

| Назначение | Type | Структура |
|-----------|------|-----------|
| Заголовок H2 | `heading_2` | `{"heading_2": {"rich_text": [{"type": "text", "text": {"content": "..."}}]}}` |
| Заголовок H3 | `heading_3` | `{"heading_3": {"rich_text": [{"type": "text", "text": {"content": "..."}}]}}` |
| Параграф | `paragraph` | `{"paragraph": {"rich_text": [...]}}` |
| Маркированный список | `bulleted_list_item` | `{"bulleted_list_item": {"rich_text": [...]}}` |
| Нумерованный список | `numbered_list_item` | `{"numbered_list_item": {"rich_text": [...]}}` |
| Разделитель | `divider` | `{"divider": {}}` |
| Ссылка на страницу | `link_to_page` | `{"link_to_page": {"type": "page_id", "page_id": "..."}}` |

Каждый блок должен начинаться с `"object": "block"`.

---

## Сценарий замены/обновления курса

Если пользователь просит обновить существующий курс:

1. **GET** старой страницы → сохраняем все блоки и свойства.
2. Создаём **новую страницу** с актуальной версией.
3. У **старой страницы**:
   - НЕ удаляем!
   - Переводим в статус "Архив" (если в БД есть такой свойство-select).
   - Или добавляем префикс `[АРХИВ]` в title.
4. После публикации делаем `GET` новой страницы и **верифицируем**, что все блоки на месте.

---

## Verification (обязательно)

После публикации:

1. `GET /v1/pages/<course_page_id>` → проверить, что страница создана.
2. `GET /v1/blocks/<course_page_id>/children` → проверить, что все верхнеуровневые блоки на месте.
3. Для каждого модуля `GET /v1/blocks/<module_page_id>/children` → проверить детали.
4. Если что-то отсутствует — **не пытаться "доделать через удаление"**. Сообщить пользователю.

---

## Обработка ошибок

| Ошибка | Действие |
|--------|----------|
| `401 Unauthorized` | Проверить `NOTION_TOKEN`. Сообщить пользователю. |
| `404 Not Found` (parent) | Проверить `NOTION_PARENT_PAGE_ID`. Убедиться, что интеграция имеет доступ. |
| `429 Rate limited` | Подождать (Notion возвращает `Retry-After`), повторить. |
| `400 Validation` | Не пытаться обойти — показать пользователю детали ошибки. |

**Никогда** не использовать DELETE-методы или `archived: true` для PATCH без явного разрешения пользователя.

---

## Пример полного запроса публикации (Python, notion-client)

```python
from notion_client import Client

client = Client(auth=os.environ["NOTION_TOKEN"])

# 1. Создаём страницу курса
course_page = client.pages.create(
    parent={"page_id": os.environ["NOTION_PARENT_PAGE_ID"]},
    properties={"title": {"title": [{"text": {"content": f"{title} [CourseCraft AI]"}}]}},
    icon={"emoji": "📚"},
)
course_id = course_page["id"]

# 2. Создаём страницы модулей
module_links = []
for mod in modules:
    mod_page = client.pages.create(
        parent={"page_id": course_id},
        properties={"title": {"title": [{"text": {"content": f"Модуль {mod['number']}: {mod['title']}"}}]}},
        icon={"emoji": "📖"},
    )
    # Добавляем блоки в страницу модуля (см. _create_module_page в core/notion_publisher.py)
    client.blocks.children.append(block_id=mod_page["id"], children=[...])
    module_links.append({"object": "block", "type": "link_to_page",
                         "link_to_page": {"type": "page_id", "page_id": mod_page["id"]}})

# 3. Добавляем блоки на страницу курса
client.blocks.children.append(block_id=course_id, children=[
    {"object": "block", "type": "heading_2",
     "heading_2": {"rich_text": [{"type": "text", "text": {"content": "📋 Описание курса"}}]}},
    # ... остальные блоки
    *module_links,
    # ... финальный проект и материалы
])

return course_page["url"]
```

См. полную реализацию: `core/notion_publisher.py`.
