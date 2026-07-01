"""Resume storage (minimal for V1 scoring; structured parsing is Phase 5).

Stores resume versions with extracted raw text. Scoring uses the master resume's text. Supports
.txt/.md directly and .pdf via pypdf.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from jobhunt.db.models import Resume


def extract_text(path: str | Path) -> str:
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    return path.read_text(encoding="utf-8", errors="ignore").strip()


def get_master(db: Session) -> Resume | None:
    return db.execute(select(Resume).where(Resume.is_master)).scalars().first()


def add_resume(db: Session, *, name: str, file_path: str, make_master: bool = True) -> Resume:
    text = extract_text(file_path)
    if make_master:
        db.execute(update(Resume).where(Resume.is_master).values(is_master=False))
    resume = Resume(name=name, file_path=str(file_path), raw_text=text, is_master=make_master)
    db.add(resume)
    db.flush()
    return resume
