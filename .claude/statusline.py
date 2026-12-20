"""Status line: runs the agent team's status line in .claude/hooks (context use and the guard's limits). Fails safe."""
import runpy
import sys
from pathlib import Path

try:
    sys.argv = [sys.argv[0], "--agent", "claude"]
    runpy.run_path(str(Path(__file__).resolve().parent / "hooks" / "statusline.py"), run_name="__main__")
except SystemExit:
    pass
except Exception:  # noqa: BLE001
    print("Claude")
