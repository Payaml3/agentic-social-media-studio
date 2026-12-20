"""Email the founder a copy of each video the publish workflow just uploaded.

Usage: python tools/mail_published.py queue.txt
       python tools/mail_published.py --tiktok tiktok-queue.txt

With --tiktok, a video is mailed when it has a TikTok draft (tiktok.json, mode draft): TikTok's inbox upload
cannot carry a caption, so the mail holds the caption to paste in the TikTok app and the AI-label reminder.

queue.txt has one "<brand> <video-id>" per line. A video is mailed only when it has publish.json (it
really uploaded). The mail has the title, the YouTube link and the publish time, and the video itself
attached when it is 20 MB or less (Gmail's limit is 25 MB).

Settings come from the environment (GitHub Secrets, added by the founder; nothing personal is in the repo):
  MAIL_USERNAME      the Gmail address that sends the mail
  MAIL_APP_PASSWORD  a Google app password for that address
  MAIL_TO            where the copy goes (defaults to MAIL_USERNAME)
Without them the script says so and exits 0, so publishing never fails because of the copy.
"""
from __future__ import annotations

import json
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path

ATTACH_LIMIT = 20 * 1024 * 1024


def build(brand: str, vid: str, root: Path = Path(".")) -> EmailMessage | None:
    folder = root / "videos" / brand / vid
    pub = folder / "publish.json"
    if not pub.is_file():
        return None
    meta = json.loads((folder / "video.json").read_text())
    published = json.loads(pub.read_text())
    url = f"https://youtu.be/{published['youtube_id']}"
    msg = EmailMessage()
    msg["Subject"] = f"Published: {meta.get('title', vid)}"
    lines = [
        f"{meta.get('title', vid)}",
        "",
        f"YouTube: {url}",
        f"Goes public: {published.get('publish_at') or 'now'}",
        f"Brand: {brand}",
        f"Video id: {vid}",
    ]
    render = folder / "render" / f"{meta.get('kind', 'short')}.mp4"
    attach = render.is_file() and render.stat().st_size <= ATTACH_LIMIT
    if attach:
        lines += ["", "The video is attached."]
    elif render.is_file():
        lines += ["", "The video is too big to attach; watch it on YouTube."]
    msg.set_content("\n".join(lines) + "\n")
    if attach:
        msg.add_attachment(render.read_bytes(), maintype="video", subtype="mp4", filename=f"{vid}.mp4")
    return msg


def build_tiktok(brand: str, vid: str, root: Path = Path(".")) -> EmailMessage | None:
    folder = root / "videos" / brand / vid
    tt = folder / "tiktok.json"
    if not tt.is_file():
        return None
    draft = json.loads(tt.read_text())
    if draft.get("mode") != "draft":
        return None
    meta = json.loads((folder / "video.json").read_text())
    msg = EmailMessage()
    msg["Subject"] = f"TikTok draft ready: {meta.get('title', vid)}"
    lines = [
        "A new draft is in your TikTok inbox (Profile > Drafts, or Inbox > System notifications).",
        "TikTok does not let apps add the caption to a draft, so paste this one before you tap Post:",
        "",
        "----- caption -----",
        draft.get("caption", meta.get("title", vid)),
        "-------------------",
    ]
    if draft.get("ai_label_needed", True):
        lines += ["", 'Then open "More options" and turn on "AI-generated content" (the voice is AI).']
    lines += ["", f"Video id: {vid}"]
    msg.set_content("\n".join(lines) + "\n")
    return msg


def main(argv: list[str]) -> int:
    user = os.environ.get("MAIL_USERNAME", "").strip()
    password = os.environ.get("MAIL_APP_PASSWORD", "").strip()
    to = os.environ.get("MAIL_TO", "").strip() or user
    if not (user and password):
        print("No mail settings (MAIL_USERNAME, MAIL_APP_PASSWORD); no copy sent.")
        return 0
    tiktok = "--tiktok" in argv
    argv = [a for a in argv if a != "--tiktok"]
    make = build_tiktok if tiktok else build
    queue = Path(argv[1]) if len(argv) > 1 else Path("queue.txt")
    messages = []
    for line in queue.read_text().splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        msg = make(*parts)
        if msg is not None:
            msg["From"] = user
            msg["To"] = to
            messages.append(msg)
    if not messages:
        print("Nothing was uploaded; no copy sent.")
        return 0
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
            smtp.login(user, password)
            for msg in messages:
                smtp.send_message(msg)
                print(f"Sent a copy: {msg['Subject']}")
    except (smtplib.SMTPException, OSError) as err:
        print(f"::warning::The copy email failed: {err}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
