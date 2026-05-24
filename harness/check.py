"""
harness/check.py
Gate tự động — chạy sau mỗi lần Claude Code sửa file.
"""

import sys
import subprocess
import argparse

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Dùng sys.executable để luôn chạy trong venv hiện tại
PY = sys.executable

# Chỉ kiểm tra source code — bỏ qua quantvn/, notebook/, data/
SRC_DIRS = ["agents/", "tools/", "harness/", "config/", "main.py"]

FULL_CHECKS = [
    ("Format", [PY, "-m", "ruff", "format", "--check"] + SRC_DIRS),
    ("Lint", [PY, "-m", "ruff", "check"] + SRC_DIRS),
    (
        "Types",
        [
            PY,
            "-m",
            "mypy",
            "agents/",
            "tools/",
            "harness/",
            "--ignore-missing-imports",
            "--no-error-summary",
        ],
    ),
    ("Eval", [PY, "harness/eval.py"]),
]

QUICK_CHECKS = [
    ("Format", [PY, "-m", "ruff", "format", "--check"] + SRC_DIRS),
    ("Lint", [PY, "-m", "ruff", "check"] + SRC_DIRS),
]


def run(checks: list) -> bool:
    failed = []
    for name, cmd in checks:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if r.returncode == 0:
            print(f"  ✅ {name}")
        else:
            print(f"  ❌ {name}")
            out = (r.stdout + r.stderr).strip()
            if out:
                print(f"     {out[:300]}")
            failed.append(name)

    print()
    if failed:
        print(f"⛔ Harness blocked — failed: {', '.join(failed)}\n")
        return False
    print("✅ All checks passed.\n")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="Chỉ format + lint")
    args = parser.parse_args()

    print("\n🔍 QUANT-VN-MARKETS Harness Check")
    print("─" * 40)
    ok = run(QUICK_CHECKS if args.quick else FULL_CHECKS)
    sys.exit(0 if ok else 1)
