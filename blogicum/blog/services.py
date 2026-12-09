from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import Post

POSTS_PER_PAGE = 10


def get_published_posts(queryset=None):
    """Оставляет посты, доступные всем посетителям на момент запроса."""
    if queryset is None:
        queryset = Post.objects.all()
    return queryset.filter(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True,
    )


def with_comment_count(queryset):
    """Считает комментарии в БД и явно задаёт порядок перед пагинацией."""
    return (
        queryset.select_related('author', 'category', 'location')
        .annotate(comment_count=Count('comments'))
        .order_by(*Post._meta.ordering, '-pk')
    )


def paginate_posts(request, queryset):
    return Paginator(queryset, POSTS_PER_PAGE).get_page(
        request.GET.get('page'),
    )


def get_visible_post(request, post_id):
    """Автор видит свой пост всегда, остальные — только опубликованный."""
    queryset = Post.objects.select_related('author', 'category', 'location')
    post = get_object_or_404(queryset, pk=post_id)
    if request.user != post.author:
        post = get_object_or_404(get_published_posts(queryset), pk=post_id)
    return post
