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

    def current_question_data(self):
        state = self.client.session["quiz_state"]
        question = Question.objects.get(
            pk=state["question_ids"][state["current_index"]]
        )
        correct_option = question.options.get(is_correct=True)
        wrong_option = question.options.filter(is_correct=False).first()
        return state, question, correct_option, wrong_option

    def answer(self, option, *, attempt_id=None):
        state = self.client.session["quiz_state"]
        return self.client.post(
            reverse("quiz:answer"),
            {
                "attempt_id": (
                    attempt_id if attempt_id is not None else state["attempt_id"]
                ),
                "option_id": option.pk,
            },
        )

    def next_question(self, *, attempt_id=None):
        state = self.client.session["quiz_state"]
        return self.client.post(
            reverse("quiz:next"),
            {
                "attempt_id": (
                    attempt_id if attempt_id is not None else state["attempt_id"]
                ),
            },
        )

    def answer_current(self, *, correct=True):
        _, _, correct_option, wrong_option = self.current_question_data()
        return self.answer(correct_option if correct else wrong_option)

    def play_quiz(self, correct_flags):
        self.start(count=len(correct_flags))
        response = None
        for is_correct in correct_flags:
            self.answer_current(correct=is_correct)
            response = self.next_question()
        return response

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
        state, question, _, _ = self.current_question_data()

        response = self.client.get(reverse("quiz:question"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["current_number"], 1)
        self.assertEqual(response.context["total"], 5)
        self.assertEqual(response.context["topic_name"], "HTML")
        self.assertEqual(len(response.context["options"]), 4)
        for option in response.context["options"]:
            self.assertEqual(set(option), {"id", "text"})
        self.assertEqual(
            set(response.context["question"]),
            {"id", "text"},
        )
        self.assertNotIn("feedback", response.context)
        self.assertContains(response, question.text)
        self.assertContains(response, 'name="option_id"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertNotContains(response, "Правильный ответ")
        self.assertNotContains(response, question.explanation)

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

    def test_correct_answer_updates_state_and_feedback(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertTrue(state["answered"])
        self.assertEqual(state["correct_count"], 1)

        feedback = state["feedback"]
        self.assertEqual(feedback["question_id"], question.pk)
        self.assertEqual(feedback["selected_option_id"], correct_option.pk)
        self.assertEqual(feedback["selected_option_text"], correct_option.text)
        self.assertEqual(feedback["correct_option_id"], correct_option.pk)
        self.assertEqual(feedback["correct_option_text"], correct_option.text)
        self.assertTrue(feedback["is_correct"])
        self.assertEqual(feedback["message"], "Правильно!")
        self.assertEqual(feedback["explanation"], question.explanation)

    def test_incorrect_answer_updates_state_and_feedback(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()

        response = self.answer(wrong_option)

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertTrue(state["answered"])
        self.assertEqual(state["correct_count"], 0)

        feedback = state["feedback"]
        self.assertEqual(feedback["selected_option_id"], wrong_option.pk)
        self.assertEqual(feedback["selected_option_text"], wrong_option.text)
        self.assertEqual(feedback["correct_option_id"], correct_option.pk)
        self.assertEqual(feedback["correct_option_text"], correct_option.text)
        self.assertFalse(feedback["is_correct"])
        self.assertEqual(feedback["message"], "Неправильно")
        self.assertEqual(feedback["explanation"], question.explanation)

    def test_correct_feedback_is_rendered_without_answer_form(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        self.answer(correct_option)

        response = self.client.get(reverse("quiz:question"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("feedback", response.context)
        self.assertContains(response, "Правильно!")
        self.assertContains(response, "Правильный ответ:")
        self.assertContains(response, question.explanation)
        self.assertNotContains(response, 'name="option_id"')
        self.assertNotContains(response, "answer-form")

    def test_incorrect_feedback_shows_selected_and_correct_answers(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()
        self.answer(wrong_option)

        response = self.client.get(reverse("quiz:question"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Неправильно")
        self.assertContains(response, wrong_option.text)
        self.assertContains(response, correct_option.text)
        self.assertContains(response, question.explanation)
        self.assertNotContains(response, 'name="option_id"')

    def test_repeated_page_load_does_not_increment_score(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        self.answer(correct_option)

        first_state = self.client.session["quiz_state"]
        self.assertEqual(first_state["correct_count"], 1)

        self.client.get(reverse("quiz:question"))
        self.client.get(reverse("quiz:question"))

        second_state = self.client.session["quiz_state"]
        self.assertEqual(second_state["correct_count"], 1)
        self.assertTrue(second_state["answered"])

    def test_repeated_answer_does_not_increment_score(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        self.answer(correct_option)

        first_state = self.client.session["quiz_state"]
        response = self.answer(correct_option)
        second_state = self.client.session["quiz_state"]

        self.assertRedirects(response, reverse("quiz:question"))
        self.assertEqual(first_state["correct_count"], 1)
        self.assertEqual(second_state["correct_count"], 1)
        self.assertTrue(second_state["answered"])
        self.assertEqual(second_state["feedback"], first_state["feedback"])

    def test_answer_requires_post(self):
        response = self.client.get(reverse("quiz:answer"))

        self.assertEqual(response.status_code, 405)

    def test_answer_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)

        response = client.post(
            reverse("quiz:answer"),
            {"attempt_id": "some-attempt", "option_id": 1},
        )

        self.assertEqual(response.status_code, 403)

    def test_answer_rejects_missing_attempt_id(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()

        response = self.client.post(
            reverse("quiz:answer"),
            {"option_id": correct_option.pk},
        )

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertFalse(state["answered"])
        self.assertEqual(state["correct_count"], 0)
        self.assertIsNone(state["feedback"])

    def test_answer_rejects_wrong_attempt_id(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()

        response = self.answer(correct_option, attempt_id="wrong-attempt")

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertFalse(state["answered"])
        self.assertEqual(state["correct_count"], 0)
        self.assertIsNone(state["feedback"])

    def test_answer_rejects_missing_option_id(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()

        response = self.client.post(
            reverse("quiz:answer"),
            {"attempt_id": state["attempt_id"]},
        )

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertFalse(state["answered"])
        self.assertEqual(state["correct_count"], 0)
        self.assertIsNone(state["feedback"])

    def test_answer_rejects_nonexistent_option(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()

        response = self.client.post(
            reverse("quiz:answer"),
            {
                "attempt_id": state["attempt_id"],
                "option_id": 999999,
            },
        )

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertFalse(state["answered"])
        self.assertEqual(state["correct_count"], 0)
        self.assertIsNone(state["feedback"])

    def test_answer_rejects_option_from_another_question(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        other_question = Question.objects.get(pk=state["question_ids"][1])
        other_option = other_question.options.first()

        response = self.answer(other_option)

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertFalse(state["answered"])
        self.assertEqual(state["correct_count"], 0)
        self.assertIsNone(state["feedback"])

    def test_answer_after_completion_is_rejected(self):
        self.start(count=5)
        session = self.client.session
        state = session["quiz_state"]
        option = Question.objects.get(
            pk=state["question_ids"][0]
        ).options.first()

        state["completed"] = True
        state["current_index"] = len(state["question_ids"])
        state["answered"] = False
        state["feedback"] = None
        session["quiz_state"] = state
        session.save()

        response = self.client.post(
            reverse("quiz:answer"),
            {
                "attempt_id": state["attempt_id"],
                "option_id": option.pk,
            },
        )

        self.assertRedirects(response, reverse("quiz:home"))
        state = self.client.session["quiz_state"]
        self.assertTrue(state["completed"])
        self.assertEqual(state["correct_count"], 0)
        self.assertIsNone(state["feedback"])

    def test_answer_rejects_inactive_current_question(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        Question.objects.filter(pk=question.pk).update(is_active=False)

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_answer_rejects_deleted_current_question(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        question.delete()

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_answer_rejects_corrupted_session_state(self):
        session = self.client.session
        session["quiz_state"] = {"bad": "state"}
        session.save()

        response = self.client.post(
            reverse("quiz:answer"),
            {"attempt_id": "some-attempt", "option_id": 1},
        )

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_answer_rejects_question_with_three_options(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()
        wrong_option.delete()

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_answer_rejects_question_with_five_options(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        AnswerOption.objects.create(
            question=question,
            text="Лишний вариант",
            is_correct=False,
            sort_order=99,
        )

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_answer_rejects_question_without_correct_option(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        question.options.update(is_correct=False)

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_answer_rejects_question_with_two_correct_options(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()
        wrong_option.is_correct = True
        wrong_option.save(update_fields=["is_correct"])

        response = self.answer(correct_option)

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_rejects_feedback_with_option_from_another_question(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        self.answer(correct_option)
        other_question = Question.objects.exclude(pk=question.pk).first()
        other_option = other_question.options.first()

        session = self.client.session
        state = session["quiz_state"]
        state["feedback"]["selected_option_id"] = other_option.pk
        state["feedback"]["selected_option_text"] = other_option.text
        state["feedback"]["correct_option_id"] = other_option.pk
        state["feedback"]["correct_option_text"] = other_option.text
        session["quiz_state"] = state
        session.save()

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_rejects_feedback_with_mismatched_text(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        self.answer(correct_option)

        session = self.client.session
        state = session["quiz_state"]
        state["feedback"]["selected_option_text"] = "Подменённый текст"
        state["feedback"]["correct_option_text"] = "Подменённый текст"
        session["quiz_state"] = state
        session.save()

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_rejects_feedback_when_actual_correctness_differs(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()
        self.answer(correct_option)

        AnswerOption.objects.filter(pk=correct_option.pk).update(is_correct=False)
        AnswerOption.objects.filter(pk=wrong_option.pk).update(is_correct=True)

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_rejects_feedback_when_multiple_correct_options(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()
        self.answer(correct_option)

        AnswerOption.objects.filter(pk=wrong_option.pk).update(is_correct=True)

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_rejects_feedback_when_correct_option_missing(self):
        self.start(count=5)
        state, question, correct_option, _ = self.current_question_data()
        self.answer(correct_option)

        question.options.update(is_correct=False)

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_next_after_correct_answer_advances(self):
        self.start(count=5)
        self.answer_current(correct=True)

        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 1)
        self.assertFalse(state["answered"])
        self.assertIsNone(state["feedback"])
        self.assertFalse(state["completed"])
        self.assertEqual(state["correct_count"], 1)

    def test_next_after_incorrect_answer_advances(self):
        self.start(count=5)
        self.answer_current(correct=False)

        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 1)
        self.assertFalse(state["answered"])
        self.assertIsNone(state["feedback"])
        self.assertFalse(state["completed"])
        self.assertEqual(state["correct_count"], 0)

    def test_next_after_penultimate_question_opens_last(self):
        self.start(count=5)
        for _ in range(3):
            self.answer_current(correct=True)
            self.assertRedirects(
                self.next_question(),
                reverse("quiz:question"),
            )

        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 3)
        self.assertFalse(state["completed"])

        self.answer_current(correct=True)
        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 4)
        self.assertFalse(state["completed"])
        self.assertFalse(state["answered"])
        self.assertIsNone(state["feedback"])

    def test_next_after_last_question_completes(self):
        self.start(count=5)
        for _ in range(4):
            self.answer_current(correct=True)
            self.next_question()

        self.answer_current(correct=True)
        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:result"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], len(state["question_ids"]))
        self.assertEqual(state["current_index"], 5)
        self.assertTrue(state["completed"])
        self.assertFalse(state["answered"])
        self.assertIsNone(state["feedback"])
        self.assertEqual(state["correct_count"], 5)

    def test_result_calculates_correct_count_and_percent(self):
        response = self.play_quiz([True, True, True, False, False])
        self.assertRedirects(response, reverse("quiz:result"))

        result = self.client.get(reverse("quiz:result"))

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.context["correct_count"], 3)
        self.assertEqual(result.context["total"], 5)
        self.assertEqual(result.context["percent"], 60)

    def test_result_percent_zero_and_hundred(self):
        for correct_flags, expected_percent in (
            ([False] * 5, 0),
            ([True] * 5, 100),
        ):
            with self.subTest(expected_percent=expected_percent):
                self.play_quiz(correct_flags)
                result = self.client.get(reverse("quiz:result"))
                self.assertEqual(result.context["percent"], expected_percent)

    def test_next_without_answer_is_rejected(self):
        self.start(count=5)

        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 0)
        self.assertFalse(state["answered"])
        self.assertFalse(state["completed"])

    def test_repeated_next_does_not_advance(self):
        self.start(count=5)
        self.answer_current(correct=True)
        self.next_question()

        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 1)

        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 1)
        self.assertFalse(state["answered"])
        self.assertFalse(state["completed"])

    def test_next_rejects_missing_attempt_id(self):
        self.start(count=5)
        self.answer_current(correct=True)

        response = self.client.post(reverse("quiz:next"), {})

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 0)
        self.assertTrue(state["answered"])
        self.assertIsNotNone(state["feedback"])

    def test_next_rejects_wrong_attempt_id(self):
        self.start(count=5)
        self.answer_current(correct=True)

        response = self.next_question(attempt_id="wrong-attempt")

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 0)
        self.assertTrue(state["answered"])
        self.assertIsNotNone(state["feedback"])

    def test_next_ignores_client_supplied_state_parameters(self):
        self.start(count=5)
        self.answer_current(correct=True)
        state = self.client.session["quiz_state"]

        response = self.client.post(
            reverse("quiz:next"),
            {
                "attempt_id": state["attempt_id"],
                "current_index": 999,
                "question_id": 123,
                "correct_count": 999,
            },
        )

        self.assertRedirects(response, reverse("quiz:question"))
        state = self.client.session["quiz_state"]
        self.assertEqual(state["current_index"], 1)
        self.assertEqual(state["correct_count"], 1)
        self.assertFalse(state["completed"])

    def test_next_requires_post(self):
        response = self.client.get(reverse("quiz:next"))

        self.assertEqual(response.status_code, 405)

    def test_next_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)

        response = client.post(
            reverse("quiz:next"),
            {"attempt_id": "some-attempt"},
        )

        self.assertEqual(response.status_code, 403)

    def test_next_without_session_redirects_home(self):
        response = self.client.post(
            reverse("quiz:next"),
            {"attempt_id": "some-attempt"},
        )

        self.assertRedirects(response, reverse("quiz:home"))

    def test_next_with_corrupted_session_clears_it(self):
        session = self.client.session
        session["quiz_state"] = {"bad": "state"}
        session.save()

        response = self.client.post(
            reverse("quiz:next"),
            {"attempt_id": "some-attempt"},
        )

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_next_after_completion_redirects_to_result(self):
        self.play_quiz([True] * 5)
        state = self.client.session["quiz_state"]

        response = self.client.post(
            reverse("quiz:next"),
            {"attempt_id": state["attempt_id"]},
        )

        self.assertRedirects(response, reverse("quiz:result"))
        state = self.client.session["quiz_state"]
        self.assertTrue(state["completed"])
        self.assertEqual(state["current_index"], 5)

    def test_next_rejects_feedback_inconsistent_with_db(self):
        self.start(count=5)
        state, question, correct_option, wrong_option = self.current_question_data()
        self.answer(correct_option)

        AnswerOption.objects.filter(pk=correct_option.pk).update(is_correct=False)
        AnswerOption.objects.filter(pk=wrong_option.pk).update(is_correct=True)

        response = self.next_question()

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_question_after_completion_redirects_to_result(self):
        self.play_quiz([True] * 5)

        response = self.client.get(reverse("quiz:question"))

        self.assertRedirects(response, reverse("quiz:result"))

    def test_result_requires_completion(self):
        self.start(count=5)

        response = self.client.get(reverse("quiz:result"))

        self.assertRedirects(response, reverse("quiz:question"))

    def test_result_without_session_redirects_home(self):
        response = self.client.get(reverse("quiz:result"))

        self.assertRedirects(response, reverse("quiz:home"))

    def test_result_with_corrupted_session_clears_it(self):
        session = self.client.session
        session["quiz_state"] = {"bad": "state"}
        session.save()

        response = self.client.get(reverse("quiz:result"))

        self.assertRedirects(response, reverse("quiz:home"))
        self.assertNotIn("quiz_state", self.client.session)

    def test_result_requires_get(self):
        response = self.client.post(reverse("quiz:result"))

        self.assertEqual(response.status_code, 405)

    def test_result_ignores_query_parameters(self):
        self.play_quiz([True, True, True, False, False])

        response = self.client.get(
            reverse("quiz:result"),
            {"correct_count": 999, "percent": 100},
        )

        self.assertEqual(response.context["correct_count"], 3)
        self.assertEqual(response.context["total"], 5)
        self.assertEqual(response.context["percent"], 60)

    def test_result_refresh_is_idempotent(self):
        self.play_quiz([True, True, True, False, False])
        first_state = dict(self.client.session["quiz_state"])

        self.client.get(reverse("quiz:result"))
        second_state = dict(self.client.session["quiz_state"])

        self.assertEqual(first_state, second_state)
        self.assertEqual(second_state["correct_count"], 3)
        self.assertTrue(second_state["completed"])

    def test_new_start_after_completion_replaces_state(self):
        self.play_quiz([True] * 5)
        old_attempt_id = self.client.session["quiz_state"]["attempt_id"]

        self.start(count=5)

        state = self.client.session["quiz_state"]
        self.assertNotEqual(state["attempt_id"], old_attempt_id)
        self.assertEqual(state["current_index"], 0)
        self.assertEqual(state["correct_count"], 0)
        self.assertFalse(state["answered"])
        self.assertIsNone(state["feedback"])
        self.assertFalse(state["completed"])
        self.assertEqual(len(state["question_ids"]), 5)

    def test_question_shows_next_button_after_answer(self):
        self.start(count=5)
        self.answer_current(correct=True)

        response = self.client.get(reverse("quiz:question"))

        self.assertContains(response, "Следующий вопрос")
        self.assertNotContains(response, "Показать результат")

    def test_question_shows_result_button_after_last_answer(self):
        self.start(count=5)
        for _ in range(4):
            self.answer_current(correct=True)
            self.next_question()

        self.answer_current(correct=True)
        response = self.client.get(reverse("quiz:question"))

        self.assertContains(response, "Показать результат")
        self.assertNotContains(response, "Следующий вопрос")
