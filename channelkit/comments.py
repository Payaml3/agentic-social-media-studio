"""Answer comments on the channel's YouTube videos in the mascot's voice (founder 2026-12-17: "reply to comments and like them"),
and on the Facebook Page's Reels and the Instagram account's posts (founder 2026-12-18, channelkit/meta_comments.py).
comments.platforms in the brand config picks which; a platform that is not connected or lacks a permission is
skipped and named in the run's "errors", and the others still run.

Three steps, run by .github/workflows/comments.yml:

1. fetch: new top-level comments on the channel's videos that the channel has not answered yet, into
   data/<brand>/comments/inbox.json (not committed: it holds viewers' names and words). Spam is held for review
   in YouTube Studio (reversible there); abuse is skipped without a reply.
2. An agent run reads the inbox and brand voice.md and writes data/<brand>/comments/replies.json:
   [{"id": "<comment id>", "reply": "..."} or {"id": "...", "skip": "why"}].
3. post: checks every reply (length, no links, no banned words, not a repeat of a recent reply) and posts the ones
   that pass, within the daily quota budget. data/<brand>/comments/state.json remembers what was handled.

Likes and hearts: the YouTube Data API has no method to like or heart a comment (comments: list, insert, update,
delete, setModerationStatus only). Each run writes data/<brand>/comments/to-heart.md with direct links to the
comments it answered, so hearting them in YouTube Studio is one click each.

Posting needs the youtube.force-ssl scope: make a new YT_REFRESH_TOKEN with `python -m channelkit youtube-auth`.
Quota (10,000 units a day): a list page costs 1, a reply 50, a hold 50. comments.daily_quota caps this agent.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from collections.abc import Callable

from . import config, meta_comments

REPLY_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
COST = {"list": 1, "reply": 50, "hold": 50}
DEFAULTS = {"enabled": True, "max_replies_per_run": 15, "daily_quota": 2000, "max_age_days": 14,
            "hold_spam": True, "max_chars": 220, "platforms": ["youtube", "facebook", "instagram"]}

SPAM = [r"https?://", r"www\.", r"\.(com|net|io|xyz|ly)\b", r"\bsub ?4 ?sub\b", r"\bcheck (out )?my (channel|page)\b",
        r"\bsubscribe to (me|my)\b", r"\bwhats ?app\b", r"\btelegram\b", r"\bcrypto\b", r"\bbitcoin\b", r"\bforex\b",
        r"\binvest(ment|ing)?\b.*\bprofit", r"\bdm me\b", r"\+?\d[\d \-]{8,}\d", r"\bonlyfans\b", r"\bfree (robux|v-?bucks)\b"]
ABUSE = [r"\bkys\b", r"\bkill yourself\b", r"\bretard", r"\bf+a+g+\b", r"\bn+i+g+", r"\bwhore\b", r"\bslut\b",
         r"\bcunt\b", r"\bgo die\b"]
BANNED_IN_REPLY = ["unlock", "game-changer", "dive in", "let's get into it", "in today's video", "smash that like",
                   "mind-blowing", "insane", "you won't believe", "as an ai", "great question", "thanks for watching",
                   "subscribe", "http", "www."]


def settings() -> dict[str, Any]:
    return {**DEFAULTS, **(config.load().get("comments") or {})}


def folder() -> Path:
    d = config.data_dir() / "comments"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_state() -> dict[str, Any]:
    p = folder() / "state.json"
    st = json.loads(p.read_text()) if p.exists() else {}
    st.setdefault("handled", {}); st.setdefault("recent_replies", []); st.setdefault("quota", {})
    return st


def save_state(st: dict[str, Any]) -> None:
    # keep the file small: 2,000 handled ids, 60 recent replies, 7 days of quota
    st["handled"] = dict(list(st["handled"].items())[-2000:])
    st["recent_replies"] = st["recent_replies"][-60:]
    st["quota"] = dict(sorted(st["quota"].items())[-7:])
    (folder() / "state.json").write_text(json.dumps(st, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def classify(text: str) -> str:
    """'abuse', 'spam' or 'ok'. Abuse wins: it is never answered or held, only skipped."""
    t = text.lower()
    if any(re.search(p, t) for p in ABUSE):
        return "abuse"
    if any(re.search(p, t) for p in SPAM):
        return "spam"
    return "ok"


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def stopped() -> bool:
    return config.kill_switch_file().exists() or (config.ROOT / "data" / "KILL_SWITCH").exists()


def quota_left(st: dict[str, Any]) -> int:
    return settings()["daily_quota"] - int(st["quota"].get(_today(), 0))


def _spend(st: dict[str, Any], kind: str, n: int = 1) -> None:
    st["quota"][_today()] = int(st["quota"].get(_today(), 0)) + COST[kind] * n


def comment_url(video_id: str, comment_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}"


def _norm(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']+", s.lower()))


def too_similar(reply: str, recent: list[str], limit: float = 0.7) -> bool:
    a = _norm(reply)
    for r in recent:
        b = _norm(r)
        if a and b and len(a & b) / len(a | b) >= limit:
            return True
    return False


def check_reply(text: str, recent: list[str]) -> str | None:
    """Why a reply must not go out, or None when it may."""
    t = (text or "").strip()
    if not t:
        return "empty"
    if len(t) > settings()["max_chars"]:
        return f"longer than {settings()['max_chars']} characters"
    low = t.lower()
    for w in BANNED_IN_REPLY:
        if w in low:
            return f"uses '{w}'"
    if "@" in t:
        return "mentions someone"
    if "\u2014" in t:
        return "em dash"
    if len(re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", t)) > 1:
        return "more than one emoji"
    if too_similar(t, recent):
        return "too close to a recent reply"
    return None


def candidates(threads: list[dict[str, Any]], own_channel: str, st: dict[str, Any], max_age_days: int,
               now: datetime | None = None) -> list[dict[str, Any]]:
    """Top-level comments from other people, not yet answered by the channel or handled by this agent."""
    now = now or datetime.now(timezone.utc)
    out = []
    for th in threads:
        sn = th.get("snippet", {})
        top = sn.get("topLevelComment", {})
        cid, c = top.get("id"), top.get("snippet", {})
        if not cid or cid in st["handled"]:
            continue
        if (c.get("authorChannelId") or {}).get("value") == own_channel:
            continue
        replies = (th.get("replies") or {}).get("comments", [])
        if any((r.get("snippet", {}).get("authorChannelId") or {}).get("value") == own_channel for r in replies):
            continue
        when = c.get("publishedAt", "")
        try:
            if now - datetime.fromisoformat(when.replace("Z", "+00:00")) > timedelta(days=max_age_days):
                continue
        except ValueError:
            pass
        text = c.get("textOriginal") or c.get("textDisplay") or ""
        out.append({"id": cid, "video_id": sn.get("videoId") or c.get("videoId", ""),
                    "author": c.get("authorDisplayName", ""), "text": text[:1000], "likes": c.get("likeCount", 0),
                    "published": when, "kind": classify(text)})
    return out


def _video_titles(yt: Any, ids: list[str], st: dict[str, Any]) -> dict[str, str]:
    titles: dict[str, str] = {}
    for i in range(0, len(ids), 50):
        res = yt.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()
        _spend(st, "list")
        titles.update({v["id"]: v["snippet"]["title"] for v in res.get("items", [])})
    return titles


def fetch(yt: Any = None, live: bool = False, max_pages: int = 3) -> dict[str, Any]:
    """Write inbox.json with the comments to answer, and hold spam for review."""
    s, st = settings(), load_state()
    own = config.load()["channel"].get("youtube_channel_id", "")
    if not s["enabled"] or stopped():
        return {"skipped": "comments.enabled is false or the kill switch is on", "to_answer": 0}
    errors: list[str] = []
    todo: list[dict[str, Any]] = []
    held: list[str] = []
    skipped: list[str] = []
    if "youtube" in s["platforms"]:
        try:
            todo += _fetch_youtube(yt, s, st, own, live, max_pages, held, skipped)
        except Exception as e:  # noqa: BLE001  one platform's failure must not stop the others
            errors.append(f"youtube: {str(e)[:200]}")
    for p in meta_comments.PLATFORMS:
        if p not in s["platforms"]:
            continue
        if not meta_comments.connected(p):
            errors.append(f"{p}: not connected (FB_PAGE_ACCESS_TOKEN and FB_PAGE_ID or IG_USER_ID)")
            continue
        try:
            todo += _fetch_meta(p, s, st, live, held, skipped)
        except meta_comments.NeedsPermission as e:
            errors.append(str(e)[:240])
        except Exception as e:  # noqa: BLE001
            errors.append(f"{p}: {str(e)[:220]}")
    inbox = {"as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"), "max_chars": s["max_chars"],
             "recent_replies": st["recent_replies"][-20:], "comments": todo}
    (folder() / "inbox.json").write_text(json.dumps(inbox, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if live:
        save_state(st)
    out = {"to_answer": len(todo), "held": len(held), "skipped": len(skipped), "quota_left": quota_left(st)}
    if errors:
        out["errors"] = errors
    return out


def _triage(found: list[dict[str, Any]], st: dict[str, Any], live: bool, hold: Callable[[str], None] | None,
            held: list[str], skipped: list[str]) -> list[dict[str, Any]]:
    """Hide or hold spam (when hold is given), skip abuse; return the comments worth an answer."""
    for c in found:
        if c["kind"] == "spam" and hold is not None:
            if live:
                if hold(c["id"]) is False:   # no quota left to hold it: the next run tries again
                    continue
                st["handled"][c["id"]] = {"action": "held", "at": _today()}
            held.append(c["id"])
        elif c["kind"] != "ok":
            if live:
                st["handled"][c["id"]] = {"action": "skipped", "why": c["kind"], "at": _today()}
            skipped.append(c["id"])
    return [c for c in found if c["kind"] == "ok"]


def _by_interest(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(found, key=lambda c: (-int(c["likes"] or 0), c["published"]))


def _fetch_meta(platform: str, s: dict[str, Any], st: dict[str, Any], live: bool, held: list[str],
                skipped: list[str]) -> list[dict[str, Any]]:
    found = meta_comments.collect(platform, st, s["max_age_days"])
    for c in found:
        c["kind"] = classify(c["text"])
    ok = _triage(found, st, live, meta_comments.hide if s["hold_spam"] else None, held, skipped)
    return _by_interest(ok)[:s["max_replies_per_run"]]


def _fetch_youtube(yt: Any, s: dict[str, Any], st: dict[str, Any], own: str, live: bool, max_pages: int,
                   held: list[str], skipped: list[str]) -> list[dict[str, Any]]:
    if yt is None:
        from .publish import SCOPES, _youtube
        yt = _youtube(SCOPES + [REPLY_SCOPE])   # commentThreads.list and holds need force-ssl, not readonly
    threads, token = [], None
    for _ in range(max_pages):
        if quota_left(st) < COST["list"]:
            break
        res = yt.commentThreads().list(part="snippet,replies", allThreadsRelatedToChannelId=own, maxResults=100,
                                       order="time", textFormat="plainText", pageToken=token).execute()
        _spend(st, "list")
        threads += res.get("items", [])
        token = res.get("nextPageToken")
        if not token:
            break
    found = candidates(threads, own, st, s["max_age_days"])

    def hold(cid: str) -> bool:
        if quota_left(st) < COST["hold"]:
            return False
        yt.comments().setModerationStatus(id=cid, moderationStatus="heldForReview").execute()
        _spend(st, "hold")
        return True

    ok = _triage(found, st, live, hold if s["hold_spam"] else None, held, skipped)
    # the reply budget: what the quota allows after the run's own reads
    room = max(0, min(s["max_replies_per_run"], (quota_left(st) - 5) // COST["reply"]))
    todo = _by_interest(ok)[:room]
    titles = _video_titles(yt, sorted({c["video_id"] for c in todo if c["video_id"]}), st) if todo else {}
    for c in todo:
        c["video_title"] = titles.get(c["video_id"], "")
        c["platform"] = "youtube"
    return todo


def post(yt: Any = None, live: bool = False) -> dict[str, Any]:
    """Post the agent's replies that pass check_reply; record every answered or skipped id."""
    st = load_state()
    if stopped():
        return {"skipped": "kill switch is on"}
    inbox = json.loads((folder() / "inbox.json").read_text()) if (folder() / "inbox.json").exists() else {}
    by_id = {c["id"]: c for c in inbox.get("comments", [])}
    rp = folder() / "replies.json"
    replies = json.loads(rp.read_text()) if rp.exists() else []
    if live and yt is None and any(r.get("reply") and meta_comments.platform_of(str(r.get("id"))) == "youtube"
                                   for r in replies):
        from .publish import SCOPES, _youtube
        yt = _youtube(SCOPES + [REPLY_SCOPE])
    posted, refused, hearts, skipped = [], [], [], []
    for r in replies:
        cid = r.get("id")
        if cid not in by_id or cid in st["handled"]:
            refused.append({"id": cid, "why": "not in this run's inbox"})
            continue
        if r.get("skip") or not r.get("reply"):
            why = str(r.get("skip") or "no reply")[:80]
            skipped.append({"id": cid, "why": why})
            if live:
                st["handled"][cid] = {"action": "skipped", "why": why, "at": _today()}
            continue
        text = r["reply"].strip()
        why = check_reply(text, st["recent_replies"] + [p["reply"] for p in posted])
        if why:
            refused.append({"id": cid, "why": why, "reply": text})
            continue   # left unhandled: the next run's agent can try again
        if meta_comments.platform_of(cid) != "youtube":
            if live:
                try:
                    meta_comments.reply(cid, text)
                except Exception as e:  # noqa: BLE001
                    refused.append({"id": cid, "why": str(e)[:200]})
                    continue
                st["handled"][cid] = {"action": "replied", "at": _today()}
                st["recent_replies"].append(text)
            posted.append({"id": cid, "reply": text})
            continue
        if quota_left(st) < COST["reply"]:
            refused.append({"id": cid, "why": "daily quota budget used"})
            continue   # Facebook and Instagram replies cost no YouTube quota
        if live:
            try:
                yt.comments().insert(part="snippet", body={"snippet": {"parentId": cid, "textOriginal": text}}).execute()
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if "insufficient" in msg.lower() or "invalid_scope" in msg or "SCOPE_INSUFFICIENT" in msg:
                    raise RuntimeError("YouTube refused the reply: the refresh token lacks youtube.force-ssl. Run "
                                       "`python -m channelkit youtube-auth` on your computer and replace the "
                                       "YT_REFRESH_TOKEN secret") from e
                refused.append({"id": cid, "why": msg[:200]})
                continue
            _spend(st, "reply")
            st["handled"][cid] = {"action": "replied", "at": _today()}
            st["recent_replies"].append(text)
        posted.append({"id": cid, "reply": text})
        c = by_id[cid]
        hearts.append(f"- [{c.get('video_title') or c['video_id']}]({comment_url(c['video_id'], cid)})")
    if live:
        save_state(st)
        if hearts:
            f = folder() / "to-heart.md"
            old = f.read_text() if f.exists() else "# Comments to heart in YouTube Studio\n\nThe API cannot like or heart comments; open each link and tap the heart.\n"
            f.write_text(old.rstrip() + f"\n\n## {_today()}\n\n" + "\n".join(hearts) + "\n", encoding="utf-8")
    return {"posted": posted, "refused": refused, "skipped": skipped, "live": live, "quota_left": quota_left(st)}
