# Блогикум

Учебный сайт публикаций: регистрация пользователей, профили, посты с
изображениями, отложенная публикация, комментарии и управление своим контентом.
Python 3.12, Django 5.1.1, SQLite. Версии зависимостей заданы в requirements.txt
официального прекода.

## Установка в Windows

Из корня репозитория в PowerShell:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe blogicum/manage.py prepare_static
.\venv\Scripts\python.exe blogicum/manage.py migrate
.\venv\Scripts\python.exe blogicum/manage.py runserver
```

Адрес локального сайта: http://127.0.0.1:8000/.
Повторный запуск: `powershell -ExecutionPolicy Bypass -File run.ps1`.
Остановка сервера: Ctrl+C в его терминале.

## Данные для демонстрации

```powershell
.\venv\Scripts\python.exe blogicum/manage.py prepare_demo
```

Команда добавляет 16 постов, два комментария и три локальных учебных аккаунта:
`demo.author`, `demo.reader`, `demo.admin`. Пароль: `Demo-Zachet-2026!`.
Последний аккаунт имеет доступ к админке. Это специально созданные демонстрационные
пользователи; их нельзя использовать на публичном сервере.
Повторный вызов не удаляет данные и не сбрасывает изменённые пароли.

Для загрузки исходных материалов курса вместо демонстрационных данных можно
использовать `python blogicum/manage.py loaddata db.json`.

## Проверки

```powershell
.\venv\Scripts\python.exe -m pytest
.\venv\Scripts\python.exe -m pytest tests blogicum/blog/tests
.\venv\Scripts\python.exe -m flake8 blogicum
.\venv\Scripts\python.exe blogicum/manage.py check
.\venv\Scripts\python.exe blogicum/manage.py makemigrations --check --dry-run
```

В `tests/` сохранены официальные тесты без изменений. Дополнительные проверки
прав доступа и критериев зачёта находятся в `blogicum/blog/tests/`.
GitLab CI запускает обе группы на Python 3.12.

## Устройство проекта

- `blogicum/blog/` — модели, формы, публикации, профили и комментарии.
- `blogicum/blog/services.py` — фильтрация публикаций, подсчёт комментариев,
  пагинация и проверка доступности поста.
- `blogicum/pages/` — информационные страницы на CBV и обработчики ошибок.
- `blogicum/templates/` — шаблоны страниц и стандартных сценариев авторизации.
- `resources/` — исходные ресурсы оформления из предыдущей части проекта.

Команда `prepare_static` копирует ресурсы в `blogicum/static/`. Эта папка,
как и `media/`, `sent_emails/`, база данных и виртуальное окружение, исключена
из Git. Оформление работает без обращения к CDN.

Шаблоны финального прекода перенесены в проект. Единственное исправление в них:
`includes/category_link.html` выводит «Без категории» после удаления категории
из админки. Это позволяет сохранить работоспособность поста при `SET_NULL`.

Письма восстановления пароля сохраняются в `blogicum/sent_emails/`, реальная
почта не отправляется. Для показа собственных страниц ошибок выключите DEBUG:

```powershell
$env:DJANGO_DEBUG = '0'
.\venv\Scripts\python.exe blogicum/manage.py runserver --insecure
```

`--insecure` нужен только для локального показа CSS при DEBUG=False.
После показа удалите переменную из текущего терминала:
`Remove-Item Env:DJANGO_DEBUG`.
Обработчик 500 проверяется автотестом; намеренно аварийного маршрута на сайте нет.

Это конфигурация для локального обучения. Публичное развёртывание требует
отдельных настроек сервера, секретов и актуализации зависимостей.
