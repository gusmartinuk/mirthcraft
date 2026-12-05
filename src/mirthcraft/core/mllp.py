"""Minimal HL7 v2 MLLP (MLP) client for synthetic lab traffic."""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass

VT = b"\x0b"
FS = b"\x1c"
CR = b"\x0d"

# Cap ACK accumulation so a misbehaving peer cannot grow memory unboundedly.
MAX_ACK_BYTES = 1 << 20


@dataclass(frozen=True)
class MllpSendResult:
    bytes_sent: int
    ack_raw: bytes
    ack_body: str


def normalize_hl7_bytes(raw: bytes) -> bytes:
    text = raw.replace(b"\n", b"\r").replace(b"\r\r", b"\r")
    if not text.endswith(b"\r"):
        text += b"\r"
    return text


def frame_mllp(hl7: bytes) -> bytes:
    return VT + normalize_hl7_bytes(hl7) + FS + CR


def strip_mllp(payload: bytes) -> bytes:
    body = payload
    if body.startswith(VT):
        body = body[1:]
    if FS in body:
        body = body.split(FS, 1)[0]
    return body


def send_hl7_mllp(
    host: str,
    port: int,
    hl7: bytes | str,
    *,
    timeout_seconds: float = 10.0,
    ack_timeout_seconds: float = 5.0,
    max_ack_bytes: int = MAX_ACK_BYTES,
) -> MllpSendResult:
    payload = hl7.encode("utf-8") if isinstance(hl7, str) else hl7
    normalized = normalize_hl7_bytes(payload)
    frame = frame_mllp(normalized)
    with socket.create_connection((host, port), timeout=timeout_seconds) as sock:
        sock.sendall(frame)
        deadline = time.monotonic() + ack_timeout_seconds
        buf = bytearray()
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                sock.settimeout(remaining)
                chunk = sock.recv(8192)
                if not chunk:
                    break
                buf.extend(chunk)
                if len(buf) > max_ack_bytes:
                    raise OSError(
                        f"MLLP ACK exceeded max_ack_bytes={max_ack_bytes} from {host}:{port}"
                    )
                if FS in buf and buf.rstrip().endswith(CR):
                    # Complete MLLP frame once FS then CR observed
                    if FS + CR in buf or buf.endswith(FS + CR):
                        break
                    # FS present and trailing CR after FS
                    fs_at = buf.find(FS)
                    if fs_at >= 0 and CR in buf[fs_at:]:
                        break
        except TimeoutError:
            pass
        ack = bytes(buf)
    body = strip_mllp(ack).decode("utf-8", errors="replace")
    return MllpSendResult(bytes_sent=len(normalized), ack_raw=ack, ack_body=body)


def ack_is_accept(ack_body: str) -> bool:
    """True when MSA-1 is AA or CA (accept / commit accept)."""
    for segment in ack_body.replace("\n", "\r").split("\r"):
        if segment.startswith("MSA"):
            fields = segment.split("|")
            if len(fields) > 1 and fields[1] in {"AA", "CA"}:
                return True
    return False
