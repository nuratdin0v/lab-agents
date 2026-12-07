import random
from uuid import uuid4

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .forms import AnswerForm, AttemptForm, QUESTION_COUNT_CHOICES, StartQuizForm
from .models import Question, Topic

QUIZ_SESSION_KEY = "quiz_state"


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_feedback(feedback, question_id):
    if not isinstance(feedback, dict):
        return False

    required_keys = {
        "question_id",
        "selected_option_id",
        "selected_option_text",
        "correct_option_id",
        "correct_option_text",
        "is_correct",
        "message",
        "explanation",
    }
    if not required_keys.issubset(feedback):
        return False

    if not _is_int(feedback["question_id"]) or feedback["question_id"] != question_id:
        return False
    for key in ("selected_option_id", "correct_option_id"):
        if not _is_int(feedback[key]) or feedback[key] < 1:
            return False
    for key in ("selected_option_text", "correct_option_text", "message"):
        if not isinstance(feedback[key], str) or not feedback[key].strip():
            return False
    if not isinstance(feedback["is_correct"], bool):
        return False
    if not isinstance(feedback["explanation"], str):
        return False

    if feedback["is_correct"]:
        if feedback["selected_option_id"] != feedback["correct_option_id"]:
            return False
    elif feedback["selected_option_id"] == feedback["correct_option_id"]:
        return False

    return True


def _feedback_matches_db(feedback, question_id, options):
    if not _is_valid_feedback(feedback, question_id):
        return False
    if len(options) != 4:
        return False

    options_by_id = {option["id"]: option for option in options}
    selected_option = options_by_id.get(feedback["selected_option_id"])
    if selected_option is None:
        return False

    correct_options = [option for option in options if option["is_correct"]]
    if len(correct_options) != 1:
        return False

    correct_option = correct_options[0]
    if feedback["correct_option_id"] != correct_option["id"]:
        return False
    if selected_option["text"] != feedback["selected_option_text"]:
        return False
    if correct_option["text"] != feedback["correct_option_text"]:
        return False
    if (selected_option["id"] == correct_option["id"]) != feedback["is_correct"]:
        return False

    return True


def _is_valid_quiz_state(state):
    if not isinstance(state, dict):
        return False

    required_keys = {
        "attempt_id",
        "topic_id",
        "topic_name",
        "question_ids",
        "current_index",
        "correct_count",
        "answered",
        "feedback",
        "completed",
        "requested_count",
    }
    if not required_keys.issubset(state):
        return False

    if not isinstance(state["attempt_id"], str) or not state["attempt_id"].strip():
        return False
    if not _is_int(state["topic_id"]):
        return False
    if not isinstance(state["topic_name"], str) or not state["topic_name"].strip():
        return False

    question_ids = state["question_ids"]
    if not isinstance(question_ids, list) or not question_ids:
        return False
    if any(not _is_int(question_id) for question_id in question_ids):
        return False
    if len(set(question_ids)) != len(question_ids):
        return False

    if not _is_int(state["current_index"]):
        return False
    if not _is_int(state["correct_count"]):
        return False
    if not _is_int(state["requested_count"]):
        return False
    if state["requested_count"] not in QUESTION_COUNT_CHOICES:
        return False

    total = len(question_ids)
    if state["requested_count"] != total:
        return False
    if not (0 <= state["correct_count"] <= total):
        return False
    if not isinstance(state["answered"], bool):
        return False
    if not isinstance(state["completed"], bool):
        return False

    current_index = state["current_index"]
    answered = state["answered"]
    completed = state["completed"]
    feedback = state["feedback"]

    if completed:
        if current_index != total:
            return False
        if answered or feedback is not None:
            return False
    else:
        if not (0 <= current_index < total):
            return False
        if answered:
            if not _is_valid_feedback(feedback, question_ids[current_index]):
                return False
        elif feedback is not None:
            return False

    return True


def _load_quiz_state(request):
    state = request.session.get(QUIZ_SESSION_KEY)
    if state is None:
        return None, False

    if not _is_valid_quiz_state(state):
        request.session.pop(QUIZ_SESSION_KEY, None)
        return None, True

    return state, False


