"""Command line the agents call.

  python -m channelkit new "Why do phones die faster in the cold?" --subtopic batteries
  python -m channelkit stage <id> scripted --note "..."
  python -m channelkit qa <id>
  python -m channelkit render <id> [--kind short]
  python -m channelkit cut <id> --start 12.5 --end 48 --name short-1
  python -m channelkit publish <id> [--live]
  python -m channelkit tiktok-post <id> [--live] [--privacy SELF_ONLY]
  python -m channelkit tiktok-auth
  python -m channelkit facebook-post <id> [--live]
  python -m channelkit facebook-backfill [--live] [--max 1] [--fresh]
  python -m channelkit instagram-post [--live] [--backfill] [--max 1]
  python -m channelkit stories-post [--live]
  python -m channelkit youtube-auth
  python -m channelkit status
  python -m channelkit analytics [--live]
  python -m channelkit trends [--query "why does" ...]   # needs YOUTUBE_API_KEY
  python -m channelkit competitors [--lessons]          # format-analyst: daily competitor sweep, lessons guard
  python -m channelkit kill-switch on|off [--all]
  python -m channelkit new-brand deep-sea-daily --name "Deep Sea Daily" --owner Sam --niche "ocean science"
  python -m channelkit brands
  python -m channelkit roles [--live | --script]
  python -m channelkit dashboard [--out .dashboard/channel]
  python -m channelkit spend 35 --video <id> --what video_clip [--record]   # refuses past the brand's caps

Every command takes --brand <slug> (or BRAND=<slug>); the default is brands/DEFAULT.
"""
from __future__ import annotations

import argparse
import shutil
import json
import sys
from pathlib import Path

from . import analytics, brands, config, policy, publish, render
from .video import STAGES, Video, all_videos

FILM_READY = ("fact_checked", "voiced")   # the Mac makes the voice and the 3D film from here

brands_list = config.brands


def _hook_score(v) -> int:
    idea = v.read("idea.json", {}) or {}
    chosen = idea.get("chosen_hook")
    return max((h.get("score", 0) for h in idea.get("hooks", []) if not chosen or h.get("hook") == chosen), default=0)


def _script_problems(v) -> list[str]:
    """QA's checks that only read the script (shape, sources, style): a Short failing one would fail QA after
    hours of filming (the stomach-growl Short, 2026-12-16), so the Mac skips it until the script is fixed."""
    out = []
    for check in (policy.check_script_shape, policy.check_sources, policy.check_style):
        r = check(v)
        if not r["ok"]:
            out.append(f"{r['name']}: {r['detail']}")
    if out:
        print(f"skipped {v.id}: " + "; ".join(out), file=sys.stderr)
    return out


def _last_opener() -> str:
    """The opener shape of the latest Short scheduled or published (by its slot)."""
    slots = [(t, v) for v in all_videos() if v.kind == "short" and (t := policy._publish_time(v)) is not None]
    if not slots:
        return ""
    beats = (max(slots, key=lambda p: p[0])[1].read("script.json", {}) or {}).get("beats") or [{}]
    return policy.opener_shape(str(beats[0].get("text", "")))


def _same_opener_as_last(v) -> bool:
    """you_opener: "never open the same way as the last Short published". The brain-freeze film stopped twice on
    this (2026-12-21: a third "Your..." in a row), so the Mac films a differently-opened Short first."""
    beats = (v.read("script.json", {}) or {}).get("beats") or [{}]
    shape = policy.opener_shape(str(beats[0].get("text", "")))
    if shape and shape == _last_opener():
        print(f'skipped {v.id}: it opens "{shape}..." like the last Short scheduled; it films after a Short that'
              " opens another way", file=sys.stderr)
        return True
    return False


FAILS_PER_SCRIPT = 2  # films of one unchanged script that may fail before the Mac stops trying it


