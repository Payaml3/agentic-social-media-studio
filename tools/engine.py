"""The engine and its upgrades: keep a brand repo's engine current, and bring improvements back to the engine.

Every brand lives in its own repo, made from this one, with its own agents, budget, secrets and render machine
(a Mac, a rented GPU or GitHub's runner). What counts as "the engine" is listed in engine.json; everything else in a
brand repo (brands/<slug>/, founder/, videos/, data/, README.md, ...) belongs to the brand and is never touched.

In a brand repo:
  python tools/engine.py upgrade                    # the latest engine from engine.json's upstream (main)
  python tools/engine.py upgrade --ref v0.2.0       # a tag or commit
  python tools/engine.py upgrade --dry-run          # list what would change, write nothing
  python tools/engine.py upgrade --skip-workflows   # leave .github/workflows alone (Actions' token can't push them)
  python tools/engine.py version                    # the engine this repo runs

In the engine repo (maintainers): bring an improvement made in a brand repo back here, without the brand:
  python tools/engine.py import --from ../my-brand-repo [--dry-run]
  python tools/engine.py vendor --from ../solo-to-scale   # the agent team's skills, agents and hooks
  python tools/engine.py check                      # fails when a brand's name or personal detail slipped in

Upgrades come from a GitHub tarball of the upstream repo (GITHUB_TOKEN is sent when set, so a private upstream
works too), or from a local folder with --from-dir. Python 3 standard library only.
"""
from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "engine.json"
VERSION_FILE = ".engine-version"
WORKFLOWS = ".github/workflows/"
TEXT_SUFFIXES = {".py", ".md", ".json", ".yml", ".yaml", ".toml", ".txt", ".sh", ".ps1", ".js", ".ts", ".tsx",
                 ".html", ".css", ".cfg", ".ini", ".jsonl", ""}
SKIP_PARTS = {"__pycache__", "node_modules", ".pytest_cache", ".git"}


def load_manifest(root: Path) -> dict[str, Any]:
    return json.loads((root / MANIFEST).read_text(encoding="utf-8"))


def _is_dir_entry(p: str) -> bool:
    return p.endswith("/")


def _files_under(root: Path, entry: str) -> list[str]:
    """Repo-relative files for one manifest entry (a file, or a folder ending in /)."""
    base = root / entry
    if _is_dir_entry(entry):
        if not base.is_dir():
            return []
        return sorted(str(p.relative_to(root)).replace(os.sep, "/") for p in base.rglob("*")
                      if p.is_file() and not (SKIP_PARTS & set(p.relative_to(root).parts)))
    return [entry] if base.is_file() else []


def _covered(path: str, entries: list[str]) -> bool:
    return any(path == e or (_is_dir_entry(e) and path.startswith(e)) or fnmatch.fnmatch(path, e) for e in entries)


def check_safe(manifest: dict[str, Any]) -> list[str]:
    """Engine entries must never reach into a brand's own files."""
    prot = manifest.get("protected", [])
    out = []
    for e in manifest.get("engine", []):
        if e.startswith("/") or ".." in Path(e).parts:
            out.append(f"{e}: not a plain repo path")
        elif re.match(r"brands/(?!_template/)", e):
            out.append(f"{e}: brand folders belong to the brand")
        for p in prot:
            if e == p or (_is_dir_entry(p) and e.startswith(p)) or (_is_dir_entry(e) and p.startswith(e)):
                out.append(f"{e}: overlaps protected {p}")
    return out


