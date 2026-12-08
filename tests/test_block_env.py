import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "block_env.py"


def run_hook(payload: dict) -> int:
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
    )
    return result.returncode


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (".env", 2),
        (".env.local", 2),
        ("prod.env", 2),
        ("/abs/project/.env", 2),
        (".ENV", 2),
        (".Env.local", 2),
        (".env.example", 0),
        ("src/docspilot/llm.py", 0),
    ],
)
def test_hook_exit_code(path, expected):
    assert run_hook({"tool_input": {"file_path": path}}) == expected


def test_no_file_path_is_allowed():
    assert run_hook({"tool_input": {}}) == 0
