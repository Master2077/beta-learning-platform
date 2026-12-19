# Создано Django 6.1.4, дата: 2026-12-17 07:45

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0004_payment_currency_payment_payment_url_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='payment',
            name='payment_status',
            field=models.CharField(choices=[('unknown', 'Не проверен'), ('unpaid', 'Не оплачен'), ('paid', 'Оплачен'), ('no_payment_required', 'Оплата не требуется')], default='unknown', max_length=20, verbose_name='статус оплаты'),
        ),
        migrations.AddField(
            model_name='payment',
            name='session_status',
            field=models.CharField(choices=[('unknown', 'Не проверена'), ('open', 'Открыта'), ('complete', 'Завершена'), ('expired', 'Истекла')], default='unknown', max_length=10, verbose_name='статус сессии'),
        ),
        migrations.AddField(
            model_name='payment',
            name='status_checked_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='время проверки статуса'),
        ),
    ]
