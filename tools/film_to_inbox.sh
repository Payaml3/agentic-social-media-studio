#!/usr/bin/env bash
# Hand a finished film to the publish inbox: commit the video's renders, narration and qa.json to main, plus
# publish/inbox/<brand>/<id>.mp4 (and the TikTok and Facebook cuts). The publish workflow then uploads it.
# Run from a checkout of the latest main, with python (pyyaml, pillow), ffmpeg and gh on PATH.
#
#   tools/film_to_inbox.sh <film folder>
#
# <film folder> holds film.json ({"video", "brand"}) and videos/<brand>/<id>/..., as explainer3d's
# "Collect the film" step leaves it on the Mac (~/e3d-work/films/<id>--<run>). Nothing is committed unless
# its qa.json passed. Prints next=yes (a Short went to the inbox or review), next=long (the long video went
# to its release) or next=no to $GITHUB_OUTPUT when set, else to stdout.
set -euo pipefail
f="${1:?film folder}"
out="${GITHUB_OUTPUT:-/dev/stdout}"
v=$(python3 -c "import json,re,sys;d=json.load(open(sys.argv[1]));v,b=d['video'],d['brand'];assert re.fullmatch(r'[a-z0-9-]+',v) and re.fullmatch(r'[a-z0-9-]+',b);print(b+'/'+v)" "$f/film.json")
brand=${v%%/*}; id=${v#*/}; src="$f/videos/$v"
python3 -c "import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get('passed') else 1)" "$src/qa.json" \
  || { echo "QA did not pass: not sent to the inbox"; echo "next=no" >> "$out"; exit 0; }
git config user.name "github-actions[bot]"; git config user.email "41898+github-actions[bot]@users.noreply.github.com"

# Push to main, catching up first if main moved while we committed (the agents commit often).
push_main() {
  for i in 1 2 3 4; do
    git push origin HEAD:main && return 0
    sleep $((i * 5)); git pull --rebase -q origin main
  done
  echo "::error::could not push the film to main"; return 1
}

kind=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['kind'])" "videos/$v/video.json")
if [ "$kind" = long ]; then
  # The weekly long video (B-05) is too big for git (GitHub refuses files over 100 MB): its film goes up
  # as a release asset, only its records are committed, and publish.yml uploads it from the release.
  test -f "$src/render/long.mp4" || { echo "no long render"; exit 1; }
  tag="long-$id"
  gh release view "$tag" >/dev/null 2>&1 || gh release create "$tag" --title "Long video: $id" \
    --notes "The weekly long video's film, for publish.yml. Not a software release." --prerelease --target main
  gh release upload "$tag" "$src/render/long.mp4" --clobber
  mkdir -p "videos/$v"
  rsync -a --exclude='*.mp4' --exclude='*.mp3' --exclude='*.wav' "$src/" "videos/$v/"
  git add "videos/$v"
  git commit -m "Long video from the Mac: $id (3D, chapters joined, QA passed); film in release $tag"
  push_main
  gh workflow run publish.yml --repo "$GITHUB_REPOSITORY" --ref main -f video="$id" -f brand="$brand" \
    -f release="$tag" -f asset=long.mp4 -f live=true
  echo "next=long" >> "$out"
  exit 0
fi

test -f "$src/render/short-youtube.mp4" || { echo "no YouTube render"; exit 1; }
mkdir -p "videos/$v/render"
cp -R "$src/." "videos/$v/"
# No title burned into the film (founder 2026-12-16). TikTok and Instagram take frame 0 as the cover,
# so their cuts get cover.png on the first 2 frames (too short to see while watching).
python -m channelkit --brand "$brand" cover "$id" --png-only --cover-frame || echo "::warning::no topic cover for $id"
src="$PWD/videos/$v"
# hold.json: the founder wants to watch this one first. It goes to publish/review/, not the inbox;
# moving it into the inbox and removing hold.json is the founder's go.
if [ -f "videos/$v/hold.json" ]; then
  mkdir -p "publish/review/$brand"
  cp "$src/render/short-youtube.mp4" "publish/review/$brand/$id.mp4"
  [ -f "$src/render/short-tiktok.mp4" ] && cp "$src/render/short-tiktok.mp4" "publish/review/$brand/$id-tiktok.mp4"
  git add "videos/$v" "publish/review/$brand"
  git commit -m "Film from the Mac: $id (3D, QA passed) held for the founder's review"
  push_main
  echo "next=yes" >> "$out"
  exit 0
fi
mkdir -p "publish/inbox/$brand"
cp "$src/render/short-youtube.mp4" "publish/inbox/$brand/$id.mp4"
git add "videos/$v" "publish/inbox/$brand/$id.mp4"
# TikTok gets its own cut (FOLLOW end card); the publish workflow sends it as a TikTok draft.
if [ -f "$src/render/short-tiktok.mp4" ]; then
  mkdir -p "publish/tiktok/$brand"; cp "$src/render/short-tiktok.mp4" "publish/tiktok/$brand/$id.mp4"
  git add "publish/tiktok/$brand/$id.mp4"
fi
# Facebook gets the Instagram cut (FOLLOW end card, cover frame) as a Reel, only once the Page is connected
# (FB_ON=true), so no film waits in git for a Page that does not exist yet.
if [ "${FB_ON:-false}" = "true" ]; then
  fbcut="$src/render/short-instagram.mp4"; [ -f "$fbcut" ] || fbcut="$src/render/short-tiktok.mp4"
  if [ -f "$fbcut" ]; then
    mkdir -p "publish/facebook/$brand"; cp "$fbcut" "publish/facebook/$brand/$id.mp4"
    git add "publish/facebook/$brand/$id.mp4"
  fi
fi
git commit -m "Film from the Mac: $id (3D, cloned voice, QA passed) to the publish inbox"
push_main
echo "next=yes" >> "$out"
