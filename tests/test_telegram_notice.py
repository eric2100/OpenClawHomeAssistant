import io
import json
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from scripts.notify_telegram import send_update


class TelegramNoticeTests(unittest.TestCase):
    def test_sends_plain_text_as_json(self):
        open_url = Mock(return_value=io.BytesIO(b'{"ok":true}'))
        send_update("123:fixture_a", "-100001", "版本已確認 <候選版>", opener=open_url)
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.telegram.org/bot123:fixture_a/sendMessage")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {
            "chat_id": "-100001", "text": "版本已確認 <候選版>",
        })

    def test_no_credentials_skips_and_partial_credentials_fail(self):
        open_url = Mock()
        self.assertFalse(send_update("", "", "message", opener=open_url))
        with self.assertRaises(ValueError):
            send_update("123:fixture_a", "", "message", opener=open_url)
        open_url.assert_not_called()

    def test_failure_does_not_expose_credentials_from_request_url(self):
        error = HTTPError("https://api.telegram.org/bot123:fixture_a/sendMessage", 401, "", {}, None)
        with self.assertRaisesRegex(RuntimeError, "^Telegram rejected request \(HTTP 401\)$"):
            send_update("123:fixture_a", "-100001", "message", opener=Mock(side_effect=error))

    def test_service_error_in_successful_http_response(self):
        open_url = Mock(return_value=io.BytesIO(b'{"ok":false,"description":"request rejected"}'))
        with self.assertRaises(RuntimeError):
            send_update("123:fixture_a", "-100001", "message", opener=open_url)
