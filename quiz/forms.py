from django import forms
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

from .models import Topic

QUESTION_COUNT_CHOICES = (5, 10, 20)


class StartQuizForm(forms.Form):
    topic = forms.ModelChoiceField(
        queryset=Topic.objects.all(),
        error_messages={
            "required": "Выберите тему.",
            "invalid_choice": "Тема не найдена.",
        },
    )
    count = forms.TypedChoiceField(
        choices=tuple((count, str(count)) for count in QUESTION_COUNT_CHOICES),
        coerce=int,
        error_messages={
            "required": "Выберите количество вопросов.",
            "invalid_choice": "Недопустимое количество вопросов.",
        },
    )

    def clean(self):
        cleaned_data = super().clean()
        topic = cleaned_data.get("topic")
        count = cleaned_data.get("count")

        if topic is not None and count is not None:
            active_count = topic.questions.filter(is_active=True).count()
            if active_count < count:
                self.add_error(
                    "count",
                    f"В теме доступно только {active_count} активных вопросов.",
                )

        return cleaned_data


class AnswerForm(forms.Form):
    attempt_id = forms.CharField(
        max_length=64,
        error_messages={"required": "Не указан идентификатор попытки."},
    )
    option_id = forms.IntegerField(
        min_value=1,
        error_messages={
            "required": "Выберите вариант ответа.",
            "invalid": "Некорректный вариант ответа.",
            "min_value": "Некорректный вариант ответа.",
        },
    )


class AttemptForm(forms.Form):
    attempt_id = forms.CharField(
        max_length=64,
        error_messages={"required": "Не указан идентификатор попытки."},
    )


class BaseAnswerOptionInlineFormSet(BaseInlineFormSet):
    default_error_messages = {
        "too_few_forms": "У вопроса должно быть ровно 4 варианта ответа.",
        "too_many_forms": "У вопроса должно быть ровно 4 варианта ответа.",
    }

    def clean(self):
        super().clean()

        if any(self.errors):
            return

        options = [
            form
            for form in self.forms
            if form.cleaned_data and not form.cleaned_data.get("DELETE", False)
        ]

        if len(options) != 4:
            raise ValidationError("У вопроса должно быть ровно 4 варианта ответа.")

        correct_count = sum(
            1 for form in options if form.cleaned_data.get("is_correct")
        )
        if correct_count != 1:
            raise ValidationError(
                "У вопроса должен быть ровно один правильный вариант ответа."
            )
