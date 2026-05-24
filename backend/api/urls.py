from django.urls import path
from .views import (
    chat,
    confirm,
    confirm_workflow,
    telegram_webhook,
    workflows,
)

urlpatterns = [
    path('chat/', chat, name='chat'),
    path('chat/confirm/', confirm, name='confirm'),
    path('chat/confirm_workflow/', confirm_workflow, name='confirm_workflow'),
    path('telegram/webhook/', telegram_webhook, name='telegram_webhook'),
    path('workflows/', workflows, name='workflows'),
]
