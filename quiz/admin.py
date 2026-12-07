from django.contrib import admin
from django.db.models import Count

from .forms import BaseAnswerOptionInlineFormSet
from .models import AnswerOption, Question, Topic


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    formset = BaseAnswerOptionInlineFormSet
    fields = ("text", "is_correct", "sort_order")
    extra = 0
    min_num = 4
    max_num = 4
    validate_min = True
    validate_max = True
    can_delete = False
    ordering = ("sort_order", "id")
    verbose_name = "вариант ответа"
    verbose_name_plural = "варианты ответа"

    def get_extra(self, request, obj=None, **kwargs):
        if obj is None:
            return 4
        return max(0, 4 - obj.options.count())


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sort_order", "question_count")
    search_fields = ("name", "slug")
    ordering = ("sort_order", "name")
    prepopulated_fields = {"slug": ("name",)}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            question_count=Count("questions")
        )

    @admin.display(description="Вопросов", ordering="question_count")
    def question_count(self, obj):
        return obj.question_count


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = (
        "external_id",
        "topic",
        "short_text",
        "is_active",
        "option_count",
    )
    list_filter = ("topic", "is_active")
    search_fields = ("external_id", "text", "explanation")
    list_select_related = ("topic",)
    inlines = (AnswerOptionInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("topic").annotate(
            option_count=Count("options")
        )

    @admin.display(description="Текст", ordering="text")
    def short_text(self, obj):
        return obj.text[:80]

    @admin.display(description="Вариантов", ordering="option_count")
    def option_count(self, obj):
        return obj.option_count
