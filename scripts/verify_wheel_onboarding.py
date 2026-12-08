#!/usr/bin/env python3
"""Clean-room wheel + foreign-CWD onboarding verification (MC-095)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="mirthcraft-wheel-") as tmp:
        tmp_path = Path(tmp)
        dist = tmp_path / "dist"
        venv_dir = tmp_path / "venv"
        home = tmp_path / "home"
        work = tmp_path / "work"
        foreign = tmp_path / "foreign_cwd"
        for path in (dist, home, work, foreign):
            path.mkdir(parents=True, exist_ok=True)

        build = subprocess.run(
            [sys.executable, "-m", "build", "--wheel", "--outdir", str(dist)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if build.returncode != 0:
            print(build.stdout)
            print(build.stderr, file=sys.stderr)
            print("FAIL: python -m build --wheel", file=sys.stderr)
            return 1

        wheels = sorted(dist.glob("mirthcraft-*.whl"))
        if not wheels:
            print("FAIL: no wheel produced", file=sys.stderr)
            return 1
        wheel = wheels[-1]

        builder = venv.EnvBuilder(with_pip=True)
        builder.create(venv_dir)
        pip = venv_dir / "bin" / "pip"
        mirthcraft = venv_dir / "bin" / "mirthcraft"
        install = subprocess.run(
            [str(pip), "install", str(wheel)],
            capture_output=True,
            text=True,
            check=False,
        )
        if install.returncode != 0:
            print(install.stdout)
            print(install.stderr, file=sys.stderr)
            return 1

        # Minimal env: only HOME isolation + PATH to venv.
        base_env = {
            "PATH": f"{venv_dir / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
            "HOME": str(tmp_path / "fake_home"),
            "MIRTHCRAFT_HOME": str(home),
            "PYTHONNOUSERSITE": "1",
        }

        demo_out = work / "demo"
        demo = _run(
            [str(mirthcraft), "demo", "--out", str(demo_out), "--force", "--json"],
            cwd=foreign,
            env=base_env,
        )
        if demo.returncode != 0:
            print(demo.stdout, demo.stderr, file=sys.stderr)
            print("FAIL: demo", file=sys.stderr)
            return 1
        demo_payload = json.loads(demo.stdout)
        if not demo_payload.get("ok"):
            print(demo_payload, file=sys.stderr)
            return 1

        init = _run(
            [
                str(mirthcraft),
                "init",
                "--non-interactive",
                "--no-test",
                "--profile",
                "dev",
                "--preset",
                "standard",
                "--url",
                "https://127.0.0.1:8443",
                "--insecure",
                "--password-stdin",
                "--json",
            ],
            cwd=foreign,
            env=base_env,
            input_text="cleanroom-secret\n",
        )
        if init.returncode != 0:
            print(init.stdout, init.stderr, file=sys.stderr)
            print("FAIL: init", file=sys.stderr)
            return 1
        init_payload = json.loads(init.stdout)
        secret = Path(init_payload["secret_path"])
        if os.name == "posix":
            mode = stat.S_IMODE(secret.stat().st_mode)
            if mode & 0o077:
                print(f"FAIL: secret mode {oct(mode)}", file=sys.stderr)
                return 1

        info = _run(
            [str(mirthcraft), "info", "--json"],
            cwd=foreign,
            env=base_env,
        )
        if info.returncode != 0:
            print(info.stdout, info.stderr, file=sys.stderr)
            return 1
        info_payload = json.loads(info.stdout)
        if info_payload.get("target") != "dev":
            print(f"FAIL: info target={info_payload.get('target')!r}", file=sys.stderr)
            return 1
        ver_probe = _run(
            [
                str(venv_dir / "bin" / "python"),
                "-c",
                "from mirthcraft import __version__; print(__version__)",
            ],
            cwd=foreign,
            env=base_env,
        )
        expected_version = (ver_probe.stdout or "").strip()
        if info_payload.get("version") != expected_version:
            print(
                f"FAIL: info version={info_payload.get('version')!r} "
                f"expected={expected_version!r}",
                file=sys.stderr,
            )
            return 1
        expected_ws = (home / "workspace").resolve()
        if Path(str(info_payload.get("workspace"))).resolve() != expected_ws:
            print(
                f"FAIL: info workspace={info_payload.get('workspace')!r} "
                f"expected={expected_ws}",
                file=sys.stderr,
            )
            return 1

        doctor = _run(
            [str(mirthcraft), "doctor", "--offline", "--json"],
            cwd=foreign,
            env=base_env,
        )
        if doctor.returncode != 0:
            print(doctor.stdout, doctor.stderr, file=sys.stderr)
            print("FAIL: doctor --offline", file=sys.stderr)
            return 1
        doctor_payload = json.loads(doctor.stdout)
        if not doctor_payload.get("ok"):
            print(doctor_payload, file=sys.stderr)
            return 1

        scaffold = _run(
            [
                str(mirthcraft),
                "scaffold",
                "--name",
                "SmokeClone",
                "--from-xml",
                "sample_channel.xml",
                "--json",
            ],
            cwd=foreign,
            env=base_env,
        )
        if scaffold.returncode != 0:
            print(scaffold.stdout, scaffold.stderr, file=sys.stderr)
            print("FAIL: scaffold from bundled demo", file=sys.stderr)
            return 1

        # PROD insecure refusal
        prod = _run(
            [
                str(mirthcraft),
                "init",
                "--non-interactive",
                "--no-test",
                "--profile",
                "prod",
                "--policy",
                "PROD",
                "--preset",
                "custom",
                "--url",
                "https://mirth.example.invalid",
                "--insecure",
                "--password-stdin",
                "--json",
            ],
            cwd=foreign,
            env=base_env,
            input_text="nope\n",
        )
        if prod.returncode == 0:
            print("FAIL: PROD --insecure should be refused", file=sys.stderr)
            return 1

        # M7: Verify Control Center Hub + Master Vault + bundled control_center.html in clean wheel
        cc_probe = _run(
            [
                str(venv_dir / "bin" / "python"),
                "-c",
                (
                    "import pathlib, tempfile; "
                    "from importlib import resources; "
                    "from mirthcraft.core.control_center import create_control_center_app; "
                    "html = resources.files('mirthcraft.data')"
                    ".joinpath('control_center.html').read_text(encoding='utf-8'); "
                    "assert 'MirthCraft Control Center' in html and 'innerHTML' not in html; "
                    "d = pathlib.Path(tempfile.mkdtemp()); "
                    "app, st = create_control_center_app(home_dir=d); "
                    "st.session.setup_and_unlock('cleanroom-master-123'); "
                    "assert st.session.is_unlocked(); "
                    "print('OK')"
                ),
            ],
            cwd=foreign,
            env=base_env,
        )
        if cc_probe.returncode != 0 or "OK" not in (cc_probe.stdout or ""):
            print(cc_probe.stdout, cc_probe.stderr, file=sys.stderr)
            print("FAIL: control_center clean-room probe", file=sys.stderr)
            return 1

        print(
            json.dumps(
                {
                    "ok": True,
                    "wheel": str(wheel.name),
                    "demo_ok": True,
                    "init_ok": True,
                    "doctor_ok": True,
                    "scaffold_ok": True,
                    "prod_insecure_refused": True,
                    "control_center_ok": True,
                },
                indent=2,
            )
        )
        return 0


if __name__ == "__main__":
    # build is an optional dependency for this script
    try:
        import build as _build  # noqa: F401
    except ImportError:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "build"],
            cwd=REPO_ROOT,
        )
    raise SystemExit(main())
