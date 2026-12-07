# Лабораторная: Тренажёр по основам веб-разработки

Веб-приложение для подготовки к экзамену по основам веб-разработки.
Вопросы демонстрационные и не являются официальными материалами какого-либо
экзамена или курса.

## Текущий статус

Этап «На 4» — первая (свободная) версия приложения — реализован.

Сейчас реализованы каркас, доменные модели, импорт демо-вопросов и полный
сценарий прохождения теста:

- Django-проект `config`;
- Django-приложение `quiz`;
- подключение к PostgreSQL через переменные окружения;
- запуск Django и PostgreSQL через Docker Compose;
- адаптивная главная страница;
- модели `Topic`, `Question`, `AnswerOption`;
- управление моделями в Django Admin с inline-валидацией вариантов;
- демонстрационные вопросы в `data/questions.json`;
- транзакционная идемпотентная команда `seed_questions`;
- выбор темы и количества вопросов на главной странице;
- запуск теста и случайная выборка вопросов без повторов;
- страница текущего вопроса с четырьмя вариантами ответа;
- обработка ответа и обратная связь с пояснением;
- переход между вопросами;
- завершение теста и страница результатов;
- повторное прохождение теста.

История попыток не сохраняется. Valkey в первую версию не добавляется.

## Стек

- Python 3.12;
- Django 5.2 LTS;
- PostgreSQL 16;
- Docker Compose;
- Django Templates и CSS без frontend-фреймворков.

## Быстрый старт

1. Создайте локальный `.env` из шаблона:

   ```sh
   cp .env.example .env
   ```

2. Заполните в `.env` обязательные значения:

   - `DJANGO_SECRET_KEY` — стойкое случайное значение;
   - `POSTGRES_PASSWORD` — пароль локальной базы данных.

   Пример генерации `DJANGO_SECRET_KEY`:

   ```sh
   python3 -c "import secrets; print(secrets.token_urlsafe(50))"
   ```

3. Соберите образ и запустите контейнеры:

   ```sh
   docker compose build
   docker compose up -d
   ```

4. Примените миграции:

   ```sh
   docker compose exec web python manage.py migrate
   ```

5. Импортируйте демонстрационные вопросы:

   ```sh
   docker compose exec web python manage.py seed_questions
   ```

6. Откройте приложение:

   <http://localhost:8000/>

## Проверка

```sh
python3 .opencode/skills/webdev-quiz-questions/validate_questions.py data/questions.json
docker compose config --quiet
docker compose ps
docker compose exec web python manage.py check --database default
docker compose exec web python manage.py showmigrations
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py seed_questions
docker compose exec web python manage.py test quiz
curl -I http://localhost:8000/
```

## Структура

```text
.
├── AGENTS.md
├── README.md
├── .env.example
├── .gitignore
├── manage.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── docker-compose.yml
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── data/
│   └── questions.json
├── quiz/
│   ├── admin.py
│   ├── apps.py
│   ├── forms.py
│   ├── models.py
│   ├── management/commands/seed_questions.py
│   ├── migrations/
│   ├── tests/
│   ├── urls.py
│   ├── views.py
│   ├── static/quiz/style.css
│   └── templates/quiz/
│       ├── base.html
│       ├── home.html
│       ├── question.html
│       └── result.html
├── .opencode/skills/webdev-quiz-questions/
└── docs/
```

## Демонстрационные данные и импорт

Демонстрационные вопросы находятся в `data/questions.json`:

- 6 тем;
- по 20 вопросов на тему;
- всего 120 вопросов и 480 вариантов ответа.

Проверка файла:

```sh
python3 .opencode/skills/webdev-quiz-questions/validate_questions.py data/questions.json
```

Импорт в PostgreSQL:

```sh
docker compose exec web python manage.py seed_questions
```

Команда по умолчанию читает `data/questions.json`. Можно указать другой файл:

```sh
docker compose exec web python manage.py seed_questions --path /app/path/to/questions.json
```

Импорт:

- выполняется в одной транзакции;
- проверяет JSON до записи;
- идемпотентен: повторный запуск обновляет данные, а не создаёт дубликаты;
- не удаляет вопросы, которых нет в JSON;
- заменяет варианты ответа у импортируемых вопросов.

## Модели и Django Admin

### Topic

Тема вопросов.

- `name` — уникальное название;
- `slug` — уникальный slug;
- `description` — необязательное описание;
- `sort_order` — порядок вывода, по умолчанию `0`.

### Question

Вопрос, привязанный к одной теме.

- `topic` — тема;
- `external_id` — уникальный внешний идентификатор;
- `text` — текст вопроса;
- `explanation` — необязательное пояснение;
- `is_active` — признак активности.

### AnswerOption

Вариант ответа, привязанный к вопросу.

- `question` — вопрос;
- `text` — текст варианта;
- `is_correct` — признак правильного ответа;
- `sort_order` — порядок отображения.

### Django Admin

В админке доступны темы и вопросы. Варианты ответа редактируются inline.

Для каждого вопроса действует проверка:

- ровно 4 варианта ответа;
- ровно 1 правильный вариант.

Проверка выполняется через inline formset. При ошибке вопрос не сохраняется.
Удаление отдельных вариантов отключено: их можно редактировать, но нельзя
оставить вопрос с другим количеством вариантов.

Создать суперпользователя:

```sh
docker compose exec web python manage.py createsuperuser
```

После входа в <http://localhost:8000/admin/> доступны разделы «Темы» и «Вопросы».

## Остановка и сброс

Остановить контейнеры:

```sh
docker compose down
```

Остановить и удалить данные PostgreSQL:

```sh
docker compose down -v
```

## Ограничения текущего этапа

- Используется встроенный dev-сервер Django; для production нужен WSGI/ASGI-сервер.
- История попыток, регистрация и авторизация не реализованы.
- Есть тесты моделей, Django Admin, импорта, запуска, ответа, перехода,
  завершения и результатов.

## Секреты

- `.env` не коммитится и не должен попадать в Git.
- В репозитории хранится только `.env.example` с пустыми заглушками.
- `DJANGO_SECRET_KEY` и `POSTGRES_PASSWORD` обязательны: Docker Compose не
  запустится без них.
- Порт PostgreSQL наружу не публикуется.
