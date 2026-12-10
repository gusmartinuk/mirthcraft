"""Generate AI-friendly docs/llms.txt and docs/llms-full.txt from the Reference Book."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BASE_URL = "https://gusmartinuk.github.io/mirthcraft"

REFERENCE_FILES = [
    "index.md",
    "reference/index.md",
    "reference/gateway-and-menu.md",
    "reference/discovery-and-impact.md",
    "reference/diagnostics-and-synthetic.md",
    "reference/comparison-and-history.md",
    "reference/workspace-and-authoring.md",
    "reference/write-and-rollback.md",
    "reference/lifecycle-and-release.md",
    "reference/workflows.md",
    "reference/cli.md",
    "guides/cookbooks.md",
]


def main() -> None:
    llms_lines = [
        "# MirthCraft",
        "",
        (
            "> Zero-trust MCP bridge and Control Center Hub for Mirth Connect and "
            "Eclipse Open Integration Engine (OIE). 35 policy-gated MCP tools, "
            "18 guided workflows, encrypted Master Vault, PHI redaction, and safe XML patching."
        ),
        "",
        "## Reference Book",
        "",
    ]
    for rel in REFERENCE_FILES:
        slug = rel.removesuffix(".md").removesuffix("index")
        url = f"{BASE_URL}/{slug}".rstrip("/") + "/"
        llms_lines.append(f"- [{rel}]({url})")
    llms_lines.extend(
        [
            "",
            "## Full Concatenated Reference",
            "",
            f"- [llms-full.txt]({BASE_URL}/llms-full.txt)",
            "",
        ]
    )
    (DOCS / "llms.txt").write_text("\n".join(llms_lines), encoding="utf-8")

    full_parts: list[str] = [
        "# MirthCraft Complete Reference Book (llms-full.txt)",
        "",
        "Generated from docs/reference/* and docs/guides/cookbooks.md.",
        "",
    ]
    for rel in REFERENCE_FILES:
        content = (DOCS / rel).read_text(encoding="utf-8").strip()
        full_parts.append(f"\n---\n<!-- source: docs/{rel} -->\n\n{content}\n")
    (DOCS / "llms-full.txt").write_text("\n".join(full_parts), encoding="utf-8")
    print("Generated docs/llms.txt and docs/llms-full.txt")


if __name__ == "__main__":
    main()
