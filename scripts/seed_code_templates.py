#!/usr/bin/env python3
# Run: .venv/bin/python scripts/seed_code_templates.py --target mirth_oss
"""Idempotently seed a synthetic code-template library (no PHI) on a lab target."""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.client.mirth_api import MirthApiError, MirthClient  # noqa: E402
from mirthcraft.config import Settings, resolve_active_profile, resolve_runtime_password  # noqa: E402

SAMPLE_LIB_NAME = "mirthcraft-sample-helpers"
SAMPLE_TMPL_NAME = "mcSampleHelper"
LIB_FIXTURE = ROOT / "tests" / "fixtures" / "mirthcraft-sample-code-template-library.xml"
TMPL_FIXTURE = ROOT / "tests" / "fixtures" / "mirthcraft-sample-code-template.xml"


def _rewrite_ids(xml: str, *, entity_id: str, name: str | None = None) -> str:
    out = re.sub(r"<id>[^<]+</id>", f"<id>{entity_id}</id>", xml, count=1)
    if name is not None:
        out = re.sub(r"<name>[^<]+</name>", f"<name>{name}</name>", out, count=1)
    return out


def _library_with_stub(lib_xml: str, template_id: str) -> str:
    stub = (
        f"<codeTemplates>\n"
        f'    <codeTemplate version="4.5.2">\n'
        f"      <id>{template_id}</id>\n"
        f"    </codeTemplate>\n"
        f"  </codeTemplates>"
    )
    if re.search(r"<codeTemplates\s*/>", lib_xml):
        return re.sub(r"<codeTemplates\s*/>", stub, lib_xml, count=1)
    if "<codeTemplates>" in lib_xml:
        return re.sub(
            r"<codeTemplates>.*?</codeTemplates>",
            stub,
            lib_xml,
            count=1,
            flags=re.DOTALL,
        )
    return lib_xml.replace("</codeTemplateLibrary>", f"  {stub}\n</codeTemplateLibrary>")


def _strip_xml_decl(xml: str) -> str:
    return re.sub(r"<\?xml[^?]*\?>\s*", "", xml.strip(), count=1)


def _wrap_list(*fragments: str) -> str:
    body = "\n".join(_strip_xml_decl(fragment) for fragment in fragments)
    return f"<list>\n{body}\n</list>"


def _password_bootstrap(target: str) -> None:
    if target == "mirth_oss":
        default_file = ROOT / "labs" / "mirthoss" / "secrets" / "admin_password"
        if default_file.is_file() and not os.environ.get("MIRTHCRAFT_MIRTH_PASSWORD_FILE"):
            os.environ["MIRTHCRAFT_MIRTH_PASSWORD_FILE"] = str(default_file)
        return
    default_file = ROOT.parent / "OpenIntegration" / "secrets" / "admin_password"
    if default_file.is_file() and not os.environ.get("MIRTHCRAFT_PASSWORD_FILE"):
        os.environ["MIRTHCRAFT_PASSWORD_FILE"] = str(default_file)


def _find_sample(libraries: list[dict]) -> tuple[dict | None, dict | None]:
    for library in libraries:
        if str(library.get("name") or "") != SAMPLE_LIB_NAME:
            continue
        for template in library.get("codeTemplates") or []:
            if isinstance(template, dict) and str(template.get("name") or "") == SAMPLE_TMPL_NAME:
                return library, template
        return library, None
    return None, None