def _script_hash(v) -> str:
    """The first 12 hex of the script's SHA-1, as `shasum` prints it on the Mac (explainer3d.yml's failed mark)."""
    import hashlib
    p = Path(v.dir) / "script.json"
    return hashlib.sha1(p.read_bytes()).hexdigest()[:12] if p.exists() else ""


def _given_up(v, failed_dir: Path | None) -> bool:
    """The same script failed FAILS_PER_SCRIPT films in a row: on 16 December the Mac retried two Shorts ten times
    in five hours, each stopping at the same hook gate. A changed script.json starts the count again."""
    m = failed_dir / v.id if failed_dir else None
    if not m or not m.exists():
        return False
    parts = m.read_text().split()
    if len(parts) != 2 or not parts[1].isdigit() or parts[0] != _script_hash(v):
        return False
    if int(parts[1]) >= FAILS_PER_SCRIPT:
        print(f"skipped {v.id}: its last {parts[1]} films failed on this script; fix the script to film it again",
              file=sys.stderr)
        return True
    return False


def _film_order(ready, failed_dir: Path | None) -> list[str]:
    """Scripts under the retention rules and fun topics (created from policy.SHAPE_FROM, founder 2026-12-15) first,
    then best hook; a Short whose last film failed goes to the back (oldest failure first), so one bad Short
    never holds up the rest of the queue and is still retried when nothing else waits. A failure marked on an
    older script does not count: the fixed script takes its place by hook again (asparagus, 2026-12-18)."""
    def failed_at(v) -> float:
        m = failed_dir / v.id if failed_dir else None
        if not m or not m.exists():
            return 0.0
        parts = m.read_text().split()
        if len(parts) == 2 and parts[0] != _script_hash(v):
            return 0.0
        return m.stat().st_mtime
    def old_rules(v) -> bool:
        return str(getattr(v, "created", "") or "")[:10] < policy.SHAPE_FROM
    from .refilm import is_refilm   # a scheduled Short filmed again goes first: its slot is close (2026-12-20)
    return [v.id for v in sorted(ready, key=lambda v: (not is_refilm(v), failed_at(v) > 0, failed_at(v), old_rules(v), -_hook_score(v), v.id))]


