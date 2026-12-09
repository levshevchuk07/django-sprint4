import shutil

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Копирует ресурсы оформления в локальную папку статики.'
    requires_system_checks = []

    def handle(self, *args, **options):
        source = settings.BASE_DIR.parent / 'resources'
        destination = settings.STATICFILES_DIRS[0]
        shutil.copytree(source, destination, dirs_exist_ok=True)
        self.stdout.write(self.style.SUCCESS('Статика подготовлена.'))
