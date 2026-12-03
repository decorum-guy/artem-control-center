import io
import unittest
from uuid import UUID

from mini2_retail_asr import MAX_FRAME, decode_final, inspect_capture, task_title


ID = b"f3a17e1b-be97-4af4-97b5-8a234b378501"
SECOND_ID = b"f3a17e1b-be97-4af4-97b5-8a234b378502"
TEXT = "Алиса, создай задачу Выкинуть мусор завтра #дом @мама"


def varint(number):
    result = bytearray()
    while number >= 128:
        result.append((number & 127) | 128)
        number >>= 7
    return bytes(result) + bytes([number])


def encode(number, value):
    if isinstance(value, bytes):
        return varint(number * 8 + 2) + varint(len(value)) + value
    return varint(number * 8) + varint(value)


def message(text=TEXT.encode(), request=ID, *, final=1, other_text=None):
    result = encode(1, text) + encode(2, final) + encode(4, 1)
    state = encode(1, 3) + encode(2, text if other_text is None else other_text)
    state += encode(7, request) + encode(15, result)
    return encode(252, state) + encode(253, 3)


def frame(data):
    return len(data).to_bytes(4, "little") + data


class Fragmented(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(size, 2))


class Mini2DecoderTests(unittest.TestCase):
    def test_final_and_partial(self):
        event = decode_final(message())
        self.assertEqual(event.request_id, UUID(ID.decode()))
        self.assertEqual(event.text, TEXT)
        self.assertNotIn(TEXT, repr(event))
        self.assertIsNone(decode_final(message(final=0)))

    def test_rejects_malformed_and_unknown(self):
        for payload in (message(b"\xff"), message(request=b"A" * 36),
                        message(other_text=b"x"), message()[:-1],
                        message() + encode(253, 3), b"\xff" * 10):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                decode_final(payload)
        self.assertIsNone(decode_final(encode(253, 1)))

    def test_fragmentation_multiple_frames_and_distinct_requests(self):
        frames = [message(final=0), message(), message(), message(request=SECOND_ID), b"\xff"]
        self.assertEqual(inspect_capture(Fragmented(b"".join(map(frame, frames)))),
                         dict(frames=5, other=1, final=2, task_prefix=2, duplicate=1, malformed=1))

    def test_framing_fails_closed(self):
        for incoming in ((MAX_FRAME + 1).to_bytes(4, "little"), b"\x01", frame(b"abc")[:-1]):
            with self.subTest(incoming=incoming), self.assertRaises(ValueError):
                inspect_capture(Fragmented(incoming))

    def test_prefix_preserves_title_and_does_not_infer_due_or_label(self):
        self.assertEqual(task_title(TEXT), "Выкинуть мусор завтра #дом @мама")
        self.assertEqual(task_title("ПОСТАВЬ  задачу  создай задачу потом"), "создай задачу потом")
        self.assertIsNone(task_title("Напомни создай задачу потом"))
        self.assertIsNone(task_title("Он сказал «создай задачу потом»"))
        with self.assertRaises(ValueError):
            task_title("создай задачу " + "а" * 501)


if __name__ == "__main__":
    unittest.main()
