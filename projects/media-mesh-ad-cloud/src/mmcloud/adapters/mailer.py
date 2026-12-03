"""メール送信。送信サービスは未選定のため、多くのサービスが受け付ける SMTP で送る。"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

log = logging.getLogger(__name__)


class ConsoleMailer:
    """送らずにログへ出す（手元・テスト用）。"""

    def __init__(self):
        self.sent: list[tuple[list[str], str, str]] = []

    def send(self, to: list[str], subject: str, body: str) -> None:
        self.sent.append((list(to), subject, body))
        log.info("メール（送信せず）to=%s subject=%s\n%s", to, subject, body)


class SmtpMailer:
    def __init__(self, host: str, port: int, username: str, password: str, sender: str,
                 use_tls: bool = True):
        self.host, self.port = host, port
        self.username, self.password = username, password
        self.sender = sender
        self.use_tls = use_tls

    def send(self, to: list[str], subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = ", ".join(to)
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=30) as smtp:
            if self.use_tls:
                smtp.starttls()
            if self.username:
                smtp.login(self.username, self.password)
            smtp.send_message(msg)
