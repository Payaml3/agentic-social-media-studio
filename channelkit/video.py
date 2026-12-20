"""One video = one folder under videos/<id>/ plus one GitHub issue (the ticket).

Layout of videos/<id>/:
  video.json     metadata and current stage (this module)
  idea.json      topic, angle, subtopic, hooks with scores        (hook scorer)
  script.json    beats: [{text, on_screen, image, seconds?}]      (scriptwriter)
  sources.json   [{claim, url, checked: bool}]                    (fact checker)
  assets/        images, clips, music                             (visuals)
  narration.wav  or narration.mp3                                 (voice)
  render/        long.mp4, short-1.mp4 ...                        (editor)
  package.json   title, description, tags, chapters, thumbnail    (packager)
  qa.json        result of channelkit.policy.qa()                  (QA)
  publish.json   upload ids and times                             (publisher)
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

STAGES = ["idea", "hooked", "scripted", "fact_checked", "voiced", "visualised", "rendered",
          "packaged", "qa_passed", "awaiting_approval", "approved", "scheduled", "live", "rejected"]


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:48] or "video"


@dataclass
class Video:
    id: str
    title: str
    kind: str = "long"                    # long | short
    parent: str | None = None             # for a Short cut from a long video
    subtopic: str = ""
    stage: str = "idea"
    ticket: int | None = None
    created: str = field(default_factory=now)
    history: list[dict[str, str]] = field(default_factory=list)

    @property
    def dir(self) -> Path:
        return config.videos_dir() / self.id

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "video.json").write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")

    def move(self, stage: str, note: str = "") -> None:
        if stage not in STAGES:
            raise ValueError(f"unknown stage {stage!r}; one of {STAGES}")
        self.history.append({"at": now(), "from": self.stage, "to": stage, "note": note})
        self.stage = stage
        self.save()

    def read(self, name: str, default: Any = None) -> Any:
        p = self.dir / name
        if not p.exists():
            return default
        return json.loads(p.read_text(encoding="utf-8"))

    def write(self, name: str, data: Any) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self.dir / name
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return p

    @classmethod
    def load(cls, vid: str) -> "Video":
        p = config.videos_dir() / vid / "video.json"
        return cls(**json.loads(p.read_text(encoding="utf-8")))

    @classmethod
    def new(cls, title: str, kind: str = "long", subtopic: str = "", parent: str | None = None) -> "Video":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
        base = f"{stamp}-{slug(title)}"
        vid, n = base, 2
        while (config.videos_dir() / vid).exists():
            vid, n = f"{base}-{n}", n + 1
        v = cls(id=vid, title=title, kind=kind, subtopic=subtopic, parent=parent)
        v.save()
        return v


def all_videos() -> list[Video]:
    root = config.videos_dir()
    if not root.exists():
        return []
    out = []
    for p in sorted(root.glob("*/video.json")):
        out.append(Video(**json.loads(p.read_text(encoding="utf-8"))))
    return out