@never_cache
@require_GET
def home(request):
    topics = (
        Topic.objects.annotate(
            active_question_count=Count(
                "questions", filter=Q(questions__is_active=True)
            )
        )
        .order_by("sort_order", "name")
    )

    topic_cards = []
    for topic in topics:
        available_counts = [
            count
            for count in QUESTION_COUNT_CHOICES
            if count <= topic.active_question_count
        ]
        topic_cards.append(
            {
                "topic": topic,
                "active_question_count": topic.active_question_count,
                "available_counts": available_counts,
            }
        )

    state, invalid_state = _load_quiz_state(request)
    active_quiz = None

    if invalid_state:
        messages.error(request, "Состояние теста устарело. Начните новый тест.")
    elif state is not None and not state["completed"]:
        active_quiz = {
            "topic_name": state["topic_name"],
            "current_number": state["current_index"] + 1,
            "total": len(state["question_ids"]),
        }

    return render(
        request,
        "quiz/home.html",
        {
            "topic_cards": topic_cards,
            "active_quiz": active_quiz,
        },
    )


@require_POST
def start_quiz(request):
    form = StartQuizForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("quiz:home")

    topic = form.cleaned_data["topic"]
    count = form.cleaned_data["count"]

    active_question_ids = list(
        Question.objects.filter(topic=topic, is_active=True).values_list(
            "id", flat=True
        )
    )
    if len(active_question_ids) < count:
        messages.error(
            request,
            f"В теме «{topic.name}» недостаточно активных вопросов. "
            f"Доступно: {len(active_question_ids)}.",
        )
        return redirect("quiz:home")

    request.session[QUIZ_SESSION_KEY] = {
        "attempt_id": uuid4().hex,
        "topic_id": topic.pk,
        "topic_name": topic.name,
        "question_ids": random.sample(active_question_ids, count),
        "current_index": 0,
        "correct_count": 0,
        "answered": False,
        "feedback": None,
        "completed": False,
        "requested_count": count,
    }

    return redirect("quiz:question")


@never_cache
@require_GET
def question(request):
    state, invalid_state = _load_quiz_state(request)

    if state is None:
        if invalid_state:
            messages.error(request, "Состояние теста устарело. Начните новый тест.")
        else:
            messages.info(request, "Сначала выберите тему и количество вопросов.")
        return redirect("quiz:home")

    if state["completed"]:
        return redirect("quiz:result")

    question_id = state["question_ids"][state["current_index"]]
    current_question = (
        Question.objects.filter(
            pk=question_id,
            is_active=True,
            topic_id=state["topic_id"],
        )
        .only("id", "text")
        .first()
    )

    if current_question is None:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(request, "Вопрос больше недоступен. Начните тест заново.")
        return redirect("quiz:home")

    option_rows = list(
        current_question.options.order_by("sort_order", "id").values(
            "id", "text", "is_correct"
        )
    )
    if len(option_rows) != 4:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(request, "Вопрос настроен некорректно. Начните тест заново.")
        return redirect("quiz:home")

    if state["answered"] and not _feedback_matches_db(
        state["feedback"], current_question.pk, option_rows
    ):
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(
            request,
            "Данные ответа повреждены. Начните тест заново.",
        )
        return redirect("quiz:home")

    options = [
        {"id": option["id"], "text": option["text"]}
        for option in option_rows
    ]
    context = {
        "topic_name": state["topic_name"],
        "question": {
            "id": current_question.pk,
            "text": current_question.text,
        },
        "options": options,
        "current_number": state["current_index"] + 1,
        "total": len(state["question_ids"]),
        "attempt_id": state["attempt_id"],
    }
    if state["answered"]:
        context["feedback"] = state["feedback"]

    return render(request, "quiz/question.html", context)


