import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from django.conf import settings
from django.db.models import Q
from chat.models import EmailContact


def _resolve_email_recipient(raw):
    """Resolve a saved contact name to an email, or pass through valid addresses."""
    if raw is None:
        return None, "Missing recipient"
    s = str(raw).strip()
    if not s:
        return None, "Missing recipient"
    if "@" in s:
        return s, None
    exact = EmailContact.objects.filter(name__iexact=s).exclude(
        Q(name="") | Q(name__isnull=True)
    )
    if exact.count() == 1:
        return exact.first().email, None
    if exact.count() > 1:
        return None, f"Multiple contacts named like '{s}'. Use the email address."
    partial = EmailContact.objects.filter(name__icontains=s).exclude(
        Q(name="") | Q(name__isnull=True)
    )
    if partial.count() == 1:
        return partial.first().email, None
    if partial.count() > 1:
        return None, f"Multiple contacts match '{s}'. Use the full email address."
    return None, f"No saved contact matches '{s}'. Use an email or save the contact first."


def send_email(to, subject, body):
    """Send email via SMTP. Supports single email or list of emails."""
    try:
        # Normalize to list
        if not isinstance(to, list):
            to_list = [to]
        else:
            to_list = to

        resolved_list = []
        for item in to_list:
            email, err = _resolve_email_recipient(item)
            if err:
                return {"success": False, "error": err}
            resolved_list.append(email)
        to_list = resolved_list

        if not to_list:
            return {"success": False, "error": "No recipients provided"}
        
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT)
        server.starttls()
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        
        results = []
        for recipient in to_list:
            try:
                msg = MIMEMultipart()
                msg['From'] = settings.SMTP_USER
                msg['To'] = recipient
                msg['Subject'] = subject
                msg.attach(MIMEText(body, 'plain'))
                
                server.send_message(msg)
                results.append({"recipient": recipient, "success": True})
            except Exception as e:
                results.append({"recipient": recipient, "success": False, "error": str(e)})
        
        server.quit()
        
        success_count = sum(1 for r in results if r["success"])
        
        return {
            "success": success_count > 0,
            "message": f"Email sent to {success_count}/{len(to_list)} recipient(s)",
            "results": results
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def save_email_contact(email, name=""):
    """Save an email contact to the database."""
    try:
        if not email or '@' not in email:
            return {"success": False, "error": "Invalid email address"}
        
        contact, created = EmailContact.objects.update_or_create(
            email=email,
            defaults={"name": name}
        )
        return {
            "success": True,
            "created": created,
            "email": contact.email,
            "name": contact.name,
            "message": f"Contact {'created' if created else 'updated'}: {name} <{email}>"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def get_email_list():
    """Get list of saved email contacts."""
    try:
        contacts = EmailContact.objects.all().values('id', 'email', 'name', 'created_at')
        contact_list = list(contacts)
        
        if not contact_list:
            return {
                "success": False,
                "error": "No saved email contacts. Use save_email_contact to add some."
            }
        
        return {
            "success": True,
            "contacts": contact_list,
            "count": len(contact_list)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
