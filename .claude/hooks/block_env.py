import json
import sys
from pathlib import Path

ALLOWED = {".env.example"}


def is_blocked(file_path: str) -> bool:
    name = Path(file_path).name.lower()
    if name in ALLOWED:
        return False
    return name == ".env" or name.startswith(".env.") or name.endswith(".env")


def main() -> int:
    data = json.load(sys.stdin)
    file_path = data.get("tool_input", {}).get("file_path", "")
    if file_path and is_blocked(file_path):
        name = Path(file_path).name
        print(f"Blocked: {name} must not be read or edited.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