def plan(src: Path, dst: Path, skip_workflows: bool = False) -> dict[str, list[str]]:
    """What an upgrade from src (an engine checkout) to dst (a brand repo) would add, change and remove."""
    new = load_manifest(src)
    problems = check_safe(new)
    if problems:
        raise SystemExit("refusing the upstream engine.json:\n  " + "\n  ".join(problems))
    old_entries = load_manifest(dst).get("engine", []) if (dst / MANIFEST).exists() else []
    entries = new["engine"]
    keep = lambda p: not (skip_workflows and p.startswith(WORKFLOWS))
    src_files = {f for e in entries for f in _files_under(src, e) if keep(f)}
    dst_files = {f for e in set(entries) | set(old_entries) for f in _files_under(dst, e) if keep(f)}
    dst_files = {f for f in dst_files if not _covered(f, new.get("protected", []))}
    added = sorted(f for f in src_files if not (dst / f).exists())
    changed = sorted(f for f in src_files if (dst / f).exists() and (dst / f).read_bytes() != (src / f).read_bytes())
    removed = sorted(dst_files - src_files)
    return {"added": added, "changed": changed, "removed": removed}


def apply(src: Path, dst: Path, p: dict[str, list[str]]) -> None:
    for f in p["added"] + p["changed"]:
        (dst / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / f, dst / f)
    for f in p["removed"]:
        (dst / f).unlink(missing_ok=True)


def fetch(repo: str, ref: str, into: Path) -> tuple[Path, str]:
    """Download and unpack repo@ref from GitHub; returns the unpacked folder and the commit it names."""
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/tarball/{ref}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "engine-upgrade"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        members = [m for m in tf.getmembers() if m.isfile() or m.isdir()]
        for m in members:
            if m.name.startswith("/") or ".." in Path(m.name).parts:
                raise SystemExit(f"unsafe path in the tarball: {m.name}")
        tf.extractall(into, members=members)
    top = next(p for p in into.iterdir() if p.is_dir())
    commit = top.name.rsplit("-", 1)[-1]
    return top, commit


def upgrade(dst: Path, repo: str | None, ref: str, from_dir: Path | None, dry_run: bool,
            skip_workflows: bool) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        if from_dir:
            src, commit = from_dir, "local"
        else:
            repo = repo or load_manifest(dst).get("upstream")
            if not repo:
                raise SystemExit("no upstream: pass --repo owner/name or set upstream in engine.json")
            src, commit = fetch(repo, ref, Path(tmp))
        p = plan(src, dst, skip_workflows)
        if not dry_run:
            apply(src, dst, p)
            (dst / VERSION_FILE).write_text(json.dumps({"upstream": repo or str(from_dir), "ref": ref, "commit": commit,
                                                        "version": load_manifest(src).get("version")}) + "\n",
                                            encoding="utf-8")
        return {"from": repo or str(from_dir), "ref": ref, "commit": commit,
                "version": load_manifest(src).get("version"), "dry_run": dry_run, **p}


# --- import: brand repo -> engine (maintainers) -------------------------------------------------------------

def rewrite(text: str, rules: list[list[Any]], path: str = "") -> str:
    """Apply [pattern, replacement] rules in order; a third element, a list of globs, limits a rule to those files."""
    for pat, repl, *only in rules:
        if only and path and not any(fnmatch.fnmatch(path, g) for g in only[0]):
            continue
        text = re.sub(pat, repl, text, flags=re.MULTILINE)
    return text


def _is_text(path: Path) -> bool:
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return False
    try:
        path.read_text(encoding="utf-8")
        return True
    except (UnicodeDecodeError, OSError):
        return False


GATE_NOTE = "   # off until the brand is set up (docs/new-brand.md)"


