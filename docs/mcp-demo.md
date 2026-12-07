# Демонстрация MCP-сервера Context7

Дата проверки: 2026-12-07.

Окружение:

- OpenCode `1.19.4`;
- модель `deepseek/deepseek-flash`;
- Python `3.12.3`.

## Конфигурация

MCP-сервер настроен в `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "deepseek/deepseek-flash",
  "mcp": {
    "servers": {
      "context7": {
        "type": "remote",
        "url": "https://mcp.context7.com/mcp"
      }
    }
  }
}
```

Секретов в конфигурации нет. Context7 подключился без дополнительной авторизации.

## Проверка подключения

Команда:

```sh
opencode mcp list
```

Фактический результат:

```text
✓ context7 connected
  https://mcp.context7.com/mcp

1 server(s)
```

## Демонстрационный запрос

Запрос выполнялся в отдельном процессе OpenCode, чтобы новый конфиг был прочитан.
Формат `json` использовался, чтобы зафиксировать вызовы инструментов:

```sh
opencode run --format json \
  'Не изменяй файлы. Через MCP-сервер context7 найди документацию Django по ModelForm и верни 3 коротких факта со ссылками. Если context7 недоступен, честно скажи об этом.'
```

## Что произошло

Агент использовал инструменты MCP:

- `context7_resolve-library-id` — статус `completed`;
- `context7_query-docs` — статус `completed`.

Полученный ответ (сокращённо):

1. `ModelForm` генерирует поля формы из модели; во внутреннем `Meta` обязательны
   `model` и один из `fields` / `exclude`.
2. `save()` создаёт новый объект, а при передаче `instance=` обновляет существующий;
   `commit=False` возвращает несохранённый объект.
3. Параметры `widgets`, `labels`, `help_texts`, `error_messages`, `field_classes`
   переопределяют поля, но игнорируются для декларативно объявленных полей.

Источники в ответе:

- <https://docs.djangoproject.com/en/6.1/topics/forms/modelforms/>
- <https://docs.djangoproject.com/en/6.1/ref/forms/models/>

## Вывод

MCP-сервер Context7 подключён, доступен агенту и реально использовался для
получения документации. Текущая открытая TUI-сессия OpenCode может не видеть
новый MCP-сервер до перезапуска.

## Как повторить

```sh
opencode mcp list
opencode run --format json \
  'Не изменяй файлы. Через MCP-сервер context7 найди документацию Django по ModelForm и верни 3 коротких факта со ссылками. Если context7 недоступен, честно скажи об этом.'
```
