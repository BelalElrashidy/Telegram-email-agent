from django.db import models

class Workflow(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField()
    schema_json = models.JSONField()
    embedding = models.TextField(null=True, blank=True)  # Simple text-based similarity for now
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'workflows'

    def __str__(self):
        return self.name


class TelegramChat(models.Model):
    chat_id = models.BigIntegerField(unique=True)
    chat_name = models.CharField(max_length=255, blank=True)
    chat_type = models.CharField(max_length=50, default='private')  # private, group, supergroup, channel
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'telegram_chats'

    def __str__(self):
        return f"{self.chat_name} ({self.chat_id})"


class TelegramMessage(models.Model):
    chat = models.ForeignKey(TelegramChat, on_delete=models.CASCADE, related_name='messages')
    message_text = models.TextField()
    sender_name = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'telegram_messages'
        ordering = ['-created_at']

    def __str__(self):
        return f"Message from {self.sender_name} in {self.chat.chat_name}"


class EmailContact(models.Model):
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'email_contacts'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} <{self.email}>"
