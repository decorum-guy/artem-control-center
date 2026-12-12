"""Offline decoder for the published Mini 2 retail recognition envelope.

No device connections, IPC writes, logging of recognized words, or Todoist writes.
The framing and field map still require validation on the owner's firmware.
"""

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import BinaryIO
from uuid import UUID


MAX_FRAME = 64 * 1024
MAX_OUTPUT_TEXT = 1024
MAX_FRAMES = 2048
COMMAND = re.compile(r"\A(?:алиса(?:\s*,\s*|\s+))?(?:поставь|создай)\s+задачу(?=\s|\Z)", re.IGNORECASE)


def _varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for shift in range(0, 64, 7):
        if offset == len(data):
            raise ValueError("truncated integer")
        byte = data[offset]
        offset += 1
        if shift == 63 and byte > 1:
            raise ValueError("oversized integer")
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("oversized integer")


def _fields(data: bytes | int | None, known: set[int]) -> dict[int, int | bytes | None]:
    if not isinstance(data, bytes) or len(data) > MAX_FRAME:
        raise ValueError("invalid message")
    offset = 0
    result = {}
    while offset < len(data):
        tag, offset = _varint(data, offset)
        number, wire = tag >> 3, tag & 7
        if not 0 < number < 2**29:
            raise ValueError("invalid field number")
        if wire == 0:
            value, offset = _varint(data, offset)
        elif wire in (1, 2, 5):
            if wire == 2:
                size, offset = _varint(data, offset)
            else:
                size = 8 if wire == 1 else 4
            end = offset + size
            if end > len(data):
                raise ValueError("truncated field")
            value = data[offset:end] if wire == 2 and number in known else None
            offset = end
        else:
            raise ValueError("unsupported wire type")
        if number in known:
            if number in result:
                raise ValueError("duplicate semantic field")
            result[number] = value
    return result


@dataclass(frozen=True)
class FinalRecognition:
    request_id: UUID
    text: str = field(repr=False)


def decode_final(data: bytes) -> FinalRecognition | None:
    envelope = _fields(data, {252, 253})
    if envelope.get(253) != 3:
        return None
    state = _fields(envelope.get(252), {1, 2, 7, 15})
    if state.get(1) != 3 or 15 not in state:
        return None
    recognition = _fields(state[15], {1, 2, 4})
    if recognition.get(2) != 1 or recognition.get(4) != 1:
        return None
    text = recognition.get(1)
    request = state.get(7)
    if not isinstance(text, bytes) or not 1 <= len(text) <= MAX_OUTPUT_TEXT or state.get(2) != text:
        raise ValueError("invalid final text")
    if not isinstance(request, bytes) or len(request) != 36:
        raise ValueError("invalid request ID")
    raw_id = request.decode("ascii")
    request_id = UUID(raw_id)
    if request_id.int == 0 or str(request_id) != raw_id.lower():
        raise ValueError("invalid request ID")
    return FinalRecognition(request_id, text.decode("utf-8"))


def task_title(text: str) -> str | None:
    text = text.strip()
    match = COMMAND.match(text)
    if match is None:
        return None
    title = text[match.end():].strip()
    if not title or len(title) > 500 or not title.isprintable():
        raise ValueError("invalid task title")
    return title


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    result = bytearray()
    while len(result) < size:
        fragment = stream.read(size - len(result))
        if not fragment:
            break
        result.extend(fragment)
    return bytes(result)


def inspect_capture(stream: BinaryIO) -> Counter:
    counts = Counter()
    seen = set()
    for _ in range(MAX_FRAMES):
        header = _read_exact(stream, 4)
        if not header:
            return counts
        size = int.from_bytes(header, "little")
        if len(header) != 4 or not 1 <= size <= MAX_FRAME:
            raise ValueError("invalid frame header")
        payload = _read_exact(stream, size)
        if len(payload) != size:
            raise ValueError("incomplete frame")
        counts["frames"] += 1
        try:
            final = decode_final(payload)
        except ValueError:
            counts["malformed"] += 1
            continue
        if final is None:
            counts["other"] += 1
        elif final.request_id in seen:
            counts["duplicate"] += 1
        else:
            seen.add(final.request_id)
            counts["final"] += 1
            try:
                counts["task_prefix"] += task_title(final.text) is not None
            except ValueError:
                counts["invalid_title"] += 1
    if stream.read(1):
        raise ValueError("capture exceeds frame budget")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    try:
        if not args.capture.is_file():
            raise ValueError("expected a finite local file")
        with args.capture.open("rb") as stream:
            counters = inspect_capture(stream)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Invalid capture: {type(error).__name__}\n")
    print(json.dumps(counters, sort_keys=True))


if __name__ == "__main__":
    main()
