# Instagram forecast automation

The public site workflow generates one JPEG with the next 14 days of forecast
and publishes it to Instagram at 07:00 Japan time. GitHub Actions scheduled
workflows can start later than the requested minute, so 07:00 is an intended
schedule, not a guaranteed delivery time.

## Posting flow

1. The scheduled site workflow captures the current ECMWF IFS forecast.
2. It creates a 1080 x 1350 JPEG with the daily weather and "飛ぶ期待度:
   高め／中程度／低め" for 14 days.
3. GitHub Pages deploys the JPEG at a date-specific public URL.
4. After deployment, the workflow creates an Instagram media container and
   publishes it with the Instagram Graph API.
5. The successful Japan date is recorded in
   `data/instagram_last_posted_date.txt` so a rerun does not normally post the
   same date twice.

The image identifies the scores as relative experimental model categories,
not probabilities or confirmed operation information. It includes the
14-day backtest accuracy and a reminder to check the official site.

## Required Instagram setup

The connected Instagram professional account and Facebook Page are assumed to
be ready. For Instagram API with Facebook Login:

1. Create or configure a Meta developer app with Facebook Login for Business.
2. Authorize the connected Page/account with `instagram_basic`,
   `instagram_content_publish`, `pages_show_list`, and
   `pages_read_engagement`. Meta may require app review or Page Publishing
   Authorization depending on the app and Page.
3. Get the Instagram professional account ID from the Page's
   `instagram_business_account` field.
4. Use a long-lived Page access token. Meta documents that these tokens do not
   have a fixed expiration date, but they can be invalidated if account or
   Page access changes.
5. Add these values under the repository's **Settings → Secrets and variables
   → Actions → New repository secret**:
   - `INSTAGRAM_USER_ID`: Instagram professional account ID.
   - `INSTAGRAM_ACCESS_TOKEN`: Page access token with the required permissions.

Never commit or paste the access token into source code, issues, or chat. If
the secret is missing, the scheduled workflow publishes the site but skips the
Instagram post with a visible workflow notice. If publishing fails, inspect the
workflow log and fix the Meta permission/token issue before retrying.

## Manual check

Use the repository's **Actions → Publish balloon website → Run workflow** to
check the site deployment. Manual runs do not post to Instagram; social posting
is restricted to the 07:00 JST schedule.

## Limitations

- The API requires a JPEG hosted at a public URL when the post is submitted.
- The image is re-created each morning from the latest forecast. Forecasts and
  model categories can change.
- A model score is not a calibrated probability. The labels are an experimental
  relative score grouping: cancellation score below 0.4 is "高め", 0.4 to below
  0.6 is "中程度", and 0.6 or higher is "低め".
- The website and Instagram are unofficial. The operator's official
  announcement is the source of truth for operation status.

References: [Instagram Content Publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing),
[Instagram media endpoint](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media),
[Long-lived Facebook access tokens](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived).
