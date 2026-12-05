"""Allow `python -m mirthcraft` (PyPI / MCP launch without console-script PATH)."""

from mirthcraft.cli import main

raise SystemExit(main())
