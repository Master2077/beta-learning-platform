from django.db import migrations, models
from django.utils import timezone


class Migration(migrations.Migration):
    dependencies = [
        ("materials", "0006_course_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="course",
            name="updated_at",
            field=models.DateTimeField(
                auto_now=True,
                default=timezone.now,
                verbose_name="дата последнего обновления",
            ),
            preserve_default=False,
        ),
    ]
