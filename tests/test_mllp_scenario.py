from __future__ import annotations

import os
import socket
import threading
from pathlib import Path

import pytest
import yaml

from mirthcraft.core.mllp import (
    FS,
    VT,
    ack_is_accept,
    frame_mllp,
    send_hl7_mllp,
    strip_mllp,
)
from mirthcraft.tools.testing import run_test_scenario


def _ack_frame(msa_code: str = "AA") -> bytes:
    body = f"MSH|^~\\&|||||||ACK|1|P|2.5\rMSA|{msa_code}|OIELABMSG0001\r".encode()
    return VT + body + FS + b"\x0d"


def test_frame_and_strip_roundtrip() -> None:
    raw = b"MSH|^~\\&|A|B\rPID|1\r"
    framed = frame_mllp(raw)
    assert framed.startswith(VT) and framed.endswith(b"\x1c\x0d")
    assert strip_mllp(framed) == raw


def test_ack_is_accept() -> None:
    assert ack_is_accept("MSH|...\rMSA|AA|1\r")
    assert ack_is_accept("MSA|CA|1")
    assert not ack_is_accept("MSA|AE|1")


def test_send_hl7_mllp_with_local_listener() -> None:
    received: list[bytes] = []

    def serve(sock: socket.socket) -> None:
        conn, _addr = sock.accept()
        with conn:
            data = conn.recv(8192)
            received.append(data)
            conn.sendall(_ack_frame("AA"))

    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    thread = threading.Thread(target=serve, args=(server,), daemon=True)
    thread.start()
    try:
        result = send_hl7_mllp("127.0.0.1", port, b"MSH|^~\\&|X|Y\r")
    finally:
        server.close()
        thread.join(timeout=2)
    assert result.bytes_sent > 0
    assert ack_is_accept(result.ack_body)
    assert received and received[0].startswith(VT)


@pytest.mark.asyncio
async def test_run_test_scenario_ok(tmp_path: Path) -> None:
    def serve(sock: socket.socket) -> None:
        conn, _addr = sock.accept()
        with conn:
            conn.recv(8192)
            conn.sendall(_ack_frame("AA"))

    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    thread = threading.Thread(target=serve, args=(server,), daemon=True)
    thread.start()

    channel = tmp_path / "channels" / "demo-channel"
    tests = channel / "tests"
    tests.mkdir(parents=True)
    hl7 = tests / "msg.hl7"
    hl7.write_bytes(b"MSH|^~\\&|OIELAB|A|B|C|20260101000000||ADT^A01|1|P|2.5\r")
    (tests / "scenarios.yaml").write_text(
        yaml.safe_dump(
            {
                "scenarios": [
                    {
                        "name": "smoke",
                        "transport": "mllp",
                        "host": "127.0.0.1",
                        "port": port,
                        "message_file": "msg.hl7",
                        "expect_ack": True,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    try:
        result = await run_test_scenario(
            None,
            tmp_path,
            scenario_name="smoke",
            channel_dir="demo-channel",
        )
    finally:
        server.close()
        thread.join(timeout=2)

    assert result.ok
    assert result.ack_accepted is True
    assert result.bytes_sent > 0


@pytest.mark.asyncio
async def test_run_test_scenario_resolves_fixtures_via_relative_escape(
    tmp_path: Path,
) -> None:
    """Relative ../../ paths into tests/fixtures must still load (editable checkout)."""
    from mirthcraft.core.paths import fixtures_root

    fixtures = fixtures_root()
    assert fixtures is not None
    fixture = fixtures / "oielab_adt_a01.hl7"
    assert fixture.is_file()

    def serve(sock: socket.socket) -> None:
        conn, _addr = sock.accept()
        with conn:
            conn.recv(65536)
            conn.sendall(_ack_frame("AA"))

    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    thread = threading.Thread(target=serve, args=(server,), daemon=True)
    thread.start()

    channel = tmp_path / "channels" / "demo-channel"
    tests = channel / "tests"
    tests.mkdir(parents=True)
    rel = os.path.relpath(fixture, tests)
    (tests / "scenarios.yaml").write_text(
        yaml.safe_dump(
            {
                "scenarios": [
                    {
                        "name": "fixture_escape",
                        "transport": "mllp",
                        "host": "127.0.0.1",
                        "port": port,
                        "message_file": rel,
                        "expect_ack": True,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    try:
        result = await run_test_scenario(
            None,
            tmp_path,
            scenario_name="fixture_escape",
            channel_dir="demo-channel",
        )
    finally:
        server.close()
        thread.join(timeout=2)

    assert result.ok
    assert result.ack_accepted is True
