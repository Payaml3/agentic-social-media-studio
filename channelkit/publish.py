"""Upload to YouTube through the official Data API, following the channel's publishing mode.

- Shorts: upload once QA passes (auto_after_qa).
- Long-form: the weekly long video uploads once QA passes too (B-05), to the Friday 15:00 UTC slot.
- One at a time (founder 2026-12-17): each Short takes the next London slot at least min_gap_hours from every
  other scheduled or recent video, on the channel and in the repo, and from the Friday long slot.
- Kill switch: if data/<brand>/KILL_SWITCH or data/KILL_SWITCH exists, nothing uploads.
- Every upload is private with a publishAt time and selfDeclaredMadeForKids=false.
- AI label (founder 2026-12-11): any video with AI visuals or an AI voice carries each platform's
  AI flag: YouTube status.containsSyntheticMedia, TikTok post_info.is_aigc, Instagram
  is_ai_generated on the media container. QA fails, and publish refuses, if one is missing.

Dry run is the default. A real upload needs --live AND credentials in the environment:
YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (repository secrets, never committed). With several
brands, prefix them with the brand: MY_BRAND_YT_REFRESH_TOKEN wins over YT_REFRESH_TOKEN.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config, policy
from .video import Video

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"


def _hhmm(s: str) -> tuple[int, int]:
    hh, mm = map(int, s.split(":"))
    return hh, mm


def taken_times(exclude: str = "") -> list[datetime]:
    """Publish times already held by this channel's videos (scheduled or live, both kinds), from the repo."""
    out = []
    for x in policy.all_videos():
        if x.id == exclude or x.stage not in {"scheduled", "live"}:
            continue
        t = policy._publish_time(x)
        if t:
            out.append(t if t.tzinfo else t.replace(tzinfo=timezone.utc))
    return out


def _long_slot_on(day, pub: dict[str, Any]) -> datetime | None:
    """The weekly long video's slot on this day, if this is its weekday (kept clear of Shorts even before the long
    video is uploaded)."""
    weekday = pub.get("long_weekday")
    long_at = (pub.get("slots_utc") or {}).get("long")
    if not weekday or not long_at or day.strftime("%a").lower()[:3] != str(weekday).lower()[:3]:
        return None
    hh, mm = _hhmm(long_at)
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=timezone.utc)


def next_slot(v: Video, after: datetime | None = None, taken: list[datetime] | None = None) -> datetime:
    """The next free publishing slot for this kind of video, respecting the daily cap.

    Shorts (founder 2026-12-17: two Shorts went public together at 13:00; one at a time): the earliest London slot in
    publishing.short_slots_local (short_slots_weekend_local on Saturday and Sunday, when set) that is at least publishing.min_gap_hours from every other scheduled or recent
    video (the repo's publish.json records plus `taken`, the channel's own schedule) and from the weekly long
    video's slot. Long-form keeps its fixed weekday slot."""
    pub = config.load()["publishing"]
    t = after or datetime.now(timezone.utc) + timedelta(hours=1)
    if v.kind == "long":
        weekday = pub.get("long_weekday")
        hh, mm = _hhmm(pub["slots_utc"]["long"])
        for day_offset in range(0, 30):
            day = (t + timedelta(days=day_offset)).date()
            if weekday and day.strftime("%a").lower()[:3] != str(weekday).lower()[:3]:
                continue   # the weekly long video goes out on one weekday (founder 2026-12-17)
            if policy.check_caps(v, datetime.combine(day, datetime.min.time(), timezone.utc))["ok"]:
                cand = datetime(day.year, day.month, day.day, hh, mm, tzinfo=timezone.utc)
                if cand > t:
                    return cand
        raise RuntimeError("no free slot in the next 30 days")

    from zoneinfo import ZoneInfo
    tz = ZoneInfo(pub.get("timezone") or "UTC")
    local = pub.get("short_slots_local")
    weekend = pub.get("short_slots_weekend_local")   # Saturday and Sunday, when set (founder 2026-12-19)
    if local:
        slots = sorted(local)
    else:   # older brand configs: UTC slots, no spacing beyond the slot list
        tz, slots, weekend = ZoneInfo("UTC"), sorted(pub["slots_utc"]["shorts"]), None
    gap = timedelta(hours=float(pub.get("min_gap_hours", 0)))
    busy = taken_times(exclude=getattr(v, "id", "")) + list(taken or [])
    t_local = t.astimezone(tz)
    for day_offset in range(0, 30):
        day = (t_local + timedelta(days=day_offset)).date()
        if not policy.check_caps(v, datetime.combine(day, datetime.min.time(), timezone.utc))["ok"]:
            continue
        long_at = _long_slot_on(day, pub)
        for s in (sorted(weekend) if weekend and day.weekday() >= 5 else slots):
            hh, mm = _hhmm(s)
            cand = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz).astimezone(timezone.utc)
            if cand <= t:
                continue
            near = [b for b in busy + ([long_at] if long_at else []) if abs(b - cand) < gap]
            if not near:
                return cand
    raise RuntimeError("no free slot in the next 30 days")


# Old-style Shorts (founder 2026-12-19): Shorts filmed before the new hook rules carry old_style.json. When a new-rules
# Short is ready, it takes the earliest old-style slot that is still at least SWAP_LEAD away, and the old-style Short
# moves back to the next free slot. A slot is never left empty: with no new Short ready, the old one goes out as planned.
SWAP_LEAD = timedelta(minutes=90)
FORCE_SSL = "https://www.googleapis.com/auth/youtube.force-ssl"


