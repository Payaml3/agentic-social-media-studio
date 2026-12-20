# Instagram Reels: one-time setup

Every Short that passes QA goes to the brand's Instagram account as a Reel (`channelkit/instagram.py`,
`.github/workflows/instagram.yml`), at the same time as the YouTube Short. It uses the Instagram cut and caption
and carries Meta's AI label (`is_ai_generated`). It reuses the Facebook setup (`docs/facebook-setup.md`): the same
Meta app and the same Page token, once that token also has the Instagram permissions. Until then nothing is sent.

## Steps (the founder, once)

1. **A professional account.** In the Instagram app: Settings > Account type and tools > Switch to professional
   account (Creator or Business).
2. **Link it to the Facebook Page.** On Facebook, switch into the Page, then Settings > Linked accounts >
   Instagram > Connect account (or Meta Business Suite > Settings > Instagram accounts).
3. **Instagram permissions in the Meta app.** developers.facebook.com/apps > your app > Use cases > Add use case
   "Manage messaging and content on Instagram", setup "API setup with Facebook login". Make sure
   `instagram_basic` and `instagram_content_publish` are listed.
4. **A new Page token**, as in the Facebook setup step 3, ticking `pages_show_list`, `pages_read_engagement`,
   `pages_manage_posts`, `instagram_basic`, `instagram_content_publish` (and `business_management` if offered),
   and allowing both the Page and the Instagram account. Extend it, then take the Page token from `GET me/accounts`.
   Check: `GET <page id>?fields=instagram_business_account` returns an id.
5. **GitHub secret:** replace `FB_PAGE_ACCESS_TOKEN` with the new Page token. Facebook keeps working with it.
   `IG_USER_ID` is optional: without it the account linked to the Page is used.

## Rules it keeps

- Waits for the YouTube upload (`publish.json`) and posts when its slot comes: the workflow runs a few minutes
  past every hour from 12:00 to 21:00 UTC, because Instagram's API cannot schedule.
- Never twice: `instagram.json`, then `publishing.instagram_skip`, then the account's own posts (same caption
  opening, or a caption that carries the Short's title) stop a second upload.
- Backfill: Shorts that went public before Instagram was connected go one per run at 07:30, 10:30 and 23:30 UTC,
  oldest first, skipping the ones already on the account. Scheduled backfill runs are dry runs until
  `publishing.instagram_backfill` is true, so the list of hand-posted Reels is checked first.
  To send more at once: Actions > instagram > Run workflow, tick backfill, with a higher "max".
- Failures are not recorded and retry on the next run.
