import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import TestCase

from quiz.models import AnswerOption, Question, Topic

TOPICS = ("HTML", "CSS", "HTTP", "JavaScript", "Git", "Databases")


def build_payload():
    questions = []
    for topic in TOPICS:
        for number in range(1, 4):
            questions.append(
                {
                    "id": f"{topic.lower()}-{number}",
                    "topic": topic,
                    "question": f"Вопрос {number} по теме {topic}?",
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


class SeedQuestionsCommandTests(TestCase):
    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

    def write_payload(self, payload, name="questions.json"):
        path = Path(self.tmpdir.name) / name
        path.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
        return path

    def run_import(self, path):
        return call_command(
            "seed_questions",
            path=path,
            stdout=StringIO(),
        )

    def test_import_creates_expected_data(self):
        path = self.write_payload(build_payload())

        self.run_import(path)

        self.assertEqual(Topic.objects.count(), 6)
        self.assertEqual(Question.objects.count(), 18)
        self.assertEqual(AnswerOption.objects.count(), 72)
        self.assertEqual(AnswerOption.objects.filter(is_correct=True).count(), 18)
        self.assertEqual(
            set(Topic.objects.values_list("slug", flat=True)),
            {"html", "css", "http", "javascript", "git", "databases"},
        )

        for question in Question.objects.all():
            self.assertEqual(question.options.count(), 4)
            self.assertEqual(question.options.filter(is_correct=True).count(), 1)
            self.assertTrue(question.is_active)
            self.assertEqual(
                list(question.options.values_list("sort_order", flat=True)),
                [0, 1, 2, 3],
            )

    def test_import_is_idempotent(self):
        path = self.write_payload(build_payload())

        self.run_import(path)
        self.run_import(path)

        self.assertEqual(Topic.objects.count(), 6)
        self.assertEqual(Question.objects.count(), 18)
        self.assertEqual(AnswerOption.objects.count(), 72)
        self.assertEqual(AnswerOption.objects.filter(is_correct=True).count(), 18)

    def test_import_updates_existing_question_and_options(self):
        payload = build_payload()
        path = self.write_payload(payload)
        self.run_import(path)

        question = Question.objects.get(external_id="html-1")
        payload["questions"][0]["question"] = "Обновлённый текст вопроса"
        payload["questions"][0]["options"][0]["text"] = "Обновлённый вариант"
        path = self.write_payload(payload)

        self.run_import(path)

        question.refresh_from_db()
        self.assertEqual(question.text, "Обновлённый текст вопроса")
        self.assertTrue(
            question.options.filter(text="Обновлённый вариант", is_correct=True).exists()
        )
        self.assertEqual(question.options.count(), 4)

    def test_import_does_not_delete_questions_absent_from_json(self):
        extra_topic = Topic.objects.create(name="Python", slug="python")
        extra_question = Question.objects.create(
            topic=extra_topic,
            external_id="python-1",
            text="Вопрос вне JSON",
        )
        path = self.write_payload(build_payload())

        self.run_import(path)

        self.assertTrue(Question.objects.filter(pk=extra_question.pk).exists())

    def test_missing_file_raises_command_error(self):
        path = Path(self.tmpdir.name) / "missing.json"

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)

    def test_invalid_json_raises_command_error(self):
        path = Path(self.tmpdir.name) / "questions.json"
        path.write_text("{not valid json", encoding="utf-8")

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)

    def test_unknown_topic_is_rejected_without_writes(self):
        payload = build_payload()
        payload["questions"][0]["topic"] = "Python"
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)

    def test_topic_as_list_is_rejected_without_writes(self):
        payload = build_payload()
        payload["questions"][0]["topic"] = []
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(AnswerOption.objects.count(), 0)

    def test_topic_as_object_is_rejected_without_writes(self):
        payload = build_payload()
        payload["questions"][0]["topic"] = {}
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(AnswerOption.objects.count(), 0)

    def test_null_explanation_is_rejected_without_writes(self):
        payload = build_payload()
        payload["questions"][0]["explanation"] = None
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(AnswerOption.objects.count(), 0)

    def test_empty_explanation_is_rejected_without_writes(self):
        payload = build_payload()
        payload["questions"][0]["explanation"] = ""
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(AnswerOption.objects.count(), 0)

    def test_three_options_are_rejected(self):
        payload = build_payload()
        payload["questions"][0]["options"].pop()
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_five_options_are_rejected(self):
        payload = build_payload()
        payload["questions"][0]["options"].append(
            {"text": "Лишний вариант", "correct": False}
        )
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_zero_correct_options_are_rejected(self):
        payload = build_payload()
        for option in payload["questions"][0]["options"]:
            option["correct"] = False
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_two_correct_options_are_rejected(self):
        payload = build_payload()
        payload["questions"][0]["options"][1]["correct"] = True
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_empty_option_text_is_rejected(self):
        payload = build_payload()
        payload["questions"][0]["options"][0]["text"] = ""
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_duplicate_ids_are_rejected(self):
        payload = build_payload()
        payload["questions"][1]["id"] = payload["questions"][0]["id"]
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_duplicate_option_texts_are_rejected(self):
        payload = build_payload()
        payload["questions"][0]["options"][1]["text"] = payload["questions"][0][
            "options"
        ][0]["text"]
        path = self.write_payload(payload)

        with self.assertRaises(CommandError):
            self.run_import(path)

        self.assertEqual(Question.objects.count(), 0)

    def test_missing_explanation_is_allowed(self):
        payload = build_payload()
        del payload["questions"][0]["explanation"]
        path = self.write_payload(payload)

        self.run_import(path)

        question = Question.objects.get(external_id="html-1")
        self.assertEqual(question.explanation, "")

    def test_database_error_rolls_back_all_writes(self):
        path = self.write_payload(build_payload())

        with patch.object(
            AnswerOption.objects,
            "bulk_create",
            side_effect=IntegrityError("forced error"),
        ):
            with self.assertRaises(CommandError):
                self.run_import(path)

        self.assertEqual(Topic.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)
        self.assertEqual(AnswerOption.objects.count(), 0)
