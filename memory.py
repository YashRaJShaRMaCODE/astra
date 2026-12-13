"""Long-term knowledge base: small JSON of facts that grows from every chat and stays compact.
Old, unused facts are moved to archive/ and (if a git remote is set up there) pushed to GitHub."""
import datetime
import json
import re
import subprocess
from pathlib import Path

WORD = re.compile(r"[a-z0-9ऀ-ॿ]+")


def words(text):
    return {w for w in WORD.findall(text.lower()) if len(w) > 2}


class Memory:
    def __init__(self, path, max_facts=400, archive_dir=None):
        self.path, self.max = Path(path), max_facts
        self.archive = Path(archive_dir) if archive_dir else self.path.parent / "archive"
        self.facts = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []

    def snapshot(self):
        """Copy the live knowledge base into the archive repo and push it (run once per start)."""
        if self.path.exists() and self.archive.exists():
            (self.archive / "kb-live.json").write_bytes(self.path.read_bytes())
            backup(self.archive)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.facts, ensure_ascii=False, indent=0), encoding="utf-8")

    def recall(self, query, k=12):
        """Pinned facts + the k facts sharing most words with the query."""
        q = words(query)
        scored = sorted(self.facts, key=lambda f: (len(q & words(f["text"])), f["used"]), reverse=True)
        picked = [f for f in self.facts if f.get("pin")] + [f for f in scored[:k] if not f.get("pin") and q & words(f["text"])]
        today = str(datetime.date.today())
        for f in picked:
            f["used"] = today
        return [f["text"] for f in picked]

    def learn(self, remember=(), forget=()):
        """Add new facts (replacing near-duplicates) and drop ones the brain says are wrong."""
        today = str(datetime.date.today())
        gone = [words(x) for x in forget]
        self.facts = [f for f in self.facts if not any(g and len(g & words(f["text"])) >= 0.7 * len(g) for g in gone)]
        for text in remember:
            text = str(text).strip()[:200]
            w = words(text)
            if not w:
                continue
            self.facts = [f for f in self.facts if f.get("pin") or len(w & words(f["text"])) < 0.7 * len(w | words(f["text"]))]
            self.facts.append({"text": text, "used": today})
        self._compact()
        self.save()

    def _compact(self):
        """Keep the live file small: oldest-used unpinned facts go to the monthly archive."""
        extra = len(self.facts) - self.max
        if extra <= 0:
            return
        old = sorted((f for f in self.facts if not f.get("pin")), key=lambda f: f["used"])[:extra]
        self.facts = [f for f in self.facts if f not in old]
        self.archive.mkdir(parents=True, exist_ok=True)
        with (self.archive / f"kb-{datetime.date.today():%Y-%m}.jsonl").open("a", encoding="utf-8") as fh:
            fh.writelines(json.dumps(f, ensure_ascii=False) + "\n" for f in old)
        backup(self.archive)


def backup(folder):
    """Commit + push the archive if it is a git repo with a remote (private repo you set up once)."""
    git = ["git", "-C", str(folder)]
    if subprocess.run(git + ["remote"], capture_output=True, text=True, check=False).stdout.strip():
        subprocess.run(git + ["add", "-A"], capture_output=True, check=False)
        subprocess.run(git + ["commit", "-m", f"kb archive {datetime.date.today()}"], capture_output=True, check=False)
        subprocess.Popen(git + ["push", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
