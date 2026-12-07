from django.test import Client, TestCase
from django.urls import reverse

from quiz.models import AnswerOption, Question, Topic


def create_question(topic, number, *, is_active=True):
    question = Question.objects.create(
        topic=topic,
        external_id=f"{topic.slug}-{number}",
        text=f"Вопрос {number} по теме {topic.name}?",
        explanation=f"Пояснение для вопроса {number}.",
        is_active=is_active,
    )
    AnswerOption.objects.bulk_create(
        [
            AnswerOption(
                question=question,
                text=f"Вариант {number}-{index}",
                is_correct=index == 1,
                sort_order=index,
            )
            for index in range(4)
        ]
    )
    return question


class QuizFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.html = Topic.objects.create(name="HTML", slug="html", sort_order=0)
        cls.css = Topic.objects.create(name="CSS", slug="css", sort_order=1)
        cls.databases_topic = Topic.objects.create(
            name="Databases", slug="databases", sort_order=2
        )

        cls.html_questions = [
            create_question(cls.html, number) for number in range(1, 21)
        ]
        cls.html_inactive = create_question(cls.html, 21, is_active=False)
        cls.css_questions = [
            create_question(cls.css, number) for number in range(1, 5)
        ]

    def start(self, *, topic=None, count=5):
        return self.client.post(
            reverse("quiz:start"),
            {
                "topic": (topic or self.html).pk,
                "count": count,
            },
        )

    def test_home_counts_only_active_questions_and_available_counts(self):
        response = self.client.get(reverse("quiz:home"))

        self.assertEqual(response.status_code, 200)
        cards = {
            card["topic"].slug: card
            for card in response.context["topic_cards"]
        }

        self.assertEqual(cards["html"]["active_question_count"], 20)
        self.assertEqual(cards["html"]["available_counts"], [5, 10, 20])
        self.assertEqual(cards["css"]["active_question_count"], 4)
        self.assertEqual(cards["css"]["available_counts"], [])
        self.assertEqual(cards["databases"]["active_question_count"], 0)
        self.assertEqual(cards["databases"]["available_counts"], [])
        self.assertContains(response, "Недостаточно активных вопросов")

    def test_home_shows_active_quiz(self):
        self.start(count=5)

        response = self.client.get(reverse("quiz:home"))

        self.assertIsNotNone(response.context["active_quiz"])
        self.assertEqual(response.context["active_quiz"]["topic_name"], "HTML")
        self.assertEqual(response.context["active_quiz"]["current_number"], 1)
        self.assertEqual(response.context["active_quiz"]["total"], 5)

    def test_start_valid_counts(self):
        for count in (5, 10, 20):
            with self.subTest(count=count):
                self.client.session.flush()

                response = self.start(count=count)

                self.assertRedirects(response, reverse("quiz:question"))
                state = self.client.session["quiz_state"]
                self.assertEqual(state["requested_count"], count)
                self.assertEqual(state["topic_id"], self.html.pk)
                self.assertEqual(state["topic_name"], "HTML")
                self.assertEqual(state["current_index"], 0)
                self.assertEqual(state["correct_count"], 0)
                self.assertFalse(state["answered"])
                self.assertIsNone(state["feedback"])
                self.assertFalse(state["completed"])
                self.assertIsInstance(state["attempt_id"], str)
                self.assertTrue(state["attempt_id"])

                question_ids = state["question_ids"]
                self.assertEqual(len(question_ids), count)
                self.assertEqual(len(set(question_ids)), count)

                active_ids = set(
                    Question.objects.filter(
                        topic=self.html, is_active=True
                    ).values_list("id", flat=True)
                )
                self.assertTrue(set(question_ids).issubset(active_ids))
                self.assertNotIn(self.html_inactive.pk, question_ids)

    def test_start_replaces_previous_attempt(self):
        self.start(count=5)
        first_state = dict(self.client.session["quiz_state"])

        self.start(count=10)
        second_state = dict(self.client.session["quiz_state"])

        self.assertNotEqual(
            first_state["attempt_id"],
            second_state["attempt_id"],
        )
        self.assertEqual(first_state["requested_count"], 5)
        self.assertEqual(second_state["requested_count"], 10)
        self.assertEqual(len(second_state["question_ids"]), 10)

    def test_start_rejects_invalid_count(self):
        response = self.start(count=7)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_start_rejects_unavailable_count(self):
        response = self.start(topic=self.css, count=5)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_start_rejects_unknown_topic(self):
        response = self.client.post(
            reverse("quiz:start"),
            {"topic": 999999, "count": 5},
        )

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_start_requires_post(self):
        response = self.client.get(reverse("quiz:start"))

        self.assertEqual(response.status_code, 405)

    def test_start_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)

        response = client.post(
            reverse("quiz:start"),
            {"topic": self.html.pk, "count": 5},
        )

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("quiz_state", client.session)

    def test_question_without_session_redirects_home(self):
        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))

    def test_question_displays_four_options_without_correct_flag(self):
        self.start(count=5)

        response = self.client.get(reverse("quiz:question"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["current_number"], 1)
        self.assertEqual(response.context["total"], 5)
        self.assertEqual(response.context["topic_name"], "HTML")
        self.assertEqual(len(response.context["options"]), 4)
        for option in response.context["options"]:
            self.assertEqual(set(option), {"id", "text"})
        self.assertNotIn("feedback", response.context)
        self.assertContains(response, response.context["question"].text)

    def test_question_clears_inactive_current_question(self):
        self.start(count=5)
        state = self.client.session["quiz_state"]
        question_id = state["question_ids"][0]
        Question.objects.filter(pk=question_id).update(is_active=False)

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_clears_deleted_current_question(self):
        self.start(count=5)
        state = self.client.session["quiz_state"]
        Question.objects.get(pk=state["question_ids"][0]).delete()

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_invalid_question_session_state_is_cleared(self):
        session = self.client.session
        session["quiz_state"] = {"bad": "state"}
        session.save()

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_invalid_home_session_state_is_cleared(self):
        session = self.client.session
        session["quiz_state"] = ["not", "a", "dict"]
        session.save()

        response = self.client.get(reverse("quiz:home"))

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("quiz_state", self.client.session)