def is_old_style(v: Video) -> bool:
    d = getattr(v, "dir", None)
    return bool(d) and (d / "old_style.json").exists()


def old_style_slot(v: Video, when: datetime, now: datetime | None = None) -> tuple[Video, datetime] | None:
    """(old-style Short, its slot) for the earliest old-style Short scheduled before `when` and at least SWAP_LEAD
    from now, or None. Only a new-rules Short takes a slot."""
    if getattr(v, "kind", "") != "short" or is_old_style(v):
        return None
    now = now or datetime.now(timezone.utc)
    best: tuple[Video, datetime] | None = None
    for x in policy.all_videos():
        if x.id == getattr(v, "id", "") or x.kind != "short" or x.stage != "scheduled" or not is_old_style(x):
            continue
        t = _publish_at(x)
        if t and now + SWAP_LEAD <= t < when and (best is None or t < best[1]):
            best = (x, t)
    return best


def move_youtube(yt, video_id: str, to: datetime) -> None:
    """Change a scheduled (private) video's publishAt. Needs the youtube.force-ssl scope."""
    got = yt.videos().list(part="status", id=video_id).execute().get("items") or []
    if not got:
        raise RuntimeError(f"YouTube video {video_id} not found")
    status = got[0]["status"]
    if status.get("privacyStatus") != "private" or not status.get("publishAt"):
        raise RuntimeError(f"YouTube video {video_id} is not scheduled (privacy {status.get('privacyStatus')})")
    keep = {k: status[k] for k in ("privacyStatus", "license", "embeddable", "publicStatsViewable",
                                    "selfDeclaredMadeForKids", "containsSyntheticMedia") if k in status}
    keep["publishAt"] = to.isoformat().replace("+00:00", "Z")
    yt.videos().update(part="status", body={"id": video_id, "status": keep}).execute()


def move_facebook(fb: dict[str, Any], to: datetime) -> str:
    """Change a scheduled Facebook Reel's time: "moved", or why not."""
    from . import facebook

    token = facebook.credentials()["FB_PAGE_ACCESS_TOKEN"]
    errors = []
    for node in (fb.get("video_id"), fb.get("post_id")):
        if not node:
            continue
        try:
            facebook._post(f"/{node}", token, {"scheduled_publish_time": int(to.timestamp())})
            return "moved"
        except Exception as exc:  # noqa: BLE001 - try the post id next, then report
            errors.append(f"{node}: {exc}")
    return "not moved (" + "; ".join(errors)[:300] + "): move it by hand in Meta Business Suite"


def bump_old_style(old: Video, frm: datetime, to: datetime, yt) -> dict[str, Any]:
    """Move an old-style Short from its slot to a later one on YouTube and Facebook, and record it. Instagram and the
    Stories follow publish.json; TikTok is a draft the founder posts."""
    pub = old.read("publish.json", {}) or {}
    move_youtube(yt, pub["youtube_id"], to)
    pub["publish_at"] = to.isoformat()
    pub.setdefault("bumped_from", []).append(frm.isoformat())
    old.write("publish.json", pub)
    row: dict[str, Any] = {"video": old.id, "from": frm.isoformat(), "to": to.isoformat(), "youtube": "moved"}
    fb = old.read("facebook.json", None)
    if fb and fb.get("video_state") == "SCHEDULED":
        row["facebook"] = move_facebook(fb, to)
        if row["facebook"] == "moved":
            fb["publish_at"] = to.isoformat()
            old.write("facebook.json", fb)
    return row


def channel_schedule(yt, limit: int = 50) -> list[datetime]:
    """Publish times of the channel's newest uploads: publishAt of scheduled (private) ones, publishedAt of public
    ones. So a Short uploaded by another run, or by hand, still keeps the next one away."""
    ids = [vid for vid, _ in channel_uploads(yt, limit=limit)][:limit]
    out: list[datetime] = []
    for i in range(0, len(ids), 50):
        resp = yt.videos().list(part="status,snippet", id=",".join(ids[i:i + 50]), maxResults=50).execute()
        for it in resp.get("items", []):
            st, sn = it.get("status", {}), it.get("snippet", {})
            when = st.get("publishAt") if st.get("privacyStatus") != "public" else sn.get("publishedAt")
            if when:
                out.append(datetime.fromisoformat(when.replace("Z", "+00:00")))
    return out


def _lang() -> str:
    return config.load()["channel"].get("language", "en")


def description(v: Video, pkg: dict[str, Any] | None = None) -> str:
    """The package's description plus any credit lines the film owes (credits.txt in the video folder, e.g. the
    anatomy model's licence line, which must travel with every film that shows it)."""
    pkg = pkg if pkg is not None else (v.read("package.json", {}) or {})
    text = pkg.get("description", "") or ""
    cred = v.dir / "credits.txt"
    lines = [ln.strip() for ln in cred.read_text().splitlines() if ln.strip()] if cred.exists() else []
    lines = [ln for ln in lines if ln not in text]
    text = (text.rstrip() + "\n\n" + "\n".join(lines)).strip() if lines else text
    chs = (v.read("chapters.json", {}) or {}).get("chapters") if getattr(v, "kind", "") == "long" else None
    if chs and "0:00 " not in text:   # YouTube makes chapters from this list (channelkit/longform.py)
        from .longform import description_block
        text = (text.rstrip() + "\n\nChapters\n" + description_block(chs)).strip()
    return text


