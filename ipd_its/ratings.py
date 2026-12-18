"""Reads and creates the nilai.yaml rating files."""
from pathlib import Path

import yaml

from .models import normalize

MAX_COMMENT = 1000


class RatingStore:
    """The YAML keys stay Indonesian: they are the format users fill in."""

    def __init__(self, root, period):
        self.root = Path(root)
        self.period = period

    def path(self, q):
        folder = self.root / q.course.name.replace("/", "-")
        return (folder / q.lecturer.replace("/", "-") if q.lecturer else folder) / "nilai.yaml"

    def create(self, q):
        """Create an empty file; False if it already exists (never overwrites)."""
        f = self.path(q)
        if f.exists():
            return False
        f.parent.mkdir(parents=True, exist_ok=True)
        content = {"periode": self.period,
                   "penilaian": [{"tanya": text, "nilai": None} for text in q.questions],
                   "komentar": ""}
        f.write_text(f"# {q.course.code} {q.label}\n"
                     "# Replace null with: 1=Kurang 2=Cukup 3=Baik 4=Sangat Baik\n"
                     f"# komentar is required, at most {MAX_COMMENT} characters\n"
                     + yaml.safe_dump(content, allow_unicode=True, sort_keys=False, width=100000))
        return True

    def read(self, q):
        """(ratings, comment); raises ValueError with the reason if not ready to submit."""
        f = self.path(q)
        if not f.exists():
            raise ValueError("file does not exist, run sync")
        try:
            data = yaml.safe_load(f.read_text())
            items = [(normalize(i["tanya"]), i["nilai"]) for i in data["penilaian"]]
            comment = str(data["komentar"] or "").strip()
            period = data["periode"]
        except (yaml.YAMLError, KeyError, TypeError, AttributeError) as e:
            raise ValueError(f"invalid format: {e}") from None
        if period != self.period:
            raise ValueError(f"file is for period {period}, but the site is on {self.period}")
        if [text for text, _ in items] != q.questions:
            raise ValueError("its questions differ from the site's; delete the file and run sync")
        invalid = [i for i, (_, r) in enumerate(items, 1) if type(r) is not int or r not in (1, 2, 3, 4)]
        if invalid:
            raise ValueError(f"rating is not 1-4 for question {', '.join(map(str, invalid))}")
        if not comment:
            raise ValueError("comment is empty")
        if len(comment) > MAX_COMMENT:
            raise ValueError(f"comment has {len(comment)} characters, the limit is {MAX_COMMENT}")
        return [r for _, r in items], comment