def modes_machines(a: dict) -> list[str]:
    from . import modes
    return modes.machines(a["slug"], a["mode"])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="channelkit")
    p.add_argument("--brand", help="brand slug under brands/ (default: BRAND, brands/DEFAULT, or the only brand)")
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new"); n.add_argument("title"); n.add_argument("--kind", default="long", choices=["long", "short"])
    n.add_argument("--subtopic", default=""); n.add_argument("--parent")
    s = sub.add_parser("stage"); s.add_argument("id"); s.add_argument("stage", choices=STAGES); s.add_argument("--note", default="")
    q = sub.add_parser("qa"); q.add_argument("id")
    r = sub.add_parser("render"); r.add_argument("id"); r.add_argument("--kind", choices=["long", "short"])
    ar = sub.add_parser("ar", help="AR style: build props for renderers/mascot-ar and render (mascot over realistic shots)")
    ar.add_argument("id"); ar.add_argument("--props-only", action="store_true", help="write props.json and the mix, skip the render")
    ar.add_argument("--browser", help="Chrome/Chromium binary for Remotion, if it can't find one")
    ar.add_argument("--out", default="short.mp4")
    ar.add_argument("--platform", choices=["youtube", "tiktok", "instagram", "all"],
                    help="end card for one platform (render/short-<platform>.mp4); all = every platform")
    nf = sub.add_parser("next-film", help="id of the next Short for the Mac 3D film (fact-checked, not filmed, not published)")
    nf.add_argument("--failed-dir", help="folder of <id> markers for films that failed: those go to the back of the queue")
    nf.add_argument("--work", help="the Mac's film folder: with it, a long video's next chapter may be picked "
                    "when the Shorts are far enough ahead (channelkit/longform.py)")
    sc = sub.add_parser("script-check", help="the checks the Mac's queue runs on a Short's script (shape, the "
                        "pre-render gate items a script decides, sources, style): PASS or FAIL with every reason")
    sc.add_argument("id", nargs="?", help="one video; without it, every Short not yet filmed or published")
    lg = sub.add_parser("long", help="the weekly long video, filmed one chapter at a time on the Mac")
    lg.add_argument("action", choices=["next", "prepare", "assemble", "check"])
    lg.add_argument("id"); lg.add_argument("chapter", nargs="?", type=int)
    lg.add_argument("--work", required=True, help="the Mac's film folder ($E3D_WORK)")
    vc = sub.add_parser("voice", help="narrate the script in the brand's voice (a free voice anywhere; a cloned voice on the Mac)")
    vc.add_argument("id"); vc.add_argument("--force", action="store_true")
    wd = sub.add_parser("words", help="per-word timings of the narration (forced alignment), as JSON")
    wd.add_argument("id"); wd.add_argument("--out")
    vk = sub.add_parser("voice-check", help="is the narration in the locked clone voice? (exit 1 if not)")
    vk.add_argument("id")
    mu = sub.add_parser("music", help="a licence-free music bed as long as the narration plus the end card (WAV)")
    mu.add_argument("id"); mu.add_argument("--out", required=True); mu.add_argument("--tail", type=float, default=4.0)
    sx = sub.add_parser("sfx", help="per-shot sound effects made with Earshot from words (WAVs + sfx.json)")
    sx.add_argument("id"); sx.add_argument("--out", required=True)
    sx.add_argument("--plan", help='JSON list [{"beat": 0, "sound": "...", "offset": 0.2}]; default: the beats\' scene.sfx')
    sx.add_argument("--no-cut-whoosh", action="store_true", help="skip the shared soft cut whoosh")
    cv = sub.add_parser("cover", help="topic cover: cover.png and the title on the Short's first second")
    cv.add_argument("id"); cv.add_argument("--png-only", action="store_true", help="only cover.png, leave the films")
    cv.add_argument("--cover-frame", action="store_true",
                    help="put cover.png on the first frames of the TikTok and Instagram cuts (their default cover)")
    cv.add_argument("--set-youtube", action="store_true", help="also set cover.png as its YouTube thumbnail")
    ms = sub.add_parser("master", help="final level for social video: voice-forward, -11 LUFS, peaks under -1 dBTP")
    ms.add_argument("files", nargs="+")
    r3 = sub.add_parser("render3d", help="render the script's 3D beats in Blender (renderers/blender)")
    r3.add_argument("id"); r3.add_argument("--backend", choices=["local", "runpod"]); r3.add_argument("--preview", action="store_true")
    c = sub.add_parser("cut"); c.add_argument("id"); c.add_argument("--start", type=float, required=True)
    c.add_argument("--end", type=float, required=True); c.add_argument("--name", required=True)
    u = sub.add_parser("publish"); u.add_argument("id"); u.add_argument("--live", action="store_true")
    rf = sub.add_parser("refilm", help="send a scheduled Short back to the Mac to be filmed again; its new film replaces the old upload")
    rf.add_argument("id"); rf.add_argument("--reason", required=True)
    th = sub.add_parser("thumbnails", help="set cover.png on uploads whose YouTube thumbnail is missing or was refused")
    th.add_argument("--live", action="store_true"); th.add_argument("--limit", type=int, default=3)
    fp = sub.add_parser("footage-plan", help="footage_edit: jump-cut plan (edit.json) from the clips in videos/<id>/footage/")
    fp.add_argument("id")
    sub.add_parser("modes", help="production modes, the brand's mode and where it may render")
    sub.add_parser("youtube-auth", help="one-time YouTube sign-in on your own computer (uploads, analytics, comment replies); prints the refresh token for GitHub Secrets")
    sub.add_parser("tiktok-auth", help="one-time TikTok sign-in on your own computer; prints the refresh token for GitHub Secrets")
    tp = sub.add_parser("tiktok-post", help="Direct Post a video's Short to TikTok (dry run unless --live)")
    tp.add_argument("id"); tp.add_argument("--live", action="store_true")
    tp.add_argument("--privacy", default="SELF_ONLY", help="SELF_ONLY until TikTok audits the app")
    tp.add_argument("--draft", action="store_true", help="send to the TikTok inbox as a draft instead of posting")
    fb = sub.add_parser("facebook-post", help="post a video's Short to the Facebook Page as a Reel at its YouTube slot (dry run unless --live)")
    fb.add_argument("id"); fb.add_argument("--live", action="store_true")
    fbb = sub.add_parser("facebook-backfill", help="post Shorts already on YouTube to the Facebook Page, a few per run (dry run unless --live)")
    fbb.add_argument("--live", action="store_true"); fbb.add_argument("--max", type=int, default=1)
    fbb.add_argument("--fresh", action="store_true", help="every new Short (slot ahead or in the last 12 h), at its YouTube slot")
    ig = sub.add_parser("instagram-post", help="post Shorts whose YouTube slot has come to Instagram as Reels; --backfill for older ones (dry run unless --live)")
    ig.add_argument("--live", action="store_true"); ig.add_argument("--backfill", action="store_true")
    ig.add_argument("--max", type=int, default=1, help="backfill: how many in this run")
    st = sub.add_parser("stories-post", help="post a Story on Instagram and the Facebook Page for each Short whose slot just came and whose Reel is up (dry run unless --live)")
    st.add_argument("--live", action="store_true")
    sub.add_parser("status")
    a = sub.add_parser("analytics"); a.add_argument("--live", action="store_true")
    cm = sub.add_parser("comments", help="answer YouTube, Facebook and Instagram comments: fetch the inbox, then post the agent's replies")
    cm.add_argument("action", choices=["fetch", "post"]); cm.add_argument("--live", action="store_true")
    tr = sub.add_parser("trends", help="rank rising questions by outlier score (YouTube Data API key)")
    tr.add_argument("--query", action="append"); tr.add_argument("--days", type=int, default=30)
    tr.add_argument("--top", type=int, default=20)
    cp = sub.add_parser("competitors", help="daily competitor format sweep (YouTube Data API key)")
    cp.add_argument("--lessons", action="store_true", help="show the lessons ledger and what each may do now")
    k = sub.add_parser("kill-switch"); k.add_argument("state", choices=["on", "off"])
    k.add_argument("--all", action="store_true", help="every brand in this repo")
    nb = sub.add_parser("new-brand", help="copy brands/_template to brands/<slug>")
    nb.add_argument("slug"); nb.add_argument("--name", required=True); nb.add_argument("--owner", default="the owner")
    nb.add_argument("--niche", default=""); nb.add_argument("--audience", default=""); nb.add_argument("--country", default="GB")
    nb.add_argument("--due", default="2027-12-31")
    it = sub.add_parser("init", help="set up a new brand: asks what it is and how it makes videos, then writes brands/<slug>")
    for k in ("slug", "name", "owner", "niche", "audience", "language", "mode", "style", "mascot", "voice", "platforms",
              "shorts", "credits-cap", "accent", "bg", "presenter", "film", "gpu-cap", "script"):
        it.add_argument(f"--{k}")
    it.add_argument("--yes", action="store_true", help="use the defaults for anything not given")
    it.add_argument("--own-repo", action="store_true", help="fresh repo from the template: make it the default brand; brands/MAC lists it only with --film mac")
    sub.add_parser("brands", help="list the brands in this repo")
    ro = sub.add_parser("roles", help="propose this brand's agent roles to solo-to-scale")
    ro.add_argument("--live", action="store_true", help="open the hire requests on GitHub (default: preview only)")
    ro.add_argument("--script", action="store_true", help="print the propose commands as a shell script")
    sp = sub.add_parser("spend", help="check or record Higgsfield credits against the brand's caps")
    sp.add_argument("credits", type=float, nargs="?"); sp.add_argument("--video", default="")
    sp.add_argument("--kind", default="long", choices=["long", "short"]); sp.add_argument("--what", default="")
    sp.add_argument("--job", default=""); sp.add_argument("--record", action="store_true")
    db = sub.add_parser("dashboard", help="build the channel dashboard page (every brand)")
    db.add_argument("--out", default=".dashboard/channel")
    args = p.parse_args(argv)
    config.select(args.brand)

    if args.cmd == "init":
        from . import installer
        given = {k: getattr(args, k) for k in ("slug", "name", "owner", "niche", "audience", "language", "mode", "style",
                                                 "mascot", "voice", "platforms", "shorts", "credits_cap", "accent", "bg",
                                                 "presenter", "film", "gpu_cap", "script")}
        try:
            a = installer.ask(given, yes=args.yes)
            d = installer.install(a, own_repo=args.own_repo)
        except ValueError as e:
            print("NOT CREATED:", e)
            return 1
        print(f"Created brands/{d.name} (mode {a['mode']}, renders on "
              f"{', '.join(modes_machines(a))})")
        for w in installer.warnings(a):
            print("NOTE:", w)
        print("\nNext:")
        for i, s_ in enumerate(installer.next_steps(a), 1):
            print(f"{i}. {s_}")
        return 0
    if args.cmd == "new-brand":
        d = brands.new_brand(args.slug, args.name, args.owner, args.niche, args.audience, args.country, args.due)
        print(f"created {d.relative_to(config.ROOT)}: fill in config.yaml, brand.md, voice.md and roles.json, "
              f"then add its secrets (see docs/new-brand.md)")
        return 0
    if args.cmd == "brands":
        default = config.brand() if (config.BRANDS / "DEFAULT").exists() else ""
        for b in brands_list():
            c = config.load_brand(b)["channel"]
            print(f"{'*' if b == default else ' '} {b:20} {c['name']}  ({c.get('niche', '')})")
        return 0
    if args.cmd == "dashboard":
        from . import dashboard
        print(dashboard.build(Path(args.out)))
        return 0
    if args.cmd == "spend":
        from . import budget
        if args.credits is None:
            print(json.dumps({"month": budget.month_total(), "caps": budget.caps()}, indent=2))
            return 0
        ok, why = budget.allow(args.credits, args.video, args.kind, args.what)
        if ok and args.record:
            budget.record(args.credits, args.video, args.what, args.job)
        print(("OK " if ok else "REFUSED ") + why)
        return 0 if ok else 1
    if args.cmd == "roles":
        if args.script:
            print(brands.shell_script(), end="")
            return 0
        res = brands.propose_roles(dry_run=not args.live)
        for r in res:
            print(r["output"] if not args.live else f"{'OK ' if r['ok'] else 'ERR'} {r['role']}: {r['output'].strip()[:200]}")
        return 0 if all(r["ok"] for r in res) else 1
    if args.cmd == "new":
        v = Video.new(args.title, kind=args.kind, subtopic=args.subtopic, parent=args.parent)
        print(v.id)
    elif args.cmd == "stage":
        v = Video.load(args.id); v.move(args.stage, args.note); print(f"{v.id}: {v.stage}")
    elif args.cmd == "qa":
        res = policy.qa(Video.load(args.id))
        for chk in res["checks"]:
            print(f"{'PASS' if chk['ok'] else 'FAIL'}  {chk['name']}: {chk['detail']}")
        print("AI label (YouTube, TikTok, Instagram):", res["contains_synthetic_media"], res.get("ai_media"))
        print("QA", "PASSED" if res["passed"] else "FAILED")
        return 0 if res["passed"] else 1
    elif args.cmd == "footage-plan":
        from . import footage
        print(json.dumps(footage.plan(Video.load(args.id)), indent=2))
    elif args.cmd == "modes":
        from . import modes
        slug, cfg = config.brand(), config.load()
        for m, d in modes.MODES.items():
            print(f"{m:13} {'ready  ' if d['ready'] else 'planned'} {d['what']}")
        mode = modes.current(cfg)
        print(f"\n{slug}: {mode}; renders on {', '.join(modes.machines(slug, mode))}")
        problems = modes.check(slug, cfg)
        for pr in problems:
            print("PROBLEM:", pr)
        return 1 if problems else 0
    elif args.cmd == "render":
        from . import modes
        if modes.current() == "motion2d":
            from . import motion2d
            print(motion2d.make(Video.load(args.id), kind=args.kind))
        elif modes.current() == "footage_edit":
            from . import footage
            print(footage.make(Video.load(args.id), kind=args.kind))
        else:
            print(render.render(Video.load(args.id), kind=args.kind))
    elif args.cmd == "ar":
        from . import mascot_ar
        v = Video.load(args.id)
        if args.props_only:
            print(mascot_ar.build(v))
        elif args.platform == "all":
            yt = mascot_ar.render(v, browser=args.browser, platform="youtube")
            follow = mascot_ar.render(v, browser=args.browser, platform="tiktok")
            insta = follow.with_name("short-instagram.mp4")
            shutil.copy(follow, insta)  # TikTok and Instagram share the same "follow" end card
            print(yt, follow, insta, sep="\n")
        else:
            print(mascot_ar.render(v, args.out, args.browser, args.platform))
    elif args.cmd == "refilm":
        from . import refilm
        print(json.dumps(refilm.prepare(Video.load(args.id), args.reason)))
    elif args.cmd == "next-film":
        from .video import all_videos
        hook_min = config.load().get("style", {}).get("quality", {}).get("min_hook_score_film", 81)
        ready = [v for v in all_videos() if v.kind == "short" and v.stage in FILM_READY
                 and _hook_score(v) >= hook_min
                 and not (v.dir / "render" / "short.mp4").exists()
                 and not (v.dir / "render" / "short-youtube.mp4").exists()   # what film-to-inbox commits
                 and not (v.dir / "publish.json").exists()
                 and not _script_problems(v)]
        fd = Path(args.failed_dir) if args.failed_dir else None
        ready = [v for v in ready if not _given_up(v, fd) and not _same_opener_as_last(v)]
        pick = _film_order(ready, fd)[0] if ready else ""
        if args.work:
            from . import longform
            vids = all_videos()
            if longform.may_film_long(vids, len(ready)):
                longs = [v for v in vids if v.kind == "long" and v.stage in FILM_READY
                         and not (v.dir / "publish.json").exists() and not _given_up(v, fd)
                         and not (v.dir / "chapters.json").exists()   # assembled and handed over: waits to upload
                         and not longform.chapter_problems(v.read("script.json", {}) or {})
                         and policy.check_sources(v)["ok"]]
                longs.sort(key=lambda v: v.created)   # the oldest long video first: finish one before the next
                if longs:
                    pick = longs[0].id
        print(pick)
    elif args.cmd == "script-check":
        from .video import all_videos
        vids = [Video.load(args.id)] if args.id else [
            v for v in all_videos() if v.kind == "short" and v.stage in ("hooked", "scripted", *FILM_READY)
            and str(v.created)[:10] >= policy.SHAPE_FROM
            and not (v.dir / "publish.json").exists() and not (v.dir / "render" / "short-youtube.mp4").exists()]
        bad = 0
        for v in vids:
            problems = _script_problems(v) if (v.dir / "script.json").exists() else ["no script.json"]
            bad += bool(problems)
            print(("FAIL " if problems else "PASS ") + v.id + "".join(f"\n  - {p}" for p in problems))
        return 1 if bad else 0
    elif args.cmd == "long":
        from . import longform
        v = Video.load(args.id)
        script = v.read("script.json", {}) or {}
        work = Path(args.work)
        if args.action == "next":
            n = longform.next_chapter(script, work, v.id)
            print("" if n is None else n)
        elif args.action == "prepare":
            if args.chapter is None:
                raise SystemExit("long prepare needs a chapter number")
            from . import mascot_ar
            from .align import align
            texts = [b["text"] for b in script["beats"]]
            narration = mascot_ar.narration_file(v)
            audio = mascot_ar.load_mono(narration)
            if not align(texts, audio, mascot_ar.SR):   # chapter cuts on guessed timings would split a word
                raise SystemExit("the narration could not be aligned to the script: no chapter is cut on guesses")
            words, _ = mascot_ar.word_timing(texts, audio)
            words = [{"word": w["word"], "start": w["startMs"] / 1000, "end": w["endMs"] / 1000} for w in words]
            info = longform.prepare(script, words, args.chapter, narration,
                                    longform.chapter_dir(work, v.id, args.chapter), len(audio) / mascot_ar.SR)
            print(json.dumps(info, indent=1, ensure_ascii=False))
        elif args.action == "assemble":
            print(json.dumps(longform.assemble(v, work), indent=1, ensure_ascii=False))
        else:
            res = longform.check(v)
            print(("PASS " if res["ok"] else "FAIL ") + res["detail"])
            return 0 if res["ok"] else 1
    elif args.cmd == "voice" and config.load()["production"].get("tts_provider") != "clone":
        from . import tts
        v = Video.load(args.id)
        texts = [b["text"] for b in json.loads((v.dir / "script.json").read_text())["beats"]]
        try:
            print(tts.narrate(" ".join(texts), v.dir / "narration.mp3"))
        except tts.TTSError as e:
            print("NO VOICE:", e)
            return 1
    elif args.cmd == "voice":
        from . import voiceclone
        v = Video.load(args.id)
        prod = config.load()["production"]
        out = v.dir / "narration.mp3"
        stamp = v.dir / "narration.voice"
        want = f'{prod["tts_voice_id"]} {voiceclone.VERSION}'
        if out.exists() and not args.force and stamp.exists() and stamp.read_text().strip() == want:
            print(f"{out} already in the cloned voice")
        else:
            texts = [b["text"] for b in json.loads((v.dir / "script.json").read_text())["beats"]]
            ref = config.ROOT / prod["tts_voice_id"]
            accent = config.ROOT / prod["tts_accent"] if prod.get("tts_accent") else None
            scores = voiceclone.narrate(texts, out, ref, accent=accent)
            v.write("voice.json", {**voiceclone.record(ref, scores, accent), "spoken_text": "\n".join(texts)})
            (v.dir / "narration.wav").unlink(missing_ok=True)
            stamp.write_text(want + "\n")
            print(out)
    elif args.cmd == "words":
        from . import mascot_ar
        v = Video.load(args.id)
        texts = [b["text"] for b in v.script()["beats"]] if hasattr(v, "script") else [b["text"] for b in json.loads((v.dir / "script.json").read_text())["beats"]]
        from .align import align
        audio = mascot_ar.load_mono(mascot_ar.narration_file(v))
        aligned = bool(align(texts, audio, mascot_ar.SR))  # False: timings are an even spread, not the real speech
        words, _ = mascot_ar.word_timing(texts, audio)
        data = json.dumps({"aligned": aligned, "words": [{"word": w["word"], "start": w["startMs"] / 1000, "end": w["endMs"] / 1000} for w in words]}, indent=1)
        if args.out:
            Path(args.out).write_text(data)
        print(data if not args.out else args.out)
    elif args.cmd == "voice-check":
        from . import voiceclone
        prod = config.load()["production"]
        res = voiceclone.check(Video.load(args.id), config.ROOT / prod["tts_voice_id"],
                               config.ROOT / prod["tts_accent"] if prod.get("tts_accent") else None)
        print(f"{'PASS' if res['ok'] else 'FAIL'}  {res['detail']}")
        return 0 if res["ok"] else 1
    elif args.cmd == "music":
        from . import mascot_ar, film
        v = Video.load(args.id)
        print(film.music(v, Path(args.out), mascot_ar.narration_file(v), tail=args.tail))
    elif args.cmd == "sfx":
        from . import sfx
        v = Video.load(args.id)
        plan = json.loads(Path(args.plan).read_text()) if args.plan else None
        print(sfx.make(v, Path(args.out), plan, cut_whoosh=not args.no_cut_whoosh))
    elif args.cmd == "cover":
        from . import cover
        v = Video.load(args.id)
        res = cover.run(v, png_only=args.png_only, with_cover_frame=args.cover_frame)
        if args.set_youtube:
            vid = (v.read("publish.json", {}) or {}).get("youtube_id") or publish.find_youtube_id(v)
            res["youtube"] = publish.set_thumbnail(v, vid) if vid else "not found on the channel"
        print(json.dumps(res))
    elif args.cmd == "master":
        from . import film
        for f in args.files:
            print(json.dumps(film.master(Path(f))))
    elif args.cmd == "render3d":
        from . import scene3d
        for path in scene3d.render(Video.load(args.id), args.backend, args.preview):
            print(path)
    elif args.cmd == "cut":
        v = Video.load(args.id)
        out = render.vertical_cut(v.dir / "render" / "long.mp4", args.start, args.end, v.dir / "render" / f"{args.name}.mp4")
        print(out)
    elif args.cmd == "thumbnails":
        print(json.dumps(publish.retry_thumbnails(live=args.live, limit=args.limit), indent=2, default=str))
    elif args.cmd == "publish":
        print(json.dumps(publish.publish(Video.load(args.id), live=args.live), indent=2, default=str))
    elif args.cmd == "youtube-auth":
        from . import youtube_auth
        youtube_auth.sign_in()
    elif args.cmd == "tiktok-auth":
        from . import tiktok
        tiktok.sign_in()
    elif args.cmd == "tiktok-post":
        print(json.dumps(publish.tiktok_publish(Video.load(args.id), live=args.live, privacy=args.privacy, draft=args.draft), indent=2, default=str))
    elif args.cmd == "facebook-post":
        print(json.dumps(publish.facebook_publish(Video.load(args.id), live=args.live), indent=2, default=str))
    elif args.cmd == "facebook-backfill":
        print(json.dumps(publish.facebook_backfill(live=args.live, limit=args.max, fresh=args.fresh), indent=2, default=str))
    elif args.cmd == "instagram-post":
        print(json.dumps(publish.instagram_run(live=args.live, backfill=args.backfill, limit=args.max), indent=2, default=str))
    elif args.cmd == "stories-post":
        from . import stories
        print(json.dumps(stories.run(live=args.live), indent=2, default=str))
    elif args.cmd == "status":
        for v in all_videos():
            print(f"{v.stage:18} {v.kind:5} {v.id}  {v.title}")
    elif args.cmd == "analytics":
        print(json.dumps(analytics.snapshot(live=args.live), indent=2))
    elif args.cmd == "comments":
        from . import comments
        res = comments.fetch(live=args.live) if args.action == "fetch" else comments.post(live=args.live)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.cmd == "trends":
        from . import trends
        res = trends.sweep(args.query, args.days, args.top)
        print(trends.write(res)); print(json.dumps(res["ranked"][:5], indent=2))
    elif args.cmd == "competitors":
        from . import competitors
        if args.lessons:
            for r in competitors.ledger_report(config.data_dir()):
                print(f"{r['state']:9} {r['area']:9} {r['id']}: {r['why']}")
        else:
            res = competitors.sweep()
            print(competitors.write(res)); print(res["summary"])
    elif args.cmd == "kill-switch":
        f = config.ROOT / "data" / "KILL_SWITCH" if args.all else config.kill_switch_file()
        if args.state == "on":
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text("publishing stopped\n")
        elif f.exists():
            f.unlink()
        print(f"kill switch {args.state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
