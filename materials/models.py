from django.db import models


class Course(models.Model):
    title = models.CharField("название", max_length=255)
    preview = models.ImageField("превью", upload_to="courses/previews/", blank=True)
    description = models.TextField("описание", blank=True)

    def __str__(self):
        return self.title


class Lesson(models.Model):
    title = models.CharField("название", max_length=255)
    description = models.TextField("описание", blank=True)
    preview = models.ImageField("превью", upload_to="lessons/previews/", blank=True)
    video_url = models.URLField("ссылка на видео", max_length=500, blank=True)

    def __str__(self):
        return self.title
