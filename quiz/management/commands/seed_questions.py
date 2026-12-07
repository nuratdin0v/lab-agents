import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction

from quiz.models import AnswerOption, Question, Topic

TOPIC_MAP = {
    "HTML": ("html", 0),
    "CSS": ("css", 1),
    "HTTP": ("http", 2),
    "JavaScript": ("javascript", 3),
    "Git": ("git", 4),
    "Databases": ("databases", 5),
}


def load_payload(path):
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise CommandError(f"Файл не найден: {path}") from exc
    except OSError as exc:
        raise CommandError(f"Не удалось прочитать {path}: {exc}") from exc

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise CommandError(
            f"Некорректный JSON в {path}: {exc.msg} "
            f"(строка {exc.lineno}, столбец {exc.colno})"
        ) from exc


def validate_payload(payload):
    if not isinstance(payload, dict):
        raise CommandError(
            'Корневой элемент должен быть объектом вида {"questions": [...]}'
        )

    questions = payload.get("questions")
    if not isinstance(questions, list):
        raise CommandError('Поле "questions" должно быть массивом')
    if not questions:
        raise CommandError('Список "questions" пуст')

    seen_ids = set()

    for index, item in enumerate(questions, start=1):
        prefix = f"Вопрос #{index}"
        if not isinstance(item, dict):
            raise CommandError(f"{prefix}: должен быть объектом")

        external_id = item.get("id")
        if not isinstance(external_id, str) or not external_id.strip():
            raise CommandError(f'{prefix}: поле "id" должно быть непустой строкой')
        external_id = external_id.strip()
        if external_id in seen_ids:
            raise CommandError(f'{prefix}: повторяющийся id "{external_id}"')
        seen_ids.add(external_id)

        topic = item.get("topic")
        if not isinstance(topic, str):
            raise CommandError(f'{prefix}: поле "topic" должно быть строкой')
        if topic not in TOPIC_MAP:
            raise CommandError(
                f"{prefix}: неизвестная тема {topic!r}. "
                f"Разрешены: {', '.join(TOPIC_MAP)}"
            )

        text = item.get("question")
        if not isinstance(text, str) or not text.strip():
            raise CommandError(
                f'{prefix}: поле "question" должно быть непустой строкой'
            )

        options = item.get("options")
        if not isinstance(options, list):
            raise CommandError(f'{prefix}: поле "options" должно быть массивом')
        if len(options) != 4:
            raise CommandError(
                f"{prefix}: должно быть ровно 4 варианта, сейчас {len(options)}"
            )

        correct_count = 0
        option_texts = []

        for option_index, option in enumerate(options, start=1):
            option_prefix = f"{prefix}, вариант #{option_index}"
            if not isinstance(option, dict):
                raise CommandError(f"{option_prefix}: должен быть объектом")

            option_text = option.get("text")
            if not isinstance(option_text, str) or not option_text.strip():
                raise CommandError(
                    f'{option_prefix}: поле "text" должно быть непустой строкой'
                )

            normalized_text = option_text.strip()
            if normalized_text in option_texts:
                raise CommandError(
                    f"{prefix}: тексты вариантов не должны повторяться"
                )
            option_texts.append(normalized_text)

            correct = option.get("correct")
            if not isinstance(correct, bool):
                raise CommandError(
                    f'{option_prefix}: поле "correct" должно быть true или false'
                )
            if correct:
                correct_count += 1

        if correct_count != 1:
            raise CommandError(
                f"{prefix}: должен быть ровно один правильный вариант, "
                f"сейчас {correct_count}"
            )

        missing = object()
        explanation = item.get("explanation", missing)
        if explanation is not missing and (
            not isinstance(explanation, str) or not explanation.strip()
        ):
            raise CommandError(
                f'{prefix}: поле "explanation" должно быть непустой строкой '
                "или отсутствовать"
            )

    return questions


class Command(BaseCommand):
    help = "Импортирует демонстрационные вопросы из JSON в PostgreSQL."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            type=Path,
            default=Path(settings.BASE_DIR) / "data" / "questions.json",
            help="Путь к JSON-файлу с вопросами.",
        )

    def handle(self, *args, **options):
        path = options["path"]
        payload = load_payload(path)
        questions = validate_payload(payload)

        created_topics = 0
        updated_topics = 0
        created_questions = 0
        updated_questions = 0
        imported_options = 0

        try:
            with transaction.atomic():
                topics = {}

                for item in questions:
                    topic_name = item["topic"]
                    if topic_name in topics:
                        continue

                    slug, sort_order = TOPIC_MAP[topic_name]
                    topic, topic_created = Topic.objects.update_or_create(
                        slug=slug,
                        defaults={
                            "name": topic_name,
                            "sort_order": sort_order,
                        },
                    )
                    topics[topic_name] = topic
                    if topic_created:
                        created_topics += 1
                    else:
                        updated_topics += 1

                for item in questions:
                    topic = topics[item["topic"]]
                    external_id = item["id"].strip()
                    question, question_created = Question.objects.update_or_create(
                        external_id=external_id,
                        defaults={
                            "topic": topic,
                            "text": item["question"].strip(),
                            "explanation": (item.get("explanation") or "").strip(),
                            "is_active": True,
                        },
                    )
                    if question_created:
                        created_questions += 1
                    else:
                        updated_questions += 1

                    question.options.all().delete()
                    AnswerOption.objects.bulk_create(
                        [
                            AnswerOption(
                                question=question,
                                text=option["text"].strip(),
                                is_correct=option["correct"],
                                sort_order=option_index,
                            )
                            for option_index, option in enumerate(item["options"])
                        ]
                    )
                    imported_options += len(item["options"])
        except DatabaseError as exc:
            raise CommandError(f"Ошибка импорта: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(
                "Импорт завершён. "
                f"Темы: создано {created_topics}, обновлено {updated_topics}. "
                f"Вопросы: создано {created_questions}, "
                f"обновлено {updated_questions}. "
                f"Варианты: {imported_options}."
            )
        )
