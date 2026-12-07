from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from quiz.models import AnswerOption, Question, Topic

User = get_user_model()


class QuestionAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="test-password",
        )
        cls.topic = Topic.objects.create(name="HTML", slug="html")

    def setUp(self):
        self.client.force_login(self.user)

    def make_payload(
        self,
        *,
        total_forms=4,
        initial_forms=0,
        correct_indices=(0,),
        texts=None,
        external_id="html-1",
        option_ids=None,
        parent_id="",
    ):
        if texts is None:
            texts = [f"Вариант {number}" for number in range(1, total_forms + 1)]

        data = {
            "topic": str(self.topic.pk),
            "external_id": external_id,
            "text": "Какой тег задаёт главный заголовок?",
            "explanation": "Пояснение",
            "is_active": "on",
            "options-TOTAL_FORMS": str(total_forms),
            "options-INITIAL_FORMS": str(initial_forms),
            "options-MIN_NUM_FORMS": "4",
            "options-MAX_NUM_FORMS": "4",
            "_save": "Save",
        }

        for index in range(total_forms):
            data[f"options-{index}-text"] = (
                texts[index] if index < len(texts) else ""
            )
            data[f"options-{index}-is_correct"] = (
                "on" if index in correct_indices else ""
            )
            data[f"options-{index}-sort_order"] = str(index)
            data[f"options-{index}-id"] = (
                str(option_ids[index])
                if option_ids and index < len(option_ids)
                else ""
            )
            data[f"options-{index}-question"] = str(parent_id)

        return data

    def test_add_page_renders_four_option_forms(self):
        response = self.client.get(reverse("admin:quiz_question_add"))

        self.assertEqual(response.status_code, 200)
        formset = response.context["inline_admin_formsets"][0].formset
        self.assertEqual(formset.total_form_count(), 4)

    def test_add_question_with_four_options_and_one_correct(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(),
        )

        self.assertEqual(response.status_code, 302)
        question = Question.objects.get(external_id="html-1")
        self.assertEqual(question.options.count(), 4)
        self.assertEqual(question.options.filter(is_correct=True).count(), 1)

    def test_reject_three_options(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(
                total_forms=3,
                texts=["Вариант 1", "Вариант 2", "Вариант 3"],
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(external_id="html-1").exists())
        formset = response.context["inline_admin_formsets"][0].formset
        errors = formset.non_form_errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("ровно 4", " ".join(errors))

    def test_reject_question_without_options(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(
                total_forms=0,
                texts=[],
                correct_indices=(),
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(external_id="html-1").exists())
        formset = response.context["inline_admin_formsets"][0].formset
        errors = formset.non_form_errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("ровно 4", " ".join(errors))

    def test_reject_five_options(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(
                total_forms=5,
                texts=[f"Вариант {number}" for number in range(1, 6)],
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(external_id="html-1").exists())
        formset = response.context["inline_admin_formsets"][0].formset
        errors = formset.non_form_errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("ровно 4", " ".join(errors))

    def test_reject_zero_correct(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(correct_indices=()),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(external_id="html-1").exists())
        formset = response.context["inline_admin_formsets"][0].formset
        errors = formset.non_form_errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("ровно один правильный", " ".join(errors))

    def test_reject_two_correct(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(correct_indices=(0, 1)),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(external_id="html-1").exists())
        formset = response.context["inline_admin_formsets"][0].formset
        errors = formset.non_form_errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("ровно один правильный", " ".join(errors))

    def test_reject_empty_option_text(self):
        response = self.client.post(
            reverse("admin:quiz_question_add"),
            self.make_payload(texts=["Вариант 1", "", "Вариант 3", "Вариант 4"]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(external_id="html-1").exists())
        formset = response.context["inline_admin_formsets"][0].formset
        self.assertEqual(len(formset.non_form_errors()), 0)
        self.assertIn("text", formset.forms[1].errors)

    def test_change_question_with_valid_formset(self):
        question = Question.objects.create(
            topic=self.topic,
            external_id="html-1",
            text="Старый текст",
        )
        options = [
            AnswerOption.objects.create(
                question=question,
                text=f"Вариант {number}",
                is_correct=number == 1,
                sort_order=number - 1,
            )
            for number in range(1, 5)
        ]

        response = self.client.post(
            reverse("admin:quiz_question_change", args=[question.pk]),
            self.make_payload(
                initial_forms=4,
                option_ids=[option.pk for option in options],
                parent_id=question.pk,
            ),
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(question.options.count(), 4)
        self.assertEqual(question.options.filter(is_correct=True).count(), 1)

    def test_change_question_with_two_correct_does_not_save(self):
        question = Question.objects.create(
            topic=self.topic,
            external_id="html-1",
            text="Старый текст",
        )
        options = [
            AnswerOption.objects.create(
                question=question,
                text=f"Вариант {number}",
                is_correct=number == 1,
                sort_order=number - 1,
            )
            for number in range(1, 5)
        ]

        response = self.client.post(
            reverse("admin:quiz_question_change", args=[question.pk]),
            self.make_payload(
                initial_forms=4,
                correct_indices=(0, 1),
                option_ids=[option.pk for option in options],
                parent_id=question.pk,
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(question.options.filter(is_correct=True).count(), 1)

    def test_admin_changelists_open(self):
        for url in (
            reverse("admin:quiz_topic_changelist"),
            reverse("admin:quiz_question_changelist"),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