def build_body(v: Video, publish_at: datetime, ai: bool | None = None) -> dict[str, Any]:
    pkg = v.read("package.json", {}) or {}
    qa = v.read("qa.json", {}) or {}
    if ai is None:
        ai = bool(qa.get("contains_synthetic_media"))
    title = pkg.get("title") or v.title
    if v.kind == "short" and "#shorts" not in title.lower():
        title = f"{title} #Shorts"[:100]
    return {
        "snippet": {"title": title[:100], "description": description(v, pkg)[:5000],
                    "tags": pkg.get("tags", [])[:30], "categoryId": pkg.get("category_id", "28"),
                    "defaultLanguage": _lang(), "defaultAudioLanguage": _lang()},
        "status": {"privacyStatus": "private", "publishAt": publish_at.isoformat().replace("+00:00", "Z"),
                   "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": bool(ai)},
    }


def _first_sentence(text: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", (text or "").strip())
    return (m.group(1) if m else (text or "").strip())


def tiktok_caption(v: Video) -> str:
    """The TikTok caption: the package description when there is one, else built from the film's own files
    (title, the hook's first line, the idea's answer in one sentence, a few hashtags), plus any credit lines."""
    pkg = v.read("package.json", {}) or {}
    if pkg.get("description"):
        return description(v, pkg)[:2200]
    idea = v.read("idea.json", {}) or {}
    script = v.read("script.json", {}) or {}
    title = pkg.get("title") or v.title
    lines = [title]
    body = " ".join(x for x in (_first_sentence(script.get("hook") or idea.get("chosen_hook") or ""),
                                _first_sentence(idea.get("angle") or "")) if x)
    if body:
        lines += ["", body]
    tags = ["#science", "#didyouknow", "#learnontiktok"]
    sub = re.sub(r"[^a-z0-9]", "", (idea.get("subtopic") or "").lower())
    if sub and f"#{sub}" not in tags:
        tags.insert(1, f"#{sub}")
    lines += ["", " ".join(tags)]
    cred = v.dir / "credits.txt"
    if cred.exists() and cred.read_text().strip():
        lines += ["", "\n".join(ln.strip() for ln in cred.read_text().splitlines() if ln.strip())]
    return "\n".join(lines)[:2200]


def tiktok_post_info(v: Video, ai: bool) -> dict[str, Any]:
    """TikTok Content Posting API post_info. is_aigc=true adds 'Creator labeled as AI-generated'."""
    return {"title": tiktok_caption(v), "privacy_level": "SELF_ONLY", "is_aigc": bool(ai)}


SOCIAL_TAGS_MAX = 5


def social_caption(v: Video) -> str:
    """The Instagram and Facebook caption (founder 2026-12-18): the question on one line, the credit lines the film
    owes, then 3 to 5 hashtags. No YouTube description body, links or #Shorts. Hashtags come from the package
    description, topped up from publishing.social_hashtags in the brand config."""
    pkg = v.read("package.json", {}) or {}
    title = " ".join(str(pkg.get("title") or v.title or "").split())
    title = re.sub(r"\s*#shorts\b", "", title, flags=re.I).strip()
    cred = v.dir / "credits.txt"
    credits = [ln.strip() for ln in cred.read_text().splitlines() if ln.strip()] if cred.exists() else []
    tags: list[str] = []
    extra = (config.load().get("publishing", {}) or {}).get("social_hashtags") or []
    for t in re.findall(r"#\w+", str(pkg.get("description") or "")) + [str(x) for x in extra]:
        t = t if t.startswith("#") else "#" + t
        if t.lower() != "#shorts" and t.lower() not in (x.lower() for x in tags):
            tags.append(t)
    parts = [title] + (["\n".join(credits)] if credits else []) + ([" ".join(tags[:SOCIAL_TAGS_MAX])] if tags else [])
    return "\n\n".join(p for p in parts if p)[:2200]


def instagram_container(v: Video, ai: bool, video_url: str = "") -> dict[str, Any]:
    """Instagram Content Publishing API Reels container. is_ai_generated=true applies the 'AI info' label."""
    return {"media_type": "REELS", "video_url": video_url, "caption": social_caption(v),
            "is_ai_generated": bool(ai)}


def facebook_reel(v: Video, ai: bool) -> dict[str, Any]:
    """Facebook Reels Publishing API fields: the Instagram caption, and is_ai_generated (Meta's 'AI info' label)."""
    return {"caption": social_caption(v), "is_ai_generated": bool(ai)}   # the same text as Instagram's caption


def ai_flags(v: Video, ai: bool) -> dict[str, bool]:
    """The AI flag each platform's upload would carry, read from the real request bodies."""
    yt = build_body(v, datetime.now(timezone.utc), ai=ai)["status"]["containsSyntheticMedia"]
    flags = {"youtube": yt, "tiktok": tiktok_post_info(v, ai)["is_aigc"],
             "instagram": instagram_container(v, ai)["is_ai_generated"],
             "facebook": facebook_reel(v, ai)["is_ai_generated"]}
    platforms = (config.load().get("publishing", {}) or {}).get("platforms") or ["youtube"]
    return {p: bool(flags.get(p)) for p in platforms}


def _youtube(scopes: list[str] | None = None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    need = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
    got = {k: config.secret(k) for k in need}
    missing = [k for k, val in got.items() if not val]
    if missing:
        raise RuntimeError(f"missing credentials for brand {config.brand()}: {', '.join(missing)}")
    creds = Credentials(None, refresh_token=got["YT_REFRESH_TOKEN"], client_id=got["YT_CLIENT_ID"],
                        client_secret=got["YT_CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token",
                        scopes=scopes or SCOPES)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def publish(v: Video, live: bool = False) -> dict[str, Any]:
    # Never upload one video twice (founder 2026-12-17: a doubled Short was deleted by hand). publish.json is the
    # first guard; the channel's own uploads list is the second, for a run whose publish.json never reached main.
    done = v.read("publish.json", None)
    if done:
        return {"uploaded": False, "already_uploaded": True, "youtube_id": done.get("youtube_id"),
                "reason": f"already uploaded as {done.get('youtube_id')} (publish.json)"}
    ok, why = policy.publish_decision(v)
    if not ok:
        return {"uploaded": False, "reason": why}
    if v.kind == "long":
        media = v.dir / "render" / "long.mp4"
    else:
        from .mascot_ar import platform_file
        media = platform_file(v, "youtube")   # the "subscribe" end card when there is one
    if not media.exists():
        return {"uploaded": False, "reason": f"missing {media.relative_to(config.ROOT)}"}
    if policy.disclosure_needed(v) and not all(ai_flags(v, True).values()):
        return {"uploaded": False, "reason": "AI label missing on a platform"}
    # publish_now.json: the founder asked for this one at once (public 10 minutes after the upload); the rest
    # keep the slot schedule.
    yt = _youtube() if live else None
    bumped: dict[str, Any] | None = None
    if (v.dir / "publish_now.json").exists():
        when = (datetime.now(timezone.utc) + timedelta(minutes=10)).replace(microsecond=0)
    else:
        on_channel: list[datetime] = []
        if yt is not None:
            try:
                on_channel = channel_schedule(yt)
            except Exception:  # noqa: BLE001 - the repo's publish.json records still space the slots
                on_channel = []
        when = next_slot(v, taken=on_channel)
        swap = old_style_slot(v, when)
        if swap:
            old, at = swap
            later = next_slot(old, after=at, taken=on_channel + [at])
            if not live:
                bumped = {"video": old.id, "from": at.isoformat(), "to": later.isoformat(), "dry_run": True}
                when = at
            else:
                try:
                    bumped = bump_old_style(old, at, later, _youtube(SCOPES + [FORCE_SSL]))
                    when = at   # the old one has moved, so its slot is free for this one
                except Exception as exc:  # noqa: BLE001 - keep both where they were rather than crowd a slot
                    bumped = {"video": old.id, "error": str(exc)[:300], "note": "not moved; this Short keeps its own slot"}
    body = build_body(v, when, ai=policy.disclosure_needed(v))
    if not live:
        return {"uploaded": False, "dry_run": True, "reason": why, "would_publish_at": when.isoformat(), "body": body,
                **({"bumped": bumped} if bumped else {})}
    from . import refilm
    withdrawn = None
    if refilm.is_refilm(v):   # filmed again: the old upload must never go live (founder 2026-12-20)
        withdrawn = refilm.withdraw(v, _youtube(SCOPES + [FORCE_SSL]))
        v.write("replaced.json", {**(v.read("replaced.json", {}) or {}), "withdrawn": withdrawn})
    existing = already_on_youtube(v, yt)
    if existing:
        record = {"youtube_id": existing, "found_on_channel_at": datetime.now(timezone.utc).isoformat(),
                  "note": "found on the channel with the same title; not uploaded again"}
        v.write("publish.json", record)
        return {"uploaded": False, "already_uploaded": True, **record,
                "reason": f"already on the channel as {existing}; not uploaded again"}
    from googleapiclient.http import MediaFileUpload

    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(media), chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    record = {"youtube_id": resp["id"], "publish_at": when.isoformat(), "uploaded_at": datetime.now(timezone.utc).isoformat(),
              "thumbnail": set_thumbnail(v, resp["id"], yt)}
    if record["thumbnail"].startswith("refused"):
        record.update(thumbnail_tried_at=record["uploaded_at"], thumbnail_tries=1)
    v.write("publish.json", record)
    v.move("scheduled", f"uploaded as {resp['id']}, public at {when.isoformat()}")
    return {"uploaded": True, **record, **({"bumped": bumped} if bumped else {}),
            **({"withdrawn": withdrawn} if withdrawn else {})}


def thumbnail_file(v: Video):
    """A Short's topic cover (cover.py, founder 2026-12-15: every cover shows the question); otherwise the
    package's thumbnail."""
    pkg = v.read("package.json", {}) or {}
    thumb = v.dir / pkg.get("thumbnail", "thumbnail.png")
    if (v.dir / "cover.png").exists():   # a Short's topic cover, or a long video's 16:9 thumbnail
        thumb = v.dir / "cover.png"
    return thumb if thumb.exists() else None


def norm_title(title: str) -> str:
    """A title as compared for duplicates: no #shorts, emoji, punctuation or case."""
    t = re.sub(r"#shorts\b", " ", title.lower())
    t = re.sub(r"[^\w\s]|_", " ", t)
    return " ".join(t.split())


def channel_uploads(yt, limit: int = 200) -> list[tuple[str, str]]:
    """(video id, title) of the channel's newest uploads, scheduled and private ones included."""
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    out: list[tuple[str, str]] = []
    token = None
    while len(out) < limit:
        resp = yt.playlistItems().list(part="snippet", playlistId=uploads, maxResults=50,
                                       pageToken=token).execute()
        for it in resp.get("items", []):
            out.append((it["snippet"]["resourceId"]["videoId"], it["snippet"]["title"]))
        token = resp.get("nextPageToken")
        if not token:
            break
    return out


def already_on_youtube(v: Video, yt=None) -> str | None:
    """The id of an upload on the channel with this video's title (package title or the video's own), if any."""
    pkg = v.read("package.json", {}) or {}
    want = {norm_title(t) for t in (pkg.get("title"), v.title) if t}
    want.discard("")
    if not want:
        return None
    from .refilm import replaced_youtube_ids
    skip = replaced_youtube_ids(v)   # the old upload of a Short filmed again (refilm.py) is not a duplicate
    for vid, title in channel_uploads(yt or _youtube()):
        if vid not in skip and norm_title(title) in want:
            return vid
    return None


def find_youtube_id(v: Video, yt=None) -> str | None:
    """The YouTube id of a video uploaded without a publish.json (by hand): the channel's upload with its title."""
    return already_on_youtube(v, yt)


THUMB_SET = "set after processing"   # the record of a cover YouTube took once the video had finished processing
THUMB_RETRY_HOURS = 6                 # "too many thumbnails recently" (429) clears over hours, not minutes
THUMB_MAX_TRIES = 12


def wait_processed(yt, video_id: str, timeout: float = 300, every: float = 15, sleep=None) -> str:
    """Wait until YouTube has processed the upload: a Short's cover set before that may never show (founder
    2026-12-17: Shorts whose thumbnail call succeeded still showed a random frame with one word on the channel)."""
    import time

    sleep = sleep or time.sleep
    waited = 0.0
    status = "unknown"
    while True:
        items = yt.videos().list(part="processingDetails,status", id=video_id).execute().get("items", [])
        if items:
            it = items[0]
            status = (it.get("processingDetails") or {}).get("processingStatus") \
                or ("succeeded" if (it.get("status") or {}).get("uploadStatus") == "processed" else "processing")
            if status in ("succeeded", "failed", "terminated"):
                return status
        if waited >= timeout:
            return status
        sleep(every)
        waited += every


def set_thumbnail(v: Video, video_id: str, yt=None, wait: float = 300, sleep=None) -> str:
    """Set the cover as the YouTube thumbnail, once the video has finished processing. A Short's custom
    thumbnail is open only to some channels (Partner Program, 2026), so for a Short a refusal is recorded and
    never stops the upload; retry_thumbnails() tries again later."""
    thumb = thumbnail_file(v)
    if thumb is None:
        return "none"
    from googleapiclient.http import MediaFileUpload

    yt = yt or _youtube()
    try:
        status = wait_processed(yt, video_id, timeout=wait, sleep=sleep)
        if status != "succeeded":
            return f"pending: video {status}"
        yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumb))).execute()
        return f"{THUMB_SET} ({thumb.name})"
    except Exception as exc:  # noqa: BLE001 - googleapiclient raises HttpError; a Short still publishes
        if v.kind == "long":
            raise
        return f"refused: {str(exc)[:200]}"


