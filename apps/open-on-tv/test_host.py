import base64
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import unittest
from unittest.mock import patch

import host


class BridgeTest(unittest.TestCase):
    @patch("host.subprocess.run")
    def test_youtube_video_handoff(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b'{"outcome":"app-open","linkRequested":true}\n200')
        target = "https://www.youtube.com/watch?v=abcdEF-12_3"
        for url, suffix in [
            (target + "&t=8685s&si=private", "&t=8685s"),
            ("https://youtu.be/abcdEF-12_3?si=private&t=2h24m45s", "&t=2h24m45s"),
            ("https://m.youtube.com/watch?list=xyz&v=abcdEF-12_3#t=72", "&t=72"),
            ("https://youtube.com/shorts/abcdEF-12_3?feature=share", ""),
            ("https://www.youtube.com/live/abcdEF-12_3", ""),
            ("https://www.youtube.com/embed/abcdEF-12_3?start=50", "&t=50"),
            (target + "&t=12%26unexpected%3Dparameter", ""),
        ]:
            with self.subTest(url=url):
                run.reset_mock()
                self.assertEqual(host.dispatch({"url": url}), "sent")
                run.assert_called_once()
                self.assertEqual(json.loads(run.call_args.kwargs["input"]),
                                 {"action": "open-link", "app": "youtube", "url": target + suffix})
                self.assertNotIn("abcdEF", repr(run.call_args.args))

    @patch("host.subprocess.run")
    def test_other_urls_keep_browser(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b'{"outcome":"app-open","linkRequested":true}\n200')
        for url in [
            "https://youtube.com.evil.example/watch?v=abcdEF-12_3",
            "https://notyoutu.be/abcdEF-12_3",
            "https://youtube.com:8080/watch?v=abcdEF-12_3",
            "https://www.youtube.com/@channel",
            "https://youtube.com/playlist?list=abcdEF-12_3",
            "https://youtube.com/watch?v=short",
            "https://youtube.com/watch?v=abcdEF-12_3&v=12345678901",
            "https://youtu.be/abcdEF-12_3/other",
            "https://example.com/?next=https://youtu.be/abcdEF-12_3",
        ]:
            with self.subTest(url=url):
                self.assertEqual(host.dispatch({"url": url}), "app-open")
                self.assertEqual(json.loads(run.call_args.kwargs["input"]),
                                 {"action": "open-link", "app": "browser", "url": url})

    @patch("host.subprocess.run")
    def test_youtube_never_retries_in_browser(self, run):
        for raw in [b'{"outcome":"app-open","linkRequested":false}\n200', b'{"outcome":"unconfirmed"}\n502']:
            run.reset_mock()
            run.return_value = subprocess.CompletedProcess([], 0, raw)
            self.assertEqual(host.dispatch({"url": "https://youtu.be/abcdEF-12_3"}), "unconfirmed")
            run.assert_called_once()
            self.assertEqual(json.loads(run.call_args.kwargs["input"])["app"], "youtube")

    def test_permissions_and_identity(self):
        manifest = json.loads((Path(__file__).parent / "extension/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "Открыть на ТВ")
        self.assertEqual(set(manifest["permissions"]), {"activeTab", "contextMenus", "nativeMessaging"})
        self.assertNotIn("host_permissions", manifest)
        self.assertNotIn("content_scripts", manifest)
        digest = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()
        identity = "".join(chr(97 + int(c, 16)) for c in digest[:32])
        self.assertEqual(host.ORIGIN, f"chrome-extension://{identity}/")

    @patch("host.subprocess.run")
    def test_message(self, run):
        url = "https://example.com/?q=%20&b=4#test"
        run.return_value = subprocess.CompletedProcess([], 0, b'{"outcome":"app-open","linkRequested":true}\n200')
        raw = json.dumps({"url": url}).encode()
        message = struct.pack("<I", len(raw)) + raw
        for origin, data in [("other", message), (host.ORIGIN, message[:-1]),
                             (host.ORIGIN, struct.pack("<I", 16385))]:
            host.handle(origin, io.BytesIO(data), io.BytesIO())
        run.assert_not_called()
        out = io.BytesIO()
        host.handle(host.ORIGIN, io.BytesIO(message * 2), out)
        run.assert_called_once()
        self.assertNotIn(url, repr(run.call_args.args))
        self.assertEqual(json.loads(run.call_args.kwargs["input"]),
                         {"action": "open-link", "app": "browser", "url": url})
        reply = out.getvalue()
        self.assertEqual(struct.unpack("<I", reply[:4])[0], len(reply) - 4)
        self.assertEqual(json.loads(reply[4:]), {"status": "app-open"})

    @patch("host.subprocess.run")
    def test_validation(self, run):
        for url in [1, None, "file:///tmp", "https://a@b", "http://host:99999/",
                    "http://x/\n", "https://x/" + "a" * 2048, "http://a\\b"]:
            self.assertEqual(host.dispatch({"url": url}), "invalid")
        self.assertEqual(host.dispatch({"url": "https://example.org", "action": "off"}), "invalid")
        run.assert_not_called()

    @patch("host.subprocess.run")
    def test_failed_or_uncertain(self, run):
        for raw, expected in [(b'{"outcome":"busy"}\n409', "busy"),
                              (b'{"outcome":"sent"}\n500', "unconfirmed"),
                              (b'{"outcome":"app-open"}\n200', "unconfirmed"),
                              (b'{"outcome":"app-open","linkRequested":false}\n200', "unconfirmed"),
                              (b'{"outcome":"app-open","linkRequested":1}\n200', "unconfirmed"),
                              (b'{"outcome":"sent"}\n200', "sent"),
                              (b"invalid", "unconfirmed")]:
            run.return_value = subprocess.CompletedProcess([], 0, raw)
            self.assertEqual(host.dispatch({"url": "http://example.org/"}), expected)
        run.reset_mock()
        run.side_effect = subprocess.TimeoutExpired([], 1)
        self.assertEqual(host.dispatch({"url": "https://example.org/"}), "unconfirmed")
        run.assert_called_once()