@require_POST
def answer(request):
    state, invalid_state = _load_quiz_state(request)

    if state is None:
        if invalid_state:
            messages.error(request, "Состояние теста устарело. Начните новый тест.")
        else:
            messages.info(request, "Сначала выберите тему и количество вопросов.")
        return redirect("quiz:home")

    if state["completed"]:
        messages.info(request, "Этот тест уже завершён.")
        return redirect("quiz:home")

    if state["answered"]:
        messages.info(request, "Ответ на текущий вопрос уже отправлен.")
        return redirect("quiz:question")

    current_question = (
        Question.objects.filter(
            pk=state["question_ids"][state["current_index"]],
            is_active=True,
            topic_id=state["topic_id"],
        )
        .only("id", "text", "explanation")
        .first()
    )

    if current_question is None:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(request, "Вопрос больше недоступен. Начните тест заново.")
        return redirect("quiz:home")

    option_rows = list(
        current_question.options.order_by("sort_order", "id").values(
            "id", "text", "is_correct"
        )
    )
    if len(option_rows) != 4:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(
            request,
            "Вопрос настроен некорректно: нужно ровно 4 варианта ответа. "
            "Начните тест заново.",
        )
        return redirect("quiz:home")

    correct_options = [
        option for option in option_rows if option["is_correct"]
    ]
    if len(correct_options) != 1:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(
            request,
            "Вопрос настроен некорректно: нужен ровно один правильный вариант. "
            "Начните тест заново.",
        )
        return redirect("quiz:home")

    form = AnswerForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("quiz:question")

    if form.cleaned_data["attempt_id"] != state["attempt_id"]:
        messages.error(request, "Попытка устарела. Продолжите текущий тест.")
        return redirect("quiz:question")

    selected_option = next(
        (
            option
            for option in option_rows
            if option["id"] == form.cleaned_data["option_id"]
        ),
        None,
    )
    if selected_option is None:
        messages.error(
            request,
            "Выбранный вариант не относится к текущему вопросу.",
        )
        return redirect("quiz:question")

    correct_option = correct_options[0]
    is_correct = selected_option["id"] == correct_option["id"]
    state["answered"] = True
    state["feedback"] = {
        "question_id": current_question.pk,
        "selected_option_id": selected_option["id"],
        "selected_option_text": selected_option["text"],
        "correct_option_id": correct_option["id"],
        "correct_option_text": correct_option["text"],
        "is_correct": is_correct,
        "message": "Правильно!" if is_correct else "Неправильно",
        "explanation": current_question.explanation or "",
    }
    if is_correct:
        state["correct_count"] += 1
    request.session[QUIZ_SESSION_KEY] = state

    return redirect("quiz:question")


@require_POST
def next_question(request):
    state, invalid_state = _load_quiz_state(request)

    if state is None:
        if invalid_state:
            messages.error(request, "Состояние теста устарело. Начните новый тест.")
        else:
            messages.info(request, "Сначала выберите тему и количество вопросов.")
        return redirect("quiz:home")

    if state["completed"]:
        return redirect("quiz:result")

    if not state["answered"]:
        messages.info(request, "Сначала ответьте на текущий вопрос.")
        return redirect("quiz:question")

    form = AttemptForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("quiz:question")

    if form.cleaned_data["attempt_id"] != state["attempt_id"]:
        messages.error(request, "Попытка устарела. Продолжите текущий тест.")
        return redirect("quiz:question")

    current_question = (
        Question.objects.filter(
            pk=state["question_ids"][state["current_index"]],
            is_active=True,
            topic_id=state["topic_id"],
        )
        .only("id")
        .first()
    )
    if current_question is None:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(request, "Вопрос больше недоступен. Начните тест заново.")
        return redirect("quiz:home")

    option_rows = list(
        current_question.options.order_by("sort_order", "id").values(
            "id", "text", "is_correct"
        )
    )
    if not _feedback_matches_db(
        state["feedback"], current_question.pk, option_rows
    ):
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(
            request,
            "Данные ответа повреждены. Начните тест заново.",
        )
        return redirect("quiz:home")

    next_index = state["current_index"] + 1
    if next_index >= len(state["question_ids"]):
        state["current_index"] = len(state["question_ids"])
        state["answered"] = False
        state["feedback"] = None
        state["completed"] = True
        request.session[QUIZ_SESSION_KEY] = state
        return redirect("quiz:result")

    state["current_index"] = next_index
    state["answered"] = False
    state["feedback"] = None
    request.session[QUIZ_SESSION_KEY] = state
    return redirect("quiz:question")


@never_cache
@require_GET
def result(request):
    state, invalid_state = _load_quiz_state(request)

    if state is None:
        if invalid_state:
            messages.error(request, "Состояние теста устарело. Начните новый тест.")
        else:
            messages.info(request, "Сначала выберите тему и количество вопросов.")
        return redirect("quiz:home")

    if not state["completed"]:
        messages.info(request, "Сначала завершите текущий тест.")
        return redirect("quiz:question")

    total = len(state["question_ids"])
    correct_count = state["correct_count"]
    percent = round(correct_count * 100 / total)

    return render(
        request,
        "quiz/result.html",
        {
            "topic_name": state["topic_name"],
            "correct_count": correct_count,
            "total": total,
            "percent": percent,
        },
    )
