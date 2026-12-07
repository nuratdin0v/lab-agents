import random
from uuid import uuid4

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .forms import QUESTION_COUNT_CHOICES, StartQuizForm
from .models import Question, Topic

QUIZ_SESSION_KEY = "quiz_state"


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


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

    feedback = state["feedback"]
    if feedback is not None and not isinstance(feedback, dict):
        return False
    if state["answered"] and not isinstance(feedback, dict):
        return False

    if state["completed"]:
        if state["current_index"] != total:
            return False
    elif not (0 <= state["current_index"] < total):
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
        messages.info(request, "Этот тест уже завершён.")
        return redirect("quiz:home")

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

    options = list(
        current_question.options.order_by("sort_order", "id").values("id", "text")
    )
    if len(options) != 4:
        request.session.pop(QUIZ_SESSION_KEY, None)
        messages.error(request, "Вопрос настроен некорректно. Начните тест заново.")
        return redirect("quiz:home")

    return render(
        request,
        "quiz/question.html",
        {
            "topic_name": state["topic_name"],
            "question": current_question,
            "options": options,
            "current_number": state["current_index"] + 1,
            "total": len(state["question_ids"]),
        },
    )
