from django.urls import path

from . import views

app_name = "quiz"

urlpatterns = [
    path("", views.home, name="home"),
    path("quiz/start/", views.start_quiz, name="start"),
    path("quiz/question/", views.question, name="question"),
    path("quiz/answer/", views.answer, name="answer"),
    path("quiz/next/", views.next_question, name="next"),
    path("quiz/result/", views.result, name="result"),
]
