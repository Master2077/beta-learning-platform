from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from users.permissions import MODERATOR_GROUP


class Command(BaseCommand):
    help = "Create the moderators group with view/change permissions for courses and lessons."

    @transaction.atomic
    def handle(self, *args, **options):
        permissions = Permission.objects.filter(
            content_type__app_label="materials",
            codename__in=["view_course", "change_course", "view_lesson", "change_lesson"],
        )
        if permissions.count() != 4:
            raise CommandError("Run migrate before creating groups.")
        group, _ = Group.objects.get_or_create(name=MODERATOR_GROUP)
        group.permissions.set(permissions)
        self.stdout.write(self.style.SUCCESS("The moderators group is ready."))
