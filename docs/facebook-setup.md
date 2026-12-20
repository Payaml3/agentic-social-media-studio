# Facebook Reels: one-time setup

Every Short that passes QA goes to the brand's Facebook Page as a Reel (`channelkit/facebook.py`, the
"Post Facebook Reels" step in `publish.yml`). It uses the Instagram cut and caption, carries Meta's AI label
(`is_ai_generated`), and goes public at the same time as the YouTube Short. Until the two secrets below exist,
nothing is sent and no Facebook file is committed.

## Steps (the founder, once)

1. **A Facebook Page.** facebook.com/pages/create, or use an existing Page. You must be an admin
   (Full control). Copy the Page ID from the Page's About > Page transparency, or from the Page URL.
2. **A Meta app.** developers.facebook.com/apps > Create app > use case "Manage everything on your Page"
   (type Business). No app review is needed while you, an app admin, post to your own Page.
3. **A Page access token that does not expire.**
   1. developers.facebook.com/tools/explorer: choose your app, "Get User Access Token", tick
      `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, and allow your Page.
   2. developers.facebook.com/tools/debug/accesstoken: paste the token, "Extend Access Token"
      (a long-lived user token).
   3. Back in the Explorer, with the long-lived token, run `GET me/accounts`. The `access_token` next to your Page
      is a Page token that does not expire. Check it in the debugger: "Expires: Never".
4. **GitHub secrets** (repo Settings > Secrets and variables > Actions > New repository secret):
   - `FB_PAGE_ID`: the Page ID
   - `FB_PAGE_ACCESS_TOKEN`: the Page token from step 3

The next film that passes QA then goes to Facebook too. The Shorts already on YouTube follow through
`facebook-backfill.yml`: one per run at 10:00, 16:00 and 22:00 UTC, oldest first, in between the new Shorts, until the backlog is empty. New Shorts always go live with YouTube: the instagram workflow schedules or posts them (`facebook-backfill --fresh`) even when the publish run had no Facebook cut.
To send more at once: Actions > facebook-backfill > Run workflow, with a higher "max".

## Rules it keeps

- Waits for the YouTube upload (`publish.json`) and schedules the Reel for the same slot, so the one-at-a-time
  spacing holds; a slot under 15 minutes away publishes at once.
- Never twice: `facebook.json`, then the Page's own reels (same caption), stop a second upload.
- A film Facebook cannot take (Reels are 3 to 90 seconds, 9:16) is recorded in `facebook.json` as skipped and
  not retried. Other failures retry on the next publish run.
- Meta allows 30 API Reels per Page per 24 hours; the channel posts far fewer.
