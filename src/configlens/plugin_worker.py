"""Frozen worker executable entry point used by portable builds."""

from configlens.plugins.runner import main

if __name__ == "__main__":
    raise SystemExit(main())