def thumbnail_pending(record: dict, now: datetime | None = None) -> bool:
    """True when a published video's cover has not reached YouTube after processing, and a retry is due."""
    if not record.get("youtube_id") or str(record.get("thumbnail", "")).startswith(THUMB_SET):
        return False
    if str(record.get("thumbnail", "")) == "none" or record.get("thumbnail_tries", 0) >= THUMB_MAX_TRIES:
        return False
    last = record.get("thumbnail_tried_at")
    if last and not str(record.get("thumbnail", "")).startswith("pending"):
        now = now or datetime.now(timezone.utc)
        if now - datetime.fromisoformat(last) < timedelta(hours=THUMB_RETRY_HOURS):
            return False
    return True


def retry_thumbnails(videos=None, live: bool = False, yt=None, limit: int = 3) -> list[dict]:
    """Set the cover on uploads whose thumbnail was refused (429), never set, or set before YouTube had processed
    the video. Newest first, a few per run; a 429 stops the run, since every later call would be refused too."""
    from .video import all_videos

    todo = []
    for v in videos if videos is not None else all_videos():
        rec = v.read("publish.json", None) or {}
        if thumbnail_pending(rec) and thumbnail_file(v) is not None:
            todo.append((rec.get("publish_at") or rec.get("uploaded_at") or "", v, rec))
    todo.sort(key=lambda t: t[0], reverse=True)
    out = []
    for _, v, rec in todo[:limit]:
        if not live:
            out.append({"id": getattr(v, "id", ""), "youtube_id": rec["youtube_id"], "would_set": True})
            continue
        yt = yt or _youtube()
        res = set_thumbnail(v, rec["youtube_id"], yt, wait=0)
        rec.update(thumbnail=res, thumbnail_tried_at=datetime.now(timezone.utc).isoformat(),
                   thumbnail_tries=rec.get("thumbnail_tries", 0) + 1)
        v.write("publish.json", rec)
        out.append({"id": getattr(v, "id", ""), "youtube_id": rec["youtube_id"], "thumbnail": res})
        if "429" in res or "uploadRateLimitExceeded" in res:
            break
    return out