async def seed_target(target: str, *, strict: bool) -> int:
    _password_bootstrap(target)
    try:
        settings, profile, defaults = resolve_active_profile(Settings(target=target))
    except (RuntimeError, KeyError) as exc:
        print(f"SKIP: target={target} unavailable: {exc}")
        return 0

    password = resolve_runtime_password(settings, profile)
    if not password:
        print(f"SKIP: target={target} no password")
        return 0

    try:
        async with MirthClient(profile, defaults, password=password) as client:
            libraries = await client.list_code_templates()
            lib, tmpl = _find_sample(libraries)
            if lib is not None and tmpl is not None:
                print(
                    f"OK already seeded target={target} "
                    f"library={lib.get('id')} template={tmpl.get('id')}"
                )
                return 0

            template_id = str((tmpl or {}).get("id") or uuid.uuid4())
            library_id = str((lib or {}).get("id") or uuid.uuid4())

            about = await client.get_server_about()
            version = str(about.get("version") or "4.5.2")

            # Prefer server apiexample shape (version-accurate XStream classes).
            tmpl_xml = TMPL_FIXTURE.read_text(encoding="utf-8")
            try:
                example = await client._client.get("/apiexamples/code_template_xml")
                if example.status_code < 400:
                    payload = example.json()
                    if isinstance(payload, dict) and payload.get("value"):
                        tmpl_xml = str(payload["value"])
            except Exception:  # noqa: BLE001 — fixture fallback
                pass
            tmpl_xml = _rewrite_ids(tmpl_xml, entity_id=template_id, name=SAMPLE_TMPL_NAME)
            # Keep synthetic helper body from the fixture when using apiexample shell.
            fixture_code = re.search(
                r"<code>(.*?)</code>",
                TMPL_FIXTURE.read_text(encoding="utf-8"),
                flags=re.DOTALL,
            )
            if fixture_code:
                tmpl_xml = re.sub(
                    r"<code>.*?</code>",
                    f"<code>{fixture_code.group(1)}</code>",
                    tmpl_xml,
                    count=1,
                    flags=re.DOTALL,
                )
            tmpl_xml = re.sub(
                r'(<codeTemplate version=")[^"]+(")',
                rf"\g<1>{version}\g<2>",
                tmpl_xml,
                count=1,
            )

            ok = await client.create_or_update_code_template(
                template_id, _strip_xml_decl(tmpl_xml), override=True
            )
            if not ok:
                print("FAIL: create_or_update_code_template returned false", file=sys.stderr)
                return 1

            if lib is not None:
                lib_xml = await client.get_code_template_library_xml(library_id)
            else:
                lib_xml = _rewrite_ids(
                    LIB_FIXTURE.read_text(encoding="utf-8"),
                    entity_id=library_id,
                    name=SAMPLE_LIB_NAME,
                )
                lib_xml = re.sub(
                    r'(<codeTemplateLibrary version=")[^"]+(")',
                    rf"\g<1>{version}\g<2>",
                    lib_xml,
                    count=1,
                )
            lib_xml = _library_with_stub(lib_xml, template_id)

            # Preserve other libraries in the bulk replace payload.
            others: list[str] = []
            for other in libraries:
                oid = str(other.get("id") or "")
                if not oid or oid == library_id:
                    continue
                others.append(await client.get_code_template_library_xml(oid))

            result = await client.bulk_update_code_templates(
                libraries_xml=_wrap_list(lib_xml, *others),
                updated_code_templates_xml=_wrap_list(tmpl_xml),
                override=True,
            )
            libraries = await client.list_code_templates()
            lib, tmpl = _find_sample(libraries)
            if lib is None or tmpl is None:
                print(
                    f"FAIL: seed incomplete target={target} result={result}",
                    file=sys.stderr,
                )
                return 1
            print(
                f"OK seeded target={target} library={lib.get('id')} "
                f"template={tmpl.get('id')}"
            )
            return 0
    except (httpx.ConnectError, httpx.TimeoutException, OSError) as exc:
        print(f"SKIP: target={target} unreachable: {exc}")
        return 0
    except (MirthApiError, PermissionError) as exc:
        if strict:
            print(f"FAIL: target={target} {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: target={target} {exc}")
        return 0


async def run(*, targets: list[str], strict: bool) -> int:
    code = 0
    for target in targets:
        rc = await seed_target(target, strict=strict)
        if rc != 0:
            code = rc
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic code templates on labs")
    parser.add_argument(
        "--target",
        action="append",
        dest="targets",
        choices=("dev", "mirth_oss"),
        default=None,
        help="Lab profile (repeatable; default: both)",
    )
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    targets = args.targets or ["dev", "mirth_oss"]
    return asyncio.run(run(targets=targets, strict=args.strict))


if __name__ == "__main__":
    raise SystemExit(main())
