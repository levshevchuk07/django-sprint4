from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse
from django.utils import timezone
from PIL import Image

from blog.forms import PostForm
from blog.models import Category, Comment, Location, Post, User
from blog.services import get_published_posts, with_comment_count
from pages.views import server_error

pytestmark = pytest.mark.django_db


@pytest.fixture
def data():
    author = User.objects.create_user(
        'author.name+one', email='author@example.com',
        password='Author-12345!',
    )
    stranger = User.objects.create_user(
        'stranger', password='Reader-12345!',
    )
    category = Category.objects.create(title='Категория', slug='category')
    location = Location.objects.create(name='Локация')
    post = Post.objects.create(
        title='Открытый пост', text='Полный текст публикации', author=author,
        category=category, location=location,
        pub_date=timezone.now() - timedelta(days=1),
    )
    comment = Comment.objects.create(
        text='Первый комментарий', post=post, author=stranger,
    )
    return author, stranger, category, location, post, comment


@pytest.mark.parametrize('hidden_reason', ['post', 'category', 'future'])
@pytest.mark.parametrize('visitor', ['author', 'stranger', 'anonymous'])
def test_hidden_post_visibility(data, client, hidden_reason, visitor):
    author, stranger, category, _, post, _ = data
    if hidden_reason == 'post':
        post.is_published = False
    elif hidden_reason == 'category':
        category.is_published = False
        category.save()
    else:
        post.pub_date = timezone.now() + timedelta(days=1)
    post.save()
    if visitor != 'anonymous':
        client.force_login(author if visitor == 'author' else stranger)
    detail = client.get(reverse('blog:post_detail', args=[post.pk]))
    assert detail.status_code == (200 if visitor == 'author' else 404)
    profile = client.get(reverse('blog:profile', args=[author.username]))
    assert (post in profile.context['page_obj']) == (visitor == 'author')
    assert post not in client.get(reverse('blog:index')).context['page_obj']


@pytest.mark.parametrize('route', [
    'blog:create_post', 'blog:edit_post', 'blog:delete_post',
    'blog:add_comment', 'blog:edit_comment', 'blog:delete_comment',
    'blog:edit_profile',
])
def test_anonymous_cannot_mutate(data, client, route):
    _, _, _, _, post, comment = data
    args = []
    if route in {'blog:edit_post', 'blog:delete_post', 'blog:add_comment'}:
        args = [post.pk]
    elif route in {'blog:edit_comment', 'blog:delete_comment'}:
        args = [post.pk, comment.pk]
    response = client.post(reverse(route, args=args), {'text': 'Взлом'})
    assert response.status_code == 302
    assert response.url.startswith(reverse('login'))
    assert Post.objects.count() == Comment.objects.count() == 1


@pytest.mark.parametrize('route', ['blog:edit_post', 'blog:delete_post'])
def test_stranger_cannot_change_post(data, client, route):
    _, stranger, _, _, post, _ = data
    client.force_login(stranger)
    response = client.post(reverse(route, args=[post.pk]), {'title': 'Чужой'})
    assert response.url == reverse('blog:post_detail', args=[post.pk])
    post.refresh_from_db()
    assert post.title == 'Открытый пост'


@pytest.mark.parametrize('route', ['blog:edit_comment', 'blog:delete_comment'])
def test_post_author_cannot_change_others_comment(data, client, route):
    author, _, _, _, post, comment = data
    client.force_login(author)
    response = client.post(
        reverse(route, args=[post.pk, comment.pk]), {'text': 'Чужой'},
    )
    assert response.url == reverse('blog:post_detail', args=[post.pk])
    comment.refresh_from_db()
    assert comment.text == 'Первый комментарий'


@pytest.mark.parametrize('kind', ['post', 'comment'])
def test_deletion_requires_confirmation_post(data, client, kind):
    author, stranger, _, _, post, comment = data
    if kind == 'post':
        client.force_login(author)
        url = reverse('blog:delete_post', args=[post.pk])
        model, item = Post, post
    else:
        client.force_login(stranger)
        url = reverse('blog:delete_comment', args=[post.pk, comment.pk])
        model, item = Comment, comment
    assert client.get(url).status_code == 200
    assert model.objects.filter(pk=item.pk).exists()
    assert client.post(url).status_code == 302
    assert not model.objects.filter(pk=item.pk).exists()


@pytest.mark.parametrize('route', ['blog:edit_comment', 'blog:delete_comment'])
def test_comment_must_belong_to_url_post(data, client, route):
    author, stranger, category, _, post, comment = data
    other = Post.objects.create(
        title='Другой пост', text='Текст', author=author, category=category,
        pub_date=timezone.now(),
    )
    client.force_login(stranger)
    response = client.post(
        reverse(route, args=[other.pk, comment.pk]), {'text': 'Замена'},
    )
    assert response.status_code == 404
    assert Comment.objects.filter(pk=comment.pk, post=post).exists()


@pytest.mark.parametrize('page', ['index', 'profile', 'category_posts'])
def test_counts_pagination_and_stable_order(data, client, page):
    author, _, category, _, post, _ = data
    posts = [Post.objects.create(
        title=f'Пост {n}', text='Текст', author=author, category=category,
        pub_date=post.pub_date,
    ) for n in range(12)]
    Comment.objects.create(text='Ещё один', author=author, post=post)
    args = {'index': [], 'profile': [author.username],
            'category_posts': [category.slug]}[page]
    url = reverse(f'blog:{page}', args=args)
    first = client.get(url).context['page_obj']
    second = client.get(url, {'page': 2}).context['page_obj']
    assert len(first) == 10 and len(second) == 3
    ids = [p.pk for p in first] + [p.pk for p in second]
    assert ids == sorted([post.pk] + [p.pk for p in posts], reverse=True)
    assert {p.pk: p.comment_count for p in second}[post.pk] == 2
    assert client.get(url, {'page': 'oops'}).context['page_obj'].number == 1
    assert client.get(url, {'page': 999}).context['page_obj'].number == 2


