# Лабораторная: Тренажёр по основам веб-разработки

Веб-приложение для подготовки к экзамену по основам веб-разработки.
Вопросы демонстрационные и не являются официальными материалами какого-либо
экзамена или курса.

## Текущий статус

Выполняется этап «На 4» — первая (свободная) версия приложения.

Сейчас готов **каркас**:

- Django-проект `config`;
- Django-приложение `quiz`;
- подключение к PostgreSQL через переменные окружения;
- запуск Django и PostgreSQL через Docker Compose;
- минимальная адаптивная главная страница.

Модели вопросов, импорт данных, прохождение теста и итоговый результат появятся
на следующих этапах. Valkey в первую версию не добавляется.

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

4. Примените миграции встроенных приложений Django:

   ```sh
   docker compose exec web python manage.py migrate
   ```

5. Откройте приложение:

   <http://localhost:8000/>

## Проверка

```sh
docker compose config
docker compose exec web python manage.py check --database default
docker compose exec web python manage.py showmigrations
curl -I http://localhost:8000/
```

Django Admin доступен по адресу <http://localhost:8000/admin/>.
Суперпользователя можно создать командой:

```sh
docker compose exec web python manage.py createsuperuser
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
├── quiz/
│   ├── apps.py
│   ├── urls.py
│   ├── views.py
│   ├── static/quiz/style.css
│   └── templates/quiz/
│       ├── base.html
│       └── home.html
├── .opencode/skills/webdev-quiz-questions/
└── docs/
```

## Остановка и сброс

Остановить контейнеры:

```sh
docker compose down
```

Остановить и удалить данные PostgreSQL:

```sh
docker compose down -v
```

## Ограничения текущего каркаса

- Используется встроенный dev-сервер Django; для production нужен WSGI/ASGI-сервер.
- Бизнес-моделей, импорта вопросов и прохождения теста пока нет.
- Тесты появятся вместе с бизнес-логикой на следующих этапах.

## Секреты

- `.env` не коммитится и не должен попадать в Git.
- В репозитории хранится только `.env.example` с пустыми заглушками.
- `DJANGO_SECRET_KEY` и `POSTGRES_PASSWORD` обязательны: Docker Compose не
  запустится без них.
- Порт PostgreSQL наружу не публикуется.
