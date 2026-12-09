from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from blog.models import Category, Comment, Location, Post, User


class Command(BaseCommand):
    help = 'Добавляет учебные данные для показа проекта, не удаляя имеющиеся.'

    @transaction.atomic
    def handle(self, *args, **options):
        call_command('prepare_static')
        author = self.get_user('demo.author', 'Лев', 'Шевчук')
        reader = self.get_user('demo.reader', 'Иван', 'Петров')
        admin = self.get_user('demo.admin', 'Администратор', '')
        admin.is_staff = admin.is_superuser = True
        admin.save(update_fields=['is_staff', 'is_superuser'])
        category, _ = Category.objects.get_or_create(
            slug='demo-travel',
            defaults={
                'title': 'Путешествия',
                'description': 'Учебные заметки о поездках и прогулках.',
            },
        )
        hidden_category, _ = Category.objects.get_or_create(
            slug='demo-hidden',
            defaults={
                'title': 'Закрытая категория',
                'description': 'Проверка снятой с публикации категории.',
                'is_published': False,
            },
        )
        location, _ = Location.objects.get_or_create(name='Санкт-Петербург')
        hidden_location, _ = Location.objects.get_or_create(
            name='Учебная скрытая локация',
            defaults={'is_published': False},
        )
        now = timezone.now()
        for number in range(1, 13):
            post = self.get_post(
                author, category, location,
                f'Прогулка по городу — заметка {number:02}',
                now - timedelta(days=number),
            )
            if number == 1:
                self.add_image(post)
                for user, text in [
                    (author, 'Здесь можно проверить порядок комментариев.'),
                    (reader, 'Спасибо за рассказ! Хочу побывать здесь.'),
                ]:
                    Comment.objects.get_or_create(
                        post=post, author=user, text=text,
                    )
        self.get_post(
            author, category, location, 'Отложенный пост',
            now + timedelta(days=3650),
        )
        self.get_post(
            author, category, location, 'Пост снят с публикации',
            now - timedelta(hours=1), is_published=False,
        )
        self.get_post(
            author, hidden_category, location, 'Пост закрытой категории',
            now - timedelta(hours=2),
        )
        self.get_post(
            reader, category, hidden_location, 'Пост другого автора',
            now - timedelta(hours=3),
        )
        self.stdout.write(self.style.SUCCESS(
            'Данные готовы. Локальные учебные аккаунты: '
            'demo.author, demo.reader, demo.admin. Пароль: Demo-Zachet-2026!',
        ))

    @staticmethod
    def get_user(username, first_name, last_name):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                'first_name': first_name,
                'last_name': last_name,
                'email': f'{username}@example.com',
            },
        )
        if created:
            user.set_password('Demo-Zachet-2026!')
            user.save()
        return user

    @staticmethod
    def get_post(author, category, location, title, pub_date, **extra):
        post, _ = Post.objects.get_or_create(
            author=author, title=title,
            defaults={
                'category': category, 'location': location,
                'pub_date': pub_date,
                'text': (
                    'Сегодня я прогулялся по знакомым улицам и нашёл '
                    'новый маршрут. В центре много интересных мест: '
                    'скверы, небольшие музеи и уютные набережные.\n\n'
                    'Эта заметка подготовлена для демонстрации полного '
                    'текста, изображения, комментариев и прав доступа.'
                ),
                **extra,
            },
        )
        return post

    @staticmethod
    def add_image(post):
        if post.image and (settings.MEDIA_ROOT / post.image.name).is_file():
            return
        image = Image.new('RGB', (960, 480), '#d9ecf7')
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 330, 960, 480), fill='#8cc0ae')
        for x, height in [(80, 200), (240, 150), (460, 230), (700, 180)]:
            draw.rectangle((x, height, x + 120, 330), fill='#5a7f9a')
        draw.ellipse((780, 40, 880, 140), fill='#f4ce79')
        stream = BytesIO()
        image.save(stream, format='PNG')
        post.image.save('city.png', ContentFile(stream.getvalue()), save=True)
