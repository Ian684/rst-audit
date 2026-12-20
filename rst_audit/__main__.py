"""Allow running as `python -m rst_audit`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
