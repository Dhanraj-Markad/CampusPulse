"""Sends email through Gmail. Does nothing until MAIL_ADDRESS and MAIL_APP_PASSWORD are in .env."""
import os
import smtplib
import threading
from email.message import EmailMessage


def is_configured():
    return bool(os.getenv("MAIL_ADDRESS") and os.getenv("MAIL_APP_PASSWORD"))


def send_now(to, subject, body, attachment=None):
    """attachment = (filename, bytes, maintype, subtype)"""
    msg = EmailMessage()
    msg["From"] = os.getenv("MAIL_ADDRESS")
    msg["To"] = to
    msg["Subject"] = " ".join(subject.split())
    msg.set_content(body)
    if attachment:
        name, data, maintype, subtype = attachment
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
        server.login(os.getenv("MAIL_ADDRESS"), os.getenv("MAIL_APP_PASSWORD").replace(" ", ""))
        server.send_message(msg)


def send_many(messages):
    """Send several emails one after another in the background."""
    def work():
        for message in messages:
            try:
                send_now(*message)
            except Exception as error:
                print("EMAIL NOT SENT to", message[0], error)

    threading.Thread(target=work, daemon=True).start()


def send_later(*args, **kwargs):
    """Send in the background, so the page does not wait."""
    if not is_configured():
        return False

    def work():
        try:
            send_now(*args, **kwargs)
        except Exception as error:  # show the reason in the terminal
            print("EMAIL NOT SENT:", error)

    threading.Thread(target=work, daemon=True).start()
    return True