def test_count_is_one_aggregate_query(data):
    with CaptureQueriesContext(connection) as queries:
        posts = list(with_comment_count(get_published_posts()))
        assert posts[0].comment_count == 1
        assert posts[0].author.username
    assert len(queries) == 1


def test_form_is_editable_without_author_or_created_at():
    fields = PostForm().fields
    assert {'is_published', 'pub_date', 'image'} <= fields.keys()
    assert {'author', 'created_at'}.isdisjoint(fields)


def test_create_image_and_author_cannot_be_forged(data, client, tmp_path):
    author, stranger, category, _, _, _ = data
    image = BytesIO()
    Image.new('RGB', (12, 12)).save(image, format='PNG')
    client.force_login(author)
    with override_settings(MEDIA_ROOT=tmp_path):
        response = client.post(reverse('blog:create_post'), {
            'title': 'Новая публикация', 'text': 'Текст с изображением',
            'pub_date': '2035-01-02T15:40', 'category': category.pk,
            'is_published': True, 'author': stranger.pk,
            'image': SimpleUploadedFile('photo.png', image.getvalue(),
                                        content_type='image/png'),
        })
        assert response.url == reverse(
            'blog:profile', args=[author.username],
        )
        post = Post.objects.get(title='Новая публикация')
        assert post.author == author and post.image.storage.exists(
            post.image.name,
        )
        assert timezone.localtime(post.pub_date).hour == 15


def test_invalid_form_does_not_save(data, client):
    client.force_login(data[0])
    response = client.post(
        reverse('blog:create_post'), {'title': 'Без текста'},
    )
    assert response.status_code == 200 and response.context['form'].errors
    assert Post.objects.count() == 1


def test_deleted_category_keeps_post_and_renders_for_author(data, client):
    author, _, category, location, post, _ = data
    category.delete()
    location.delete()
    post.refresh_from_db()
    assert post.category is None and post.location is None
    client.force_login(author)
    detail = client.get(reverse('blog:post_detail', args=[post.pk]))
    profile = client.get(reverse('blog:profile', args=[author.username]))
    assert detail.status_code == profile.status_code == 200


def test_admin_and_username_converter(data, client):
    assert all(admin.site.is_registered(m)
               for m in [Category, Location, Post, Comment])
    assert isinstance(admin.site._registry[User], UserAdmin)
    url = reverse('blog:profile', args=[data[0].username])
    assert resolve(url).kwargs == {'username': data[0].username}
    assert client.get(url).status_code == 200


def test_comments_oldest_first_and_invalid_comment(data, client):
    author, stranger, _, _, post, first = data
    second = Comment.objects.create(text='Второй', author=author, post=post)
    response = client.get(reverse('blog:post_detail', args=[post.pk]))
    assert list(response.context['comments']) == [first, second]
    client.force_login(stranger)
    response = client.post(reverse('blog:add_comment', args=[post.pk]), {})
    assert response.context['form'].errors and Comment.objects.count() == 2
    response = client.get(reverse('blog:add_comment', args=[post.pk]))
    assert response.status_code == 405


def test_csrf_404_and_500_templates(data):
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(data[0])
    response = csrf_client.post(reverse('blog:create_post'), {'title': 'CSRF'})
    assert response.status_code == 403
    assert 'pages/403csrf.html' in [t.name for t in response.templates]
    with override_settings(DEBUG=False):
        response = csrf_client.get(reverse('blog:post_detail', args=[999999]))
    assert response.status_code == 404
    assert 'pages/404.html' in [t.name for t in response.templates]
    request = RequestFactory().get(reverse('blog:index'))
    assert server_error(request).status_code == 500
    with override_settings(DEBUG=False), patch(
        'blog.views.get_published_posts', side_effect=RuntimeError('test'),
    ):
        response = Client(raise_request_exception=False).get(
            reverse('blog:index'),
        )
    assert response.status_code == 500
    assert 'pages/500.html' in [t.name for t in response.templates]


def test_password_reset_writes_real_file(data, client, tmp_path):
    with override_settings(
        EMAIL_BACKEND='django.core.mail.backends.filebased.EmailBackend',
        EMAIL_FILE_PATH=tmp_path,
    ):
        response = client.post(reverse('password_reset'), {
            'email': data[0].email,
        })
    assert response.url == reverse('password_reset_done')
    messages = list(tmp_path.iterdir())
    assert len(messages) == 1
    text = messages[0].read_text(encoding='utf-8')
    assert data[0].email in text and 'reset' in text


def test_registration_and_profile_edit(data, client):
    response = client.post(reverse('registration'), {
        'username': 'new.user', 'password1': 'New-Password-12345!',
        'password2': 'New-Password-12345!',
    })
    assert response.url == reverse('login')
    assert client.login(username='new.user', password='New-Password-12345!')
    response = client.post(reverse('blog:edit_profile'), {
        'username': 'changed.user', 'first_name': 'Новое', 'last_name': 'Имя',
        'email': 'new@example.com', 'is_staff': True,
    })
    assert response.url == reverse('blog:profile', args=['changed.user'])
    user = User.objects.get(username='changed.user')
    assert not user.is_staff and user.email == 'new@example.com'
