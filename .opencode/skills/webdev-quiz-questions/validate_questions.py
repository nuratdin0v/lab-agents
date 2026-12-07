#!/usr/bin/env python3
"""Валидатор демонстрационных вопросов по основам веб-разработки."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOPICS = ("HTML", "CSS", "HTTP", "JavaScript", "Git", "Databases")
MIN_PER_TOPIC = 3
OPTIONS_PER_QUESTION = 4


def validate_questions(data: Any, min_per_topic: int = MIN_PER_TOPIC) -> list[str]:
    errors: list[str] = []

    if not isinstance(data, dict):
        return ['Корневой элемент должен быть объектом вида {"questions": [...]}']

    questions = data.get("questions")
    if not isinstance(questions, list):
        return ['Поле "questions" должно быть массивом']
    if not questions:
        return ['Список "questions" пуст']

    topic_counts: Counter[str] = Counter()
    seen_ids: set[str] = set()

    for index, question in enumerate(questions, start=1):
        prefix = f"Вопрос #{index}"
        if not isinstance(question, dict):
            errors.append(f"{prefix}: должен быть объектом")
            continue

        question_id = question.get("id")
        if not isinstance(question_id, str) or not question_id.strip():
            errors.append(f'{prefix}: поле "id" должно быть непустой строкой')
        elif question_id in seen_ids:
            errors.append(f'{prefix}: повторяющийся id "{question_id}"')
        else:
            seen_ids.add(question_id)

        topic = question.get("topic")
        if topic not in TOPICS:
            errors.append(
                f'{prefix}: тема {topic!r} не входит в список {", ".join(TOPICS)}'
            )
        else:
            topic_counts[topic] += 1

        question_text = question.get("question")
        if not isinstance(question_text, str) or not question_text.strip():
            errors.append(f'{prefix}: поле "question" должно быть непустой строкой')

        options = question.get("options")
        if not isinstance(options, list):
            errors.append(f'{prefix}: поле "options" должно быть массивом')
            continue
        if len(options) != OPTIONS_PER_QUESTION:
            errors.append(
                f'{prefix}: должно быть ровно {OPTIONS_PER_QUESTION} варианта, '
                f"сейчас {len(options)}"
            )
        if not options:
            continue

        correct_count = 0
        option_texts: list[str] = []
        for option_index, option in enumerate(options, start=1):
            option_prefix = f"{prefix}, вариант #{option_index}"
            if not isinstance(option, dict):
                errors.append(f"{option_prefix}: должен быть объектом")
                continue

            option_text = option.get("text")
            if not isinstance(option_text, str) or not option_text.strip():
                errors.append(
                    f'{option_prefix}: поле "text" должно быть непустой строкой'
                )
            else:
                option_texts.append(option_text.strip())

            correct = option.get("correct")
            if not isinstance(correct, bool):
                errors.append(
                    f'{option_prefix}: поле "correct" должно быть true или false'
                )
            elif correct:
                correct_count += 1

        if correct_count != 1:
            errors.append(
                f"{prefix}: должен быть ровно один правильный вариант, "
                f"сейчас {correct_count}"
            )
        if len(option_texts) == len(options) and len(set(option_texts)) != len(option_texts):
            errors.append(f"{prefix}: тексты вариантов не должны повторяться")

        explanation = question.get("explanation")
        if explanation is not None and (
            not isinstance(explanation, str) or not explanation.strip()
        ):
            errors.append(
                f'{prefix}: поле "explanation" должно быть непустой строкой, '
                "если указано"
            )

    for topic in TOPICS:
        actual = topic_counts[topic]
        if actual < min_per_topic:
            errors.append(
                f'Тема "{topic}": нужно минимум {min_per_topic} вопроса, '
                f"сейчас {actual}"
            )

    return errors


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def make_valid_fixture() -> dict[str, Any]:
    questions = []
    for topic in TOPICS:
        for number in range(1, MIN_PER_TOPIC + 1):
            questions.append(
                {
                    "id": f"{topic.lower()}-{number}",
                    "topic": topic,
                    "question": f"Демонстрационный вопрос {number} по теме {topic}?",
                    "options": [
                        {"text": "Правильный вариант", "correct": True},
                        {"text": "Неверный вариант 1", "correct": False},
                        {"text": "Неверный вариант 2", "correct": False},
                        {"text": "Неверный вариант 3", "correct": False},
                    ],
                    "explanation": f"Пояснение к вопросу по теме {topic}.",
                }
            )
    return {"questions": questions}


def run_self_test() -> int:
    fixture = make_valid_fixture()
    errors = validate_questions(fixture)
    if errors:
        print("Self-test не пройден: валидный набор отвергнут", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    two_correct = copy.deepcopy(fixture)
    two_correct["questions"][0]["options"][1]["correct"] = True

    three_options = copy.deepcopy(fixture)
    three_options["questions"][0]["options"].pop()

    missing_topic = copy.deepcopy(fixture)
    missing_topic["questions"] = [
        question
        for question in missing_topic["questions"]
        if question["topic"] != "CSS"
    ]

    cases = (
        ("два правильных ответа", two_correct, "ровно один правильный"),
        ("три варианта", three_options, "ровно 4 варианта"),
        ("нет вопросов по CSS", missing_topic, 'Тема "CSS"'),
    )

    for name, case_data, expected_fragment in cases:
        case_errors = validate_questions(case_data)
        if not case_errors:
            print(
                f"Self-test не пройден: случай «{name}» не вызвал ошибку",
                file=sys.stderr,
            )
            return 1
        if not any(expected_fragment in error for error in case_errors):
            print(
                f"Self-test не пройден: случай «{name}» дал неожиданные ошибки",
                file=sys.stderr,
            )
            for error in case_errors:
                print(f"- {error}", file=sys.stderr)
            return 1

    print("Self-test: OK")
    print("  Проверены: валидный набор и 3 негативных сценария")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Проверяет JSON с демонстрационными вопросами по веб-разработке."
    )
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        help="путь к JSON-файлу с вопросами",
    )
    parser.add_argument(
        "--min-per-topic",
        type=int,
        default=MIN_PER_TOPIC,
        metavar="N",
        help=f"минимум вопросов на тему (по умолчанию {MIN_PER_TOPIC})",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="проверить встроенный набор данных без чтения файла",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if args.path is None:
        parser.error("укажите путь к JSON-файлу или используйте --self-test")

    try:
        data = load_json(args.path)
    except FileNotFoundError:
        print(f"Ошибка: файл не найден: {args.path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as error:
        print(
            f"Ошибка: некорректный JSON в {args.path}: {error.msg} "
            f"(строка {error.lineno}, столбец {error.colno})",
            file=sys.stderr,
        )
        return 2
    except OSError as error:
        print(f"Ошибка: не удалось прочитать {args.path}: {error}", file=sys.stderr)
        return 2

    errors = validate_questions(data, args.min_per_topic)
    if errors:
        print(f"Валидация не пройдена: ошибок — {len(errors)}", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Валидация пройдена.")
    counts = Counter(question["topic"] for question in data["questions"])
    for topic in TOPICS:
        print(f"  {topic}: {counts[topic]}")
    print(f"  Всего вопросов: {len(data['questions'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