def gate_workflow(text: str, var: str) -> str:
    """Make every job of a workflow wait for the repository variable `var` to be "true", merged into any `if:`
    the job already has, so a fresh brand repo runs nothing on a schedule before it is set up."""
    cond = f"vars.{var} == 'true'"
    lines = text.split("\n")
    out: list[str] = []
    in_jobs = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        if re.match(r"^jobs:\s*$", ln):
            in_jobs = True
            out.append(ln)
            i += 1
            continue
        if in_jobs and re.match(r"^  [A-Za-z0-9_-]+:\s*$", ln):
            out.append(ln)
            j = i + 1
            while j < len(lines) and (lines[j].startswith("    ") or not lines[j].strip()):
                j += 1
            block = lines[i + 1:j]
            k = next((n for n, b in enumerate(block) if re.match(r"^    if:", b)), None)
            if k is None:
                block.insert(0, f"    if: {cond}{GATE_NOTE}")
            else:
                head = block[k]
                val = head.split("if:", 1)[1].strip()
                if val in (">-", ">", "|", "|-"):
                    e = k + 1
                    while e < len(block) and block[e].startswith("      "):
                        e += 1
                    block[k + 1:e] = [f"      {cond} && ("] + block[k + 1:e] + ["      )"]
                elif val.startswith("${{") and val.endswith("}}"):
                    block[k] = f"    if: ${{{{ {cond} && ({val[3:-2].strip()}) }}}}"
                else:
                    block[k] = f"    if: {cond} && ({val})"
            out += block
            i = j
            continue
        if in_jobs and re.match(r"^\S", ln):
            in_jobs = False
        out.append(ln)
        i += 1
    return "\n".join(out)


def import_from(brand_repo: Path, engine: Path, dry_run: bool) -> dict[str, list[str]]:
    """Copy the engine paths from a brand repo into the engine, minus the engine's own files and the excluded
    ones, rewriting the brand's name and personal details with the import rules."""
    m = load_manifest(engine)
    imp = m.get("import", {})
    own, exclude, rules = imp.get("own", []), imp.get("exclude", []), imp.get("replace", [])
    # engine paths, plus "seed": the starting files a new brand repo gets once (the agent team, founder/
    # structure) that upgrades leave alone afterwards, plus "map": one file in the brand repo -> another path here
    entries = [e for e in m["engine"] + imp.get("seed", []) if e not in own]
    maps = {dst: (src, extra) for src, dst, *rest in imp.get("map", []) for extra in [rest[0] if rest else []]}
    skip = lambda f: _covered(f, own) or _covered(f, exclude) or f in maps
    renames = imp.get("rename", [])   # [old prefix, new prefix]: a file or folder gets a general name here

    def ren(f: str) -> str:
        for a, b in renames:
            if f == a or (a.endswith("/") and f.startswith(a)):
                return b + f[len(a):]
        return f

    src_files = {f for e in entries for f in _files_under(brand_repo, e) if not skip(f)}
    dst_files = {f for e in entries for f in _files_under(engine, e) if not skip(f)}
    out: dict[str, list[str]] = {"added": [], "changed": [],
                                 "removed": sorted(dst_files - {ren(f) for f in src_files})}
    pairs = [(f, ren(f), []) for f in sorted(src_files)] + [(src, dst, extra) for dst, (src, extra) in sorted(maps.items())
                                                       if (brand_repo / src).is_file()]
    for sf, f, extra in pairs:
        s = brand_repo / sf
        if _is_text(s):
            text = rewrite(rewrite(s.read_text(encoding="utf-8"), rules, f), extra, f)
            gate = imp.get("gate_workflows") or {}
            if f.startswith(WORKFLOWS) and gate and Path(f).name not in gate.get("skip", []):
                text = gate_workflow(text, gate["variable"])
            data = text.encode("utf-8")
        else:
            data = s.read_bytes()
        d = engine / f
        if d.exists() and d.read_bytes() == data:
            continue
        out["changed" if d.exists() else "added"].append(f)
        if not dry_run:
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_bytes(data)
    if not dry_run:
        for f in out["removed"]:
            (engine / f).unlink(missing_ok=True)
    return out


