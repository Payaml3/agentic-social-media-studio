"""Brands: create a new one from brands/_template, and turn a brand's roles into solo-to-scale hire requests."""
from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import config

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
WHY = "One stage of the {name} video pipeline; it runs on every video toward the goal: {goal}"


def new_brand(slug: str, name: str, owner: str = "the owner", niche: str = "", audience: str = "",
              country: str = "GB", due: str = "2027-12-31") -> Path:
    """Copy brands/_template to brands/<slug>, filling the placeholders. Never overwrites a brand."""
    if not SLUG.match(slug):
        raise ValueError("slug: 3 to 40 lowercase letters, digits and dashes, e.g. 'deep-sea-daily'")
    dest = config.BRANDS / slug
    if dest.exists():
        raise FileExistsError(f"brands/{slug} already exists")
    shutil.copytree(config.BRANDS / "_template", dest)
    values = {"{slug}": slug, "{name}": name, "{owner}": owner, "{niche}": niche or "TODO",
              "{audience}": audience or "TODO", "{country}": country, "{due}": due}
    for p in dest.rglob("*"):
        if p.is_file() and p.suffix in {".yaml", ".md", ".json"}:
            text = p.read_text(encoding="utf-8")
            for k, v in values.items():
                text = text.replace(k, v)
            p.write_text(text, encoding="utf-8")
    return dest


def role_commands(slug: str | None = None, by: str = "chief-of-staff") -> list[list[str]]:
    """One `tools/roles.py propose` command per role in brands/<slug>/roles.json.

    With several brands in one repo, role ids are prefixed with the brand slug so they don't clash.
    """
    slug = slug or config.brand()
    cfg = config.load_brand(slug)
    roles = json.loads((config.BRANDS / slug / "roles.json").read_text(encoding="utf-8"))["roles"]
    prefix = f"{slug}-" if len(config.brands()) > 1 else ""
    why = WHY.format(name=cfg["channel"]["name"], goal=cfg["goal"]["statement"])
    out = []
    for r in roles:
        a = ["python3", "tools/roles.py", "propose", prefix + r["id"], "--title", r["title"], "--mission", r["mission"],
             "--why", why, "--budget", str(r["monthly_budget_usd"]), "--by", by, "--tier", r["tier"],
             "--access", r["access"], "--reports-to", r.get("reports_to") or "chief-of-staff"]
        for o in r.get("owns", []):
            a += ["--owns", o]
        for n in r.get("never", []):
            a += ["--never", n]
        for s in r.get("skills", []):
            a += ["--skills", s]
        if r.get("cron"):
            a += ["--cron", r["cron"]]
        ft = r.get("first_task") or {}
        if ft:
            a += ["--first-title", ft["title"], "--first-goal", ft["goal"], "--first-done-when", ft["done_when"]]
        out.append(a)
    return out


def propose_roles(slug: str | None = None, dry_run: bool = True) -> list[dict[str, Any]]:
    """Run the propose commands. A dry run prints each hire request; a real run opens them on GitHub."""
    root = config.ROOT
    if not (root / "tools" / "roles.py").exists():
        raise RuntimeError("tools/roles.py is missing: run solo-to-scale init on this repo first")
    results = []
    for cmd in role_commands(slug):
        p = subprocess.run(cmd + (["--dry-run"] if dry_run else []), cwd=root, capture_output=True, text=True)
        # roles.py exits 3 ("waiting for the founder") when a request is written or previewed
        results.append({"role": cmd[3], "ok": p.returncode in (0, 3), "output": p.stdout + p.stderr})
    return results


def shell_script(slug: str | None = None) -> str:
    lines = ["#!/usr/bin/env bash", "set -uo pipefail  # roles.py exits 3 (waiting for the founder) on success"]
    lines += [" ".join(shlex.quote(x) for x in c) + ' "$@"' for c in role_commands(slug)]
    return "\n".join(lines) + "\n"
