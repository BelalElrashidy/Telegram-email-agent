import asyncio
import re
from telegram import Bot
from django.conf import settings
from django.db.models import Q
from chat.models import TelegramChat, TelegramMessage


def _resolve_telegram_chat_id(raw):
    """
    Map LLM/user input to a Telegram chat_id.
    Accepts int, numeric strings, or a saved chat_name (case-insensitive).
    """
    if raw is None:
        return None, "Missing chat id"
    if isinstance(raw, bool):
        return None, "Invalid chat id"
    if isinstance(raw, int):
        return raw, None
    if isinstance(raw, float) and raw == int(raw):
        return int(raw), None
    s = str(raw).strip()
    if not s:
        return None, "Empty chat id"
    if re.fullmatch(r"-?\d+", s):
        return int(s), None
    name = s
    exact = TelegramChat.objects.filter(chat_name__iexact=name).exclude(
        Q(chat_name="") | Q(chat_name__isnull=True)
    )
    if exact.count() == 1:
        return exact.first().chat_id, None
    if exact.count() > 1:
        return (
            None,
            f"Multiple chats named like '{name}'. Use the numeric ID from the list.",
        )
    partial = TelegramChat.objects.filter(chat_name__icontains=name).exclude(
        Q(chat_name="") | Q(chat_name__isnull=True)
    )
    if partial.count() == 1:
        return partial.first().chat_id, None
    if partial.count() > 1:
        return (
            None,
            f"Multiple chats match '{name}'. Use the numeric ID from the list.",
        )
    return (
        None,
        f"No saved chat matches '{name}'. Use the exact name or numeric ID from the list.",
    )


async def send_telegram_async(chat_id, message):
    """Send Telegram message asynchronously."""
    try:
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        await bot.send_message(chat_id=chat_id, text=message)
        return {"success": True, "message": f"Telegram message sent to {chat_id}"}
    except Exception as e:
        return {"success": False, "error": str(e)}

def send_telegram(chat_ids, message):
    """Synchronous wrapper for send_telegram. Supports single chat_id or list of chat_ids."""
    try:
        # Normalize to list
        if not isinstance(chat_ids, list):
            chat_ids = [chat_ids]

        if len(chat_ids) == 0:
            return {
                "success": False,
                "error": "No chat_ids provided. Use saved chats or run get_telegram_chats first.",
            }

        resolved = []
        for raw in chat_ids:
            cid, err = _resolve_telegram_chat_id(raw)
            if err:
                return {"success": False, "error": err}
            resolved.append(cid)
        chat_ids = resolved

        results = []
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        for chat_id in chat_ids:
            result = loop.run_until_complete(send_telegram_async(chat_id, message))
            results.append(result)

            # Save chat if not already saved
            if result["success"]:
                TelegramChat.objects.get_or_create(
                    chat_id=chat_id,
                    defaults={"chat_name": "", "chat_type": "private"}
                )
        
        loop.close()
        
        # Check if all succeeded
        all_success = all(r["success"] for r in results)
        if all_success:
            return {
                "success": True, 
                "message": f"Telegram message sent to {len(chat_ids)} chat(s)",
                "results": results
            }
        else:
            errors = [r["error"] for r in results if not r["success"]]
            return {
                "success": False,
                "error": f"Some messages failed: {'; '.join(errors)}",
                "results": results
            }
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_telegram_chats():
    """Get list of saved Telegram chats."""
    try:
        chats = TelegramChat.objects.all().values('id', 'chat_id', 'chat_name', 'chat_type')
        chat_list = list(chats)
        
        if not chat_list:
            return {
                "success": False,
                "error": "No saved Telegram chats. Users need to interact with the bot first (e.g., /start)."
            }
        
        return {
            "success": True,
            "chats": chat_list,
            "count": len(chat_list)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_telegram_messages(chat_id=None, limit=10):
    """Get recent Telegram messages."""
    try:
        messages = TelegramMessage.objects.select_related('chat').all()
        
        if chat_id:
            messages = messages.filter(chat__chat_id=chat_id)
        
        messages = messages[:limit]
        
        result = []
        for msg in messages:
            result.append({
                "id": msg.id,
                "chat_id": msg.chat.chat_id,
                "chat_name": msg.chat.chat_name,
                "sender_name": msg.sender_name,
                "message_text": msg.message_text,
                "created_at": msg.created_at.isoformat()
            })
        
        return {
            "success": True,
            "messages": result,
            "count": len(result)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def save_telegram_user(chat_id, chat_name="", chat_type="private"):
    """Save or update Telegram chat/user info when they interact with the bot."""
    try:
        chat, created = TelegramChat.objects.update_or_create(
            chat_id=chat_id,
            defaults={
                "chat_name": chat_name,
                "chat_type": chat_type
            }
        )
        return {
            "success": True,
            "created": created,
            "chat_id": chat.chat_id,
            "chat_name": chat.chat_name
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def save_telegram_message(chat_id, message_text, sender_name=""):
    """Save an incoming Telegram message."""
    try:
        chat = TelegramChat.objects.get(chat_id=chat_id)
        msg = TelegramMessage.objects.create(
            chat=chat,
            message_text=message_text,
            sender_name=sender_name
        )
        return {
            "success": True,
            "message_id": msg.id,
            "chat_id": chat_id
        }
    except TelegramChat.DoesNotExist:
        return {
            "success": False,
            "error": f"Chat {chat_id} not found. User must interact with bot first."
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
