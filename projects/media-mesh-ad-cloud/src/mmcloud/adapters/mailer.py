"""メール送信。本番は SendGrid の Web API v3 で送る（標準ライブラリの urllib だけで呼ぶ）。"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

SENDGRID_URL = "https://api.sendgrid.com/v3/mail/send"


class MailError(RuntimeError):
    pass


class ConsoleMailer:
    """送らずにログへ出す（手元・テスト用）。"""

    def __init__(self):
        self.sent: list[tuple[list[str], str, str]] = []

    def send(self, to: list[str], subject: str, body: str) -> None:
        self.sent.append((list(to), subject, body))
        log.info("メール（送信せず）to=%s subject=%s\n%s", to, subject, body)


class SendGridMailer:
    """宛先ごとに別の personalization にして、受け取った人に他の宛先が見えないようにする。"""

    def __init__(self, api_key: str, sender: str, sender_name: str = "Media Mesh",
                 timeout: float = 15.0, url: str = SENDGRID_URL):
        if not api_key or not sender:
            raise ValueError("SENDGRID_API_KEY と MAIL_FROM を設定してください")
        self.api_key = api_key
        self.sender = sender
        self.sender_name = sender_name
        self.timeout = timeout
        self.url = url

    def payload(self, to: list[str], subject: str, body: str) -> dict:
        return {
            "personalizations": [{"to": [{"email": addr}]} for addr in to],
            "from": {"email": self.sender, "name": self.sender_name},
            "subject": subject,
            "content": [{"type": "text/plain", "value": body}],
        }

    def send(self, to: list[str], subject: str, body: str) -> None:
        if not to:
            return
        req = urllib.request.Request(
            self.url, data=json.dumps(self.payload(to, subject, body)).encode("utf-8"),
            method="POST",
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                if res.status != 202:  # SendGrid は受け付けると 202 を返す
                    raise MailError(f"SendGrid が {res.status} を返しました")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:500]
            raise MailError(f"SendGrid への送信に失敗しました（{e.code}）: {detail}") from e
        except urllib.error.URLError as e:
            raise MailError(f"SendGrid へつながりませんでした: {e.reason}") from e
