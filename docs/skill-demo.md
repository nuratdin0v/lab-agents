# Демонстрация Skill `webdev-quiz-questions`

Дата проверки: 2026-12-07.

Окружение:

- OpenCode `1.19.4`;
- модель `deepseek/deepseek-flash`;
- Python `3.12.3`.

## Расположение

Skill находится в репозитории:

```text
.opencode/skills/webdev-quiz-questions/
├── SKILL.md
└── validate_questions.py
```

Целевой файл для вопросов: `data/questions.json`.

## Регистрация Skill

Команда:

```sh
opencode debug skill
```

OpenCode видит Skill:

```text
name: webdev-quiz-questions
location: .opencode/skills/webdev-quiz-questions/SKILL.md
description: Следует использовать, когда нужно сгенерировать, обновить или проверить
демонстрационные вопросы по основам веб-разработки (HTML, CSS, HTTP, JavaScript,
Git, Databases) в JSON-файле data/questions.json.
```

## Демонстрационный запрос

Запрос выполнялся в отдельном процессе OpenCode с агентом `plan`, чтобы исключить
изменение файлов:

```sh
opencode run --agent plan --title 'Skill demo: webdev quiz' \
  'Не изменяй файлы. Используй Skill webdev-quiz-questions. Сгенерируй 18 демонстрационных вопросов: ровно по 3 на каждую тему HTML, CSS, HTTP, JavaScript, Git, Databases. В каждом вопросе ровно 4 варианта и ровно один correct: true. Выведи только валидный JSON в формате data/questions.json, без markdown-ограждений и без пояснений.'
```

По ходу выполнения агент вызвал инструмент `skill` для Skill
`webdev-quiz-questions`.

## Проверка результата

Сгенерированный JSON был передан валидатору через `/dev/stdin`, без создания
файла `data/questions.json`:

```sh
python3 .opencode/skills/webdev-quiz-questions/validate_questions.py /dev/stdin
```

Фактический результат:

```text
Валидация пройдена.
  HTML: 3
  CSS: 3
  HTTP: 3
  JavaScript: 3
  Git: 3
  Databases: 3
  Всего вопросов: 18
```

Код возврата: `0`.

## Пример сгенерированного вопроса

```json
{
  "id": "html-1",
  "topic": "HTML",
  "question": "Какой тег задаёт главный заголовок первого уровня?",
  "options": [
    { "text": "<h1>", "correct": true },
    { "text": "<head>", "correct": false },
    { "text": "<title>", "correct": false },
    { "text": "<header>", "correct": false }
  ],
  "explanation": "<h1> — главный заголовок первого уровня."
}
```

## Как сохранить результат в целевой файл

Повторить генерацию и сохранить только JSON-часть ответа в `data/questions.json`,
затем проверить:

```sh
python3 .opencode/skills/webdev-quiz-questions/validate_questions.py data/questions.json
```

Успех — код возврата `0` и сообщение «Валидация пройдена».

## Дополнительная проверка валидатора

```sh
python3 .opencode/skills/webdev-quiz-questions/validate_questions.py --self-test
```

Фактический результат:

```text
Self-test: OK
  Проверены: валидный набор и 3 негативных сценария
```

## Вывод

Skill зарегистрирован в OpenCode, был вызван агентом и сгенерировал JSON,
который прошёл валидацию. В рамках демонстрации файл `data/questions.json`
не создавался: проверка выполнена через `/dev/stdin`.