def tiktok_publish(v: Video, live: bool = False, privacy: str = "SELF_ONLY", draft: bool = False) -> dict[str, Any]:
    """Send the video's Short to TikTok under the same publish rules as YouTube: Direct Post, or with
    draft=True a draft in the creator's TikTok inbox (caption and AI label are then set in the app)."""
    ok, why = policy.publish_decision(v)
    if not ok:
        return {"uploaded": False, "reason": why}
    if v.kind != "short":
        return {"uploaded": False, "reason": "TikTok gets Shorts only"}
    # The TikTok cut (its own end card) when the pipeline made one, else the plain Short.
    media = v.dir / "render" / "short-tiktok.mp4"
    if not media.exists():
        media = v.dir / "render" / "short.mp4"
    if not media.exists():
        return {"uploaded": False, "reason": f"missing {media.relative_to(config.ROOT)}"}
    ai = policy.disclosure_needed(v)
    info = tiktok_post_info(v, ai)
    if ai and not info["is_aigc"]:
        return {"uploaded": False, "reason": "AI label missing on TikTok"}
    if not live:
        return {"uploaded": False, "dry_run": True, "reason": why, "mode": "draft" if draft else "direct",
                "privacy": privacy, "post_info": info}
    from . import tiktok

    if draft:
        res = tiktok.draft(media)
        if res["status"] != "SEND_TO_USER_INBOX":
            return {"uploaded": False, "reason": f"TikTok {res['status']}: {res['fail_reason']}", **res}
        v.write("tiktok.json", {"publish_id": res["publish_id"], "mode": "draft", "caption": info["title"],
                                "ai_label_needed": ai, "uploaded_at": datetime.now(timezone.utc).isoformat()})
        return {"uploaded": True, "caption": info["title"], "ai_label_needed": ai, **res}
    res = tiktok.post(media, info["title"], ai=ai, privacy=privacy)
    if res["status"] != "PUBLISH_COMPLETE":
        return {"uploaded": False, "reason": f"TikTok {res['status']}: {res['fail_reason']}", **res}
    # tiktok.json, not publish.json: publish.json marks the YouTube upload as done.
    v.write("tiktok.json", {"publish_id": res["publish_id"], "privacy": privacy, "is_aigc": ai,
                            "uploaded_at": datetime.now(timezone.utc).isoformat()})
    return {"uploaded": True, **res}


