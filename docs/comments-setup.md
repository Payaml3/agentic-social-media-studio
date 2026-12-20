# Comment replies on Facebook and Instagram: one-time setup

The comment agent (`.github/workflows/comments.yml`) answers new comments in the mascot's voice on YouTube, and also on
the Facebook Page's Reels and the Instagram account's posts (`channelkit/meta_comments.py`). Facebook and
Instagram reuse the publishers' Page token (`FB_PAGE_ACCESS_TOKEN`). Until that token has the comment permissions,
those two are skipped and each run's summary names the missing permission. YouTube keeps working either way.

## Steps (the founder, once)

1. **Permissions in the Meta app.** developers.facebook.com/apps > the app > Use cases: in the Pages use case add
   `pages_manage_engagement` and `pages_read_user_content`; in the Instagram use case add
   `instagram_manage_comments`. No app review: standard access covers a Page and account the app's admin owns.
2. **A new Page token**, as in `docs/facebook-setup.md` step 3, ticking everything the publishers already use
   (`pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`,
   `instagram_content_publish`) plus the three above. Extend it, then take the Page token from `GET me/accounts`.
3. **GitHub secret:** replace `FB_PAGE_ACCESS_TOKEN` with the new token. Publishing keeps working with it.
4. Run the `comments` workflow once by hand (Actions > comments > Run workflow) and read its summary.

## What it does

- Reads the newest 15 Reels or posts each run, 4 runs a day, and answers at most `comments.max_replies_per_run`
  comments per platform, newer than `comments.max_age_days`, that the Page or account has not answered yet.
- Spam is hidden (reversible in Meta Business Suite), abuse is skipped, replies pass the same checks as YouTube's.
- Facebook replies come from the Page, and the Page also likes the comment it answered. Instagram's API cannot
  like comments.
- Stop it: remove a platform from `comments.platforms` in the brand config, or use the kill switch.

## TikTok

TikTok's public API for our app (Login Kit, Content Posting, Display) has no way to read or answer comments.
That needs a TikTok Business account and a separate TikTok API for Business app that TikTok reviews.
