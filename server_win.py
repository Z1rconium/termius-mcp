#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.27.0", "websockets==17.2"]
# ///
"""Compatibility alias for the unified cross-platform server in server.py.

The Windows port was merged into server.py, which now switches its behaviour on
sys.platform automatically. This module keeps existing configurations working:
`python server_win.py`, `uv run server_win.py` and the `termius-mcp-win`
console script all run the same unified server as `termius-mcp`. New
configurations should use server.py / `termius-mcp` on every OS.
"""
import sys as _sys

try:
    from . import server as _impl      # installed wheel (termius_mcp package)
except ImportError:
    import server as _impl             # flat checkout (script run next to server.py)

# Full alias: both module names resolve to the same object, so every attribute
# (including private helpers) and any monkeypatching applies to one module.
_sys.modules[__name__] = _impl

main = _impl.main

if __name__ == "__main__":
    main()