def facebook_media(v: Video):
    """The Instagram cut (FOLLOW end card, cover frame) for Facebook; else the TikTok cut, else the plain Short."""
    for name in ("short-instagram.mp4", "short-tiktok.mp4", "short.mp4"):
        if (v.dir / "render" / name).exists():
            return v.dir / "render" / name
    return None


def already_on_facebook(caption: str, reels: list[tuple[str, str]]) -> str | None:
    """The id of a Reel on the Page whose caption opens like this one (the second guard, after facebook.json)."""
    want = norm_title(caption)[:120]
    first = norm_title((caption.strip().splitlines() or [""])[0])
    if not want:
        return None
    for vid, desc in reels:
        got = norm_title(desc)
        if got[:120] == want or (len(first) >= 12 and first in got):
            return vid
    return None


def facebook_publish(v: Video, live: bool = False) -> dict[str, Any]:
    """Post the video's Short to the brand's Facebook Page as a Reel, under the same rules as YouTube.

    It follows YouTube: it waits for publish.json and goes public at the same slot (publish_at), so the spacing
    scheduler holds on Facebook too. facebook.json, then the Page's own reels, stop a second upload."""
    from . import facebook

    done = v.read("facebook.json", None)
    if done:
        return {"uploaded": False, "already_uploaded": True,
                "reason": f"already on Facebook as {done.get('video_id')}" if done.get("video_id") else f"skipped: {done.get('skipped')}"}
    ok, why = policy.publish_decision(v)
    if not ok:
        return {"uploaded": False, "reason": why}
    if v.kind != "short":
        return {"uploaded": False, "reason": "Facebook gets Shorts only (Reels are 3 to 90 seconds)"}
    yt = v.read("publish.json", None)
    if not yt:
        return {"uploaded": False, "reason": "waiting for the YouTube upload, whose slot Facebook follows"}
    media = facebook_media(v)
    if media is None:
        return {"uploaded": False, "reason": "missing the Instagram cut (render/short-instagram.mp4)"}
    ai = policy.disclosure_needed(v)
    reel = facebook_reel(v, ai)
    if ai and not reel["is_ai_generated"]:
        return {"uploaded": False, "reason": "AI label missing on Facebook"}
    at = yt.get("publish_at")
    publish_at = datetime.fromisoformat(at) if at else None
    if publish_at and publish_at.tzinfo is None:
        publish_at = publish_at.replace(tzinfo=timezone.utc)
    params = facebook.finish_params(reel["caption"], ai, publish_at)
    if not live:
        return {"uploaded": False, "dry_run": True, "reason": why, "media": media.name, **params}
    if not facebook.connected():
        return {"uploaded": False, "not_connected": True, "reason": "Facebook is not connected (FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN)"}
    c = facebook.credentials()
    try:
        existing = already_on_facebook(reel["caption"], facebook.page_reels(c["FB_PAGE_ACCESS_TOKEN"], c["FB_PAGE_ID"]))
    except facebook.FacebookError:
        existing = None   # facebook.json is still the first guard
    if existing:
        record = {"video_id": existing, "found_on_page_at": datetime.now(timezone.utc).isoformat(),
                  "note": "found on the Page with the same caption; not uploaded again"}
        v.write("facebook.json", record)
        return {"uploaded": False, "already_uploaded": True, **record}
    try:
        cover = v.dir / "cover.png"
        res = facebook.post(media, reel["caption"], ai=ai, publish_at=publish_at,
                            cover=cover if cover.exists() else None)
    except facebook.FacebookError as exc:
        if facebook.spec_refusal(str(exc)):
            # The film itself breaks a Reels rule (over 90 seconds, say): retrying cannot help, so record the refusal.
            v.write("facebook.json", {"skipped": str(exc)[:300], "at": datetime.now(timezone.utc).isoformat()})
            return {"uploaded": False, "skipped": True, "reason": f"Facebook refused the film: {exc}"}
        return {"uploaded": False, "reason": f"Facebook: {exc}"}
    # facebook.json, not publish.json: publish.json marks the YouTube upload.
    v.write("facebook.json", {**res, "caption": reel["caption"], "uploaded_at": datetime.now(timezone.utc).isoformat()})
    return {"uploaded": True, **res}


