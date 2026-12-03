"""SendGrid への送信。手元に立てた偽の SendGrid に向けて、実際に HTTP で送って確かめる。"""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from mmcloud.adapters.mailer import MailError, SendGridMailer


class _Handler(BaseHTTPRequestHandler):
    status = 202
    received: list = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).received.append((self.path, dict(self.headers), json.loads(body)))
        self.send_response(type(self).status)
        self.end_headers()
        self.wfile.write(b'{"errors":[{"message":"bad"}]}' if type(self).status >= 400 else b"")

    def log_message(self, *args):
        pass


class SendGridMailerTest(unittest.TestCase):
    def setUp(self):
        _Handler.status, _Handler.received = 202, []
        self.server = HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{self.server.server_port}/v3/mail/send"
        self.mailer = SendGridMailer("SG.test-key", "noreply@example.com", url=url)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_sends_json_with_bearer_key(self):
        self.mailer.send(["a@example.com", "b@example.com"], "件名", "本文\n2行目")
        path, headers, body = _Handler.received[0]
        self.assertEqual(path, "/v3/mail/send")
        self.assertEqual(headers["Authorization"], "Bearer SG.test-key")
        self.assertEqual(body["from"]["email"], "noreply@example.com")
        self.assertEqual(body["subject"], "件名")
        self.assertEqual(body["content"], [{"type": "text/plain", "value": "本文\n2行目"}])
        # 宛先ごとに分け、他の宛先が見えないようにする
        self.assertEqual(body["personalizations"],
                         [{"to": [{"email": "a@example.com"}]}, {"to": [{"email": "b@example.com"}]}])

    def test_error_status_raises(self):
        _Handler.status = 401
        with self.assertRaises(MailError) as cm:
            self.mailer.send(["a@example.com"], "件名", "本文")
        self.assertIn("401", str(cm.exception))

    def test_unreachable_raises(self):
        mailer = SendGridMailer("k", "noreply@example.com", url="http://127.0.0.1:9/v3/mail/send",
                                timeout=2)
        with self.assertRaises(MailError):
            mailer.send(["a@example.com"], "件名", "本文")

    def test_no_recipients_sends_nothing(self):
        self.mailer.send([], "件名", "本文")
        self.assertEqual(_Handler.received, [])

    def test_requires_key_and_sender(self):
        with self.assertRaises(ValueError):
            SendGridMailer("", "noreply@example.com")


if __name__ == "__main__":
    unittest.main()