def vendor(src_repo: Path, engine: Path, dry_run: bool) -> dict[str, list[str]]:
    """Copy the agent team's skills, agents and hooks in from a solo-to-scale checkout (engine.json "vendor"), so a
    brand repo needs no plugin. Each mapped folder here becomes an exact copy, with the vendor rewrite rules."""
    v = load_manifest(engine).get("vendor", {})
    excl, rules = v.get("exclude", []), v.get("replace", [])
    out: dict[str, list[str]] = {"added": [], "changed": [], "removed": []}
    for a, b in v.get("map", []):
        files = {f[len(a):]: f for f in _files_under(src_repo, a) if not _covered(f, excl)}
        nested = [y for x, y in v.get("map", []) if y != b and y.startswith(b)]   # folders another rule fills
        for f in _files_under(engine, b):
            if f[len(b):] not in files and not any(f.startswith(n) for n in nested):
                out["removed"].append(f)
                if not dry_run:
                    (engine / f).unlink()
                    for d in (engine / f).parents:
                        if d == engine or any(d.iterdir()):
                            break
                        d.rmdir()
        for rel, f in sorted(files.items()):
            s = src_repo / f
            data = (rewrite(s.read_text(encoding="utf-8"), rules, b + rel).encode("utf-8") if _is_text(s)
                    else s.read_bytes())
            d = engine / b / rel
            if d.exists() and d.read_bytes() == data:
                continue
            out["changed" if d.exists() else "added"].append(b + rel)
            if not dry_run:
                d.parent.mkdir(parents=True, exist_ok=True)
                d.write_bytes(data)
    return out


def check(engine: Path) -> list[str]:
    """Lines anywhere in the engine repo that match a forbidden pattern (a brand's name, a person, an address)."""
    m = load_manifest(engine)
    pats = [re.compile(p) for p in m.get("import", {}).get("forbid", [])]
    hits = []
    for p in sorted(engine.rglob("*")):
        rel = p.relative_to(engine)
        if not p.is_file() or SKIP_PARTS & set(rel.parts) or str(rel) in (MANIFEST, "LICENSE") or not _is_text(p):
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if any(r.search(line) for r in pats):
                hits.append(f"{rel}:{n}: {line.strip()[:160]}")
    return hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upgrade", help="replace this repo's engine with the latest from upstream")
    u.add_argument("--repo", help="owner/name; default: engine.json upstream")
    u.add_argument("--ref", default="main")
    u.add_argument("--from-dir", type=Path, help="an engine checkout on disk instead of GitHub")
    u.add_argument("--dry-run", action="store_true")
    u.add_argument("--skip-workflows", action="store_true")
    i = sub.add_parser("import", help="maintainers: bring engine changes back from a brand repo")
    i.add_argument("--from", dest="src", type=Path, required=True)
    i.add_argument("--dry-run", action="store_true")
    vd = sub.add_parser("vendor", help="maintainers: copy the agent skills, agents and hooks from solo-to-scale")
    vd.add_argument("--from", dest="src", type=Path, required=True)
    vd.add_argument("--dry-run", action="store_true")
    sub.add_parser("check", help="fail when a brand's name or a personal detail is in the engine")
    sub.add_parser("version", help="the engine this repo runs")
    a = ap.parse_args(argv)

    if a.cmd == "upgrade":
        r = upgrade(ROOT, a.repo, a.ref, a.from_dir, a.dry_run, a.skip_workflows)
        print(json.dumps(r, indent=2))
        return 0
    if a.cmd == "import":
        r = import_from(a.src.resolve(), ROOT, a.dry_run)
        print(json.dumps(r, indent=2))
        hits = [] if a.dry_run else check(ROOT)
        if hits:
            print("\nStill brand-specific (fix the rule in engine.json or the file):\n  " + "\n  ".join(hits))
            return 1
        return 0
    if a.cmd == "vendor":
        print(json.dumps(vendor(a.src.resolve(), ROOT, a.dry_run), indent=2))
        return 0
    if a.cmd == "check":
        hits = check(ROOT)
        print("\n".join(hits) if hits else "clean")
        return 1 if hits else 0
    if a.cmd == "version":
        f = ROOT / VERSION_FILE
        print(f.read_text(encoding="utf-8").strip() if f.exists() else '{"commit": "unknown (never upgraded)"}')
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