# Backfill (founder 2026-12-18): every Short already on YouTube goes to the Facebook Page too, one per run, spaced out.
# Their films left the publish inbox after upload, but git still holds them: the TikTok cut (the same film as the
# Instagram cut) where there is one, else the YouTube cut.
HISTORY_CUTS = ("publish/facebook/{b}/{i}.mp4", "publish/tiktok/{b}/{i}.mp4", "publish/inbox/{b}/{i}.mp4")


def facebook_backlog(fresh: bool = False, now: datetime | None = None) -> list[Video]:
    """Shorts with a YouTube upload (publish.json) and no facebook.json, oldest YouTube slot first.

    fresh (founder 2026-12-18: new Shorts go live on every platform together): those whose slot is still ahead or
    came in the last IG_FRESH_H hours, so they are scheduled for, or posted right after, the YouTube slot.
    Otherwise the older backlog, which goes out a few a day in between."""
    from datetime import timedelta
    from .video import all_videos

    now = now or datetime.now(timezone.utc)
    edge = now - timedelta(hours=IG_FRESH_H)
    out = []
    for v in all_videos():
        if v.kind != "short" or not v.read("publish.json", None) or v.read("facebook.json", None):
            continue
        at = _publish_at(v) or edge - timedelta(seconds=1)
        if (at > edge) == fresh:
            out.append(v)
    return sorted(out, key=lambda v: str((v.read("publish.json", {}) or {}).get("publish_at") or ""))


def film_from_history(v: Video, run=None) -> Any:
    """Restore the film of a video that left the publish inbox, from the commit that added it, as
    render/short-instagram.mp4. None when git has no copy."""
    import subprocess

    run = run or subprocess.run
    for pattern in HISTORY_CUTS:
        rel = pattern.format(b=config.brand(), i=v.id)
        sha = run(["git", "log", "--all", "--diff-filter=A", "--format=%H", "-n", "1", "--", rel],
                  cwd=config.ROOT, capture_output=True, text=True).stdout.strip()
        if not sha:
            continue
        out = v.dir / "render" / "short-instagram.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        blob = run(["git", "show", f"{sha}:{rel}"], cwd=config.ROOT, capture_output=True).stdout
        if blob:
            out.write_bytes(blob)
            return out
    return None


def facebook_backfill(live: bool = False, limit: int = 1, restore=film_from_history, fresh: bool = False,
                      now: datetime | None = None) -> list[dict[str, Any]]:
    """Post up to `limit` Shorts from the backlog, or (fresh) every new Short: one whose YouTube slot is still ahead
    is scheduled for that slot, one whose slot just came publishes now. A video git has no film for is reported
    and passed over."""
    results = []
    for v in facebook_backlog(fresh=fresh, now=now):
        if not fresh and len([r for r in results if r.get("uploaded") or r.get("dry_run")]) >= limit:
            break
        media = facebook_media(v) or restore(v)
        if media is None:
            results.append({"video": v.id, "uploaded": False, "reason": "no copy of the film in git"})
            continue
        res = facebook_publish(v, live=live)
        results.append({"video": v.id, **res})
        if res.get("not_connected"):
            break
    return results


# Instagram (founder 2026-12-18): every Short goes out as a Reel at its YouTube slot. The API has no scheduling, so
# the instagram workflow runs just after each London slot hour and posts the Shorts whose slot has come
# (instagram_due). Shorts that went public before Instagram was connected are the backlog (instagram_backfill),
# which skips any Reel already on the account, including the ones the founder posted by hand.
IG_FRESH_H = 12   # a slot this recent is posted by the slot run; older ones belong to the backfill


