"""Prepare a clean Vercel deployment directory containing only runtime files."""

from pathlib import Path
from shutil import copy2

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / ".deploy" / "briefready"
FILES = [
    "backend/app/__init__.py", "backend/app/config.py", "backend/app/main.py", "backend/app/schemas.py",
    "backend/app/services/__init__.py", "backend/app/services/ai_extractor.py",
    "backend/app/services/field_rules.py", "backend/app/services/quote_checker.py",
    "frontend/index.html", "frontend/styles.css", "frontend/app.js", "frontend/field-rules.js",
    "frontend/local-extractor.js", "frontend/cached-example.js",
]

for relative in FILES:
    target = DEST / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    copy2(ROOT / relative, target)

for name in ("main.py", "requirements.txt", ".python-version", "vercel.json"):
    copy2(ROOT / "deploy" / "vercel" / name, DEST / name)

(DEST / "backend" / "__init__.py").write_text("", encoding="utf-8")
print(DEST)
