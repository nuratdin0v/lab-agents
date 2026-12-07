from django.db import IntegrityError, transaction
from django.test import TestCase

from quiz.models import AnswerOption, Question, Topic


class TopicModelTests(TestCase):
    def setUp(self):
        self.topic = Topic.objects.create(name="HTML", slug="html")

    def test_str(self):
        self.assertEqual(str(self.topic), "HTML")

    def test_defaults_and_ordering(self):
        css = Topic.objects.create(name="CSS", slug="css", sort_order=1)

        self.assertEqual(self.topic.description, "")
        self.assertEqual(self.topic.sort_order, 0)
        self.assertEqual(list(Topic.objects.all()), [self.topic, css])

    def test_unique_name(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Topic.objects.create(name="HTML", slug="html-2")

    def test_unique_slug(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Topic.objects.create(name="HTML 2", slug="html")


class QuestionModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.topic = Topic.objects.create(name="HTML", slug="html")

    def test_str_and_defaults(self):
        question = Question.objects.create(
            topic=self.topic,
            external_id="html-1",
            text="Какой тег задаёт главный заголовок?",
        )

        self.assertTrue(question.is_active)
        self.assertEqual(question.explanation, "")
        self.assertTrue(str(question).startswith("html-1: "))

    def test_unique_external_id(self):
        Question.objects.create(
            topic=self.topic,
            external_id="html-1",
            text="Первый вопрос",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Question.objects.create(
                    topic=self.topic,
                    external_id="html-1",
                    text="Второй вопрос",
                )

    def test_cascade_delete(self):
        question = Question.objects.create(
            topic=self.topic,
            external_id="html-1",
            text="Вопрос",
        )
        option = AnswerOption.objects.create(
            question=question,
            text="Вариант",
            is_correct=True,
        )

        self.topic.delete()

        self.assertFalse(Question.objects.filter(pk=question.pk).exists())
        self.assertFalse(AnswerOption.objects.filter(pk=option.pk).exists())


class AnswerOptionModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.topic = Topic.objects.create(name="HTML", slug="html")
        cls.question = Question.objects.create(
            topic=cls.topic,
            external_id="html-1",
            text="Вопрос",
        )

    def test_str_and_defaults(self):
        option = AnswerOption.objects.create(
            question=self.question,
            text="Вариант",
        )

        self.assertFalse(option.is_correct)
        self.assertEqual(option.sort_order, 0)
        self.assertEqual(str(option), "Вариант")

    def test_ordering(self):
        second = AnswerOption.objects.create(
            question=self.question,
            text="Второй",
            sort_order=2,
        )
        first = AnswerOption.objects.create(
            question=self.question,
            text="Первый",
            sort_order=1,
        )
        zero = AnswerOption.objects.create(
            question=self.question,
            text="Нулевой",
            sort_order=0,
        )

        self.assertEqual(
            list(AnswerOption.objects.filter(question=self.question)),
            [zero, first, second],
        )

    def test_cascade_delete_question(self):
        option = AnswerOption.objects.create(
            question=self.question,
            text="Вариант",
        )

        self.question.delete()

        self.assertFalse(AnswerOption.objects.filter(pk=option.pk).exists())
