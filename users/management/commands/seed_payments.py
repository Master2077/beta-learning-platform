from django.core.management.base import BaseCommand
from django.db import transaction
from materials.models import Course, Lesson
from users.models import Payment, User

class Command(BaseCommand):
    help = "Create demo payments; repeated runs do not duplicate data."

    @transaction.atomic
    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(email="payments-demo@example.com")
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        course, _ = Course.objects.get_or_create(title="Demo: Python", defaults={"owner": user})
        lesson, _ = Lesson.objects.get_or_create(title="Demo: Introduction", course=course, defaults={"owner": user})
        Payment.objects.get_or_create(user=user, course=course, lesson=None, amount="5000.00", payment_method="transfer")
        Payment.objects.get_or_create(user=user, course=None, lesson=lesson, amount="500.00", payment_method="cash")
        self.stdout.write(self.style.SUCCESS("Demo payments created."))
