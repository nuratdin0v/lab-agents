from django.db import models


class Topic(models.Model):
    name = models.CharField("название", max_length=120, unique=True)
    slug = models.SlugField("slug", max_length=120, unique=True)
    description = models.TextField("описание", blank=True)
    sort_order = models.PositiveSmallIntegerField("порядок", default=0)

    class Meta:
        ordering = ("sort_order", "name")
        verbose_name = "тема"
        verbose_name_plural = "темы"

    def __str__(self):
        return self.name


class Question(models.Model):
    topic = models.ForeignKey(
        Topic,
        on_delete=models.CASCADE,
        related_name="questions",
        verbose_name="тема",
    )
    external_id = models.CharField(
        "внешний идентификатор", max_length=100, unique=True
    )
    text = models.TextField("текст вопроса")
    explanation = models.TextField("пояснение", blank=True)
    is_active = models.BooleanField("активен", default=True)

    class Meta:
        ordering = ("topic__sort_order", "topic__name", "external_id")
        verbose_name = "вопрос"
        verbose_name_plural = "вопросы"

    def __str__(self):
        return f"{self.external_id}: {self.text[:80]}"


class AnswerOption(models.Model):
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="options",
        verbose_name="вопрос",
    )
    text = models.CharField("текст варианта", max_length=255)
    is_correct = models.BooleanField("правильный", default=False)
    sort_order = models.PositiveSmallIntegerField("порядок", default=0)

    class Meta:
        ordering = ("sort_order", "id")
        verbose_name = "вариант ответа"
        verbose_name_plural = "варианты ответа"

    def __str__(self):
        return self.text[:80]