def _publish_at(v: Video) -> datetime | None:
    at = (v.read("publish.json", {}) or {}).get("publish_at")
    if not at:
        return None
    t = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def already_on_instagram(v: Video, caption: str, media: list[tuple[str, str, str]]) -> tuple[str, str] | None:
    """(media id, permalink) of a post on the account that is this Short: the same caption opening, or a caption
    that carries the Short's title (a hand-written caption usually does)."""
    want = norm_title(caption)[:120]
    pkg = v.read("package.json", {}) or {}
    title = norm_title(pkg.get("title") or v.title or "")
    for mid, cap, link in media:
        got = norm_title(cap)
        if (want and got[:120] == want) or (len(title) >= 12 and title in got):
            return mid, link
    return None


def instagram_skip_list() -> set[str]:
    """Video ids the founder said are already on Instagram (publishing.instagram_skip in the brand config)."""
    return set((config.load().get("publishing", {}) or {}).get("instagram_skip") or [])


def instagram_publish(v: Video, live: bool = False, now: datetime | None = None) -> dict[str, Any]:
    """Post the video's Short to Instagram as a Reel once its YouTube slot has come, under the same rules as
    YouTube. instagram.json, the skip list, then the account's own posts stop a second upload."""
    from . import instagram

    now = now or datetime.now(timezone.utc)
    done = v.read("instagram.json", None)
    if done:
        return {"uploaded": False, "already_uploaded": True,
                "reason": f"already on Instagram as {done.get('media_id')}" if done.get("media_id") else f"skipped: {done.get('skipped')}"}
    if v.id in instagram_skip_list():
        if live:
            v.write("instagram.json", {"skipped": "posted by hand (publishing.instagram_skip)", "at": now.isoformat()})
        return {"uploaded": False, "already_uploaded": True, "reason": "posted by hand (skip list)"}
    ok, why = policy.publish_decision(v)
    if not ok:
        return {"uploaded": False, "reason": why}
    if v.kind != "short":
        return {"uploaded": False, "reason": "Instagram gets Shorts only"}
    if not v.read("publish.json", None):
        return {"uploaded": False, "reason": "waiting for the YouTube upload, whose slot Instagram follows"}
    at = _publish_at(v)
    if at and at > now:
        return {"uploaded": False, "waiting": True, "reason": f"waiting for the slot ({at.isoformat()})"}
    media = facebook_media(v)
    if media is None:
        return {"uploaded": False, "reason": "missing the Instagram cut (render/short-instagram.mp4)"}
    ai = policy.disclosure_needed(v)
    box = instagram_container(v, ai)
    if ai and not box["is_ai_generated"]:
        return {"uploaded": False, "reason": "AI label missing on Instagram"}
    connected = instagram.connected()
    existing = None
    if connected:
        try:
            c = instagram.credentials()
            existing = already_on_instagram(v, box["caption"], instagram.recent_media(c[instagram.TOKEN], c["IG_USER_ID"]))
        except instagram.FacebookError as exc:
            if live:
                return {"uploaded": False, "reason": f"Instagram: {exc}"}
    if existing:
        record = {"media_id": existing[0], "permalink": existing[1], "found_on_account_at": now.isoformat(),
                  "note": "already on the account (same caption or title); not uploaded again"}
        if live:
            v.write("instagram.json", record)
        return {"uploaded": False, "already_uploaded": True, **record}
    if not live:
        return {"uploaded": False, "dry_run": True, "reason": why, "media": media.name,
                "caption": box["caption"], "is_ai_generated": box["is_ai_generated"]}
    if not connected:
        return {"uploaded": False, "not_connected": True,
                "reason": "Instagram is not connected (FB_PAGE_ACCESS_TOKEN with the Instagram permissions)"}
    try:
        res = instagram.post(media, box["caption"], ai=ai)
    except instagram.FacebookError as exc:
        return {"uploaded": False, "reason": f"Instagram: {exc}"}
    # instagram.json, not publish.json: publish.json marks the YouTube upload.
    v.write("instagram.json", {**res, "caption": box["caption"], "uploaded_at": now.isoformat()})
    return {"uploaded": True, **res}


def instagram_queue(now: datetime, fresh: bool) -> list[Video]:
    """Shorts on YouTube with no instagram.json whose slot has come: the last IG_FRESH_H hours (fresh) or older
    (the backlog), oldest slot first."""
    from datetime import timedelta
    from .video import all_videos

    edge = now - timedelta(hours=IG_FRESH_H)
    out = []
    for v in all_videos():
        if v.kind != "short" or not v.read("publish.json", None) or v.read("instagram.json", None):
            continue
        at = _publish_at(v) or edge - timedelta(seconds=1)
        if at <= now and (at > edge) == fresh:
            out.append(v)
    return sorted(out, key=lambda v: _publish_at(v) or now)


def instagram_run(live: bool = False, backfill: bool = False, limit: int = 1, now: datetime | None = None,
                  restore=film_from_history) -> list[dict[str, Any]]:
    """The slot run posts every Short whose slot has just come; the backfill posts up to `limit` older ones."""
    now = now or datetime.now(timezone.utc)
    results: list[dict[str, Any]] = []
    for v in instagram_queue(now, fresh=not backfill):
        if backfill and len([r for r in results if r.get("uploaded") or r.get("dry_run")]) >= limit:
            break
        if facebook_media(v) is None and restore(v) is None:
            results.append({"video": v.id, "uploaded": False, "reason": "no copy of the film in git"})
            continue
        res = instagram_publish(v, live=live, now=now)
        results.append({"video": v.id, **res})
        if res.get("not_connected"):
            break
    return results
