from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet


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
