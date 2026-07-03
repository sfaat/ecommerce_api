import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger("email")


def send_email(to: str, subject: str, html_body: str) -> None:
    """Synchronous SMTP send — always run via FastAPI BackgroundTasks
    (or Celery in high-volume production) so it never blocks a request.
    """
    if not settings.EMAIL_ENABLED:
        logger.info("[EMAIL disabled] to=%s subject=%r", to, subject)
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.EMAIL_FROM, [to], msg.as_string())
    except Exception:
        # Never let email failures break the request flow
        logger.exception("Failed to send email to %s", to)


def welcome_email(to: str, name: str) -> None:
    send_email(to, "Welcome to our store!",
               f"<h2>Hi {name},</h2><p>Your account has been created successfully.</p>")


def order_confirmation_email(to: str, name: str, order_id: int, total: str) -> None:
    send_email(to, f"Order #{order_id} confirmed",
               f"<h2>Thanks {name}!</h2><p>Your order <b>#{order_id}</b> "
               f"totalling <b>{total}</b> has been received.</p>")


def order_status_email(to: str, name: str, order_id: int, status: str) -> None:
    send_email(to, f"Order #{order_id} update",
               f"<p>Hi {name}, your order <b>#{order_id}</b> is now: <b>{status}</b>.</p>")
