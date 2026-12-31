# Paperboy

A personal daily curator for news, projects, and repositories. It improves from your feedback and runs 100% inside GitHub Actions and GitHub Pages, with no servers, databases, or infrastructure.

## Quickstart

1. Fork this repository.
2. Add one LLM API key as a secret (**Settings → Secrets and variables → Actions → Secrets**):
   - `GEMINI_API_KEY`: cheapest option. The default model is `gemini-3.5-flash-lite` with automatic fallbacks.
   - `OPENAI_API_KEY`: the default model is `gpt-4o-mini`. It also works with OpenRouter, Groq, or any OpenAI-compatible API through `LLM_BASE_URL`.
   - `ANTHROPIC_API_KEY`: the default model is `claude-3-5-haiku-latest`.
   - Or set `LLM_PROVIDER=github` to use GitHub Models (`https://models.inference.ai.azure.com`) with the built-in `GITHUB_TOKEN`. Repositories with GitHub Models access do not need an external API key.
3. Enable the Pages reader: **Settings → Pages → Source → GitHub Actions**.
4. Run the workflow: **Actions → Paperboy Daily Digest → Run workflow** (check `force` to skip the timezone window on the first run).

After the first run, Paperboy publishes a live reader at `https://<you>.github.io/Paperboy/` and generates your digest every morning.

### Optional: reliable scheduling with an external cron

GitHub Actions `schedule` is best-effort and regularly delays runs by 1–9 hours on free runners. For a reliable daily digest at a fixed time, use an external cron service (such as [cron-job.org](https://cron-job.org)) to trigger the workflow via `workflow_dispatch`:

1. Create a **fine-grained GitHub PAT** scoped to your Paperboy fork with **Actions: Read and write** permission.
2. Set up a cron job that sends a POST request at your preferred time:
   - **URL:** `https://api.github.com/repos/<you>/Paperboy/actions/workflows/daily_digest.yml/dispatches`
   - **Method:** POST
   - **Headers:**
     - `Authorization: Bearer <your-pat>`
     - `Accept: application/vnd.github+json`
     - `Content-Type: application/json`
   - **Body:** `{"ref":"master"}`

The built-in GitHub cron lines in `daily_digest.yml` still serve as a fallback.

### Optional: customize your feed

Configure Paperboy with repository variables (**Settings → Secrets and variables → Actions → Variables**). You do not need to edit `config.yaml`:

| Category | Variables |
| --- | --- |
| **General** | `PAPERBOY_TIMEZONE` (default `UTC`), `DIGEST_HOUR` (default `6`, 0–23 in your timezone; adjust cron in `daily_digest.yml` for non-European timezones), `PAPERBOY_TOPICS` (CSV), `PAPERBOY_MUTED_DOMAINS`, `PAPERBOY_MUTED_SOURCES` |
| **Digest** | `DIGEST_VIEW` (`compact`/`balanced`/`detailed`), `DIGEST_MIN_ITEMS`, `DIGEST_MAX_ITEMS`, `DIGEST_MAX_AGE_HOURS`, `DIGEST_EXPLORATION_RATIO`, `DIGEST_SEEN_RETENTION_DAYS`, `WEEKLY_RECAP_ENABLED` |
| **LLM** | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODELS` (CSV), `LLM_BASE_URL`, `LLM_TEMPERATURE` |
| **Notifications** | `NTFY_TOPIC`, `NTFY_URL`, plus secret `NTFY_TOKEN` if your ntfy server requires auth |
| **Sources** | See [Sources](#sources) below |
| **Discovery** | `DYNAMIC_QUERIES_ENABLED`, `DYNAMIC_QUERIES_MAX`, `WEB_SEARCH_ENABLED`, `WEB_SEARCH_MAX_QUERIES` |
| **Issues** | `CREATE_DAILY_ISSUE`, `ISSUE_LABEL`, `FEEDBACK_LABEL` |

## Features

- Hacker News-style reader on GitHub Pages. It has automatic light and dark modes, a date switcher, Compact / Balanced / Detailed views, live search, bookmarks, hide/read state, domain muting, and a source health footer. Keyboard shortcuts: `j`/`k` navigate, `o`/`Enter` open, `c` thread, `u`/`d` vote, `b` save, `h` hide, `v` cycle view, and `/` search.
- Destination and source links. Every title links straight to the article or repo. HN, Mastodon, Bluesky, Reddit, and X items also include a direct link to the discussion thread.
- Self-improving taste. Vote `▲`/`▼` on items as you read, then click Send Feedback. `feedback.yml` rewrites your taste profile right away when the issue opens. See [How the self-improvement loop works](#4-ingest-feedback-the-self-improvement-loop).
- Weekly recap. Paperboy generates a Sunday digest with an LLM theme summary and the top 20 highlights.
- Push notifications. Optional ntfy integration sends today's top 5 items with a tap-to-open link.
- Instant feedback ingestion. Open a `paperboy-feedback` issue, and `feedback.yml` updates `taste.md`, `mutes.json`, and `saved.json`. It then closes the issue right away instead of waiting for the morning run.
- Cross-device bookmarks. Bookmarks you save or unsave queue into the feedback issue, sync to `data/saved.json` on `paperboy-state`, and load into the Pages reader on any device.
- Fast Pages-only deploys. Pushes to `src/paperboy/pages.py` trigger `pages_deploy.yml`, which rebuilds `site/index.html` from `paperboy-state` without calling fetchers or the LLM.
- Ask Agent deep-dives. Right-click any story and pick Ask Agent to open a `paperboy-research` issue. Then `research.yml` fetches the article or README and posts a summary comment from Paperboy's LLM. It works on GitHub Free, and you can also assign the issue to Copilot on paid plans.
- Self-healing source health issues. When a fetcher fails, Paperboy opens a deduplicated `source-health` issue with the error name. You can hand that issue to an agent for a fix PR.
- Taste-driven discovery (opt-in). Set `DYNAMIC_QUERIES_ENABLED=true` so the LLM proposes fresh HN and Bluesky search queries from `taste.md` before each fetch. Set `WEB_SEARCH_ENABLED=true` on Gemini to add verified URLs from Google Search grounding metadata.
- Actions Job Summary. Each daily run writes pipeline stats, source counts, errors, and the top 5 stories to the workflow run summary page. Missing LLM keys print a first-run setup checklist.
- Curated Atom feed and PWA. `build_site()` also writes `site/feed.xml` for any RSS reader and `site/manifest.json` so you can install the reader to your home screen.
- Fork sync and monthly backups. Forks can sync upstream updates with `sync_upstream.yml` (opens a PR, leaves `paperboy-state` untouched). `monthly_backup.yml` uploads a monthly archive release of your digests, taste profile, bookmarks, and mutes.
- Fork-safe state. The `master` branch holds no personal data. On the first run, Paperboy creates a separate `paperboy-state` branch for your taste profile, seen cache, digests, and feedback, so forks start clean.

## Sources

| Source | What it pulls | Auth | Enable |
| --- | --- | --- | --- |
| **Hacker News** | Front page + keyword queries via Algolia | None | `HN_ENABLED` (on by default) |
| **GitHub Repos** | Newly created repos matching your topics | Built-in `GITHUB_TOKEN` | `GH_SOURCE_ENABLED` (on by default) |
| **GitHub Starred** | New releases from your starred repos | Built-in `GITHUB_TOKEN` | `GH_STARRED_ENABLED` (on by default) |
| **Mastodon** | Public hashtag timelines (prefers link cards, falls back to body links) | None | `MASTODON_ENABLED` (on by default) |
| **Bluesky** | Keyword search + author feeds via AT Protocol | Optional: `BLUESKY_HANDLE` + `BLUESKY_APP_PASSWORD` (for cloud IPs) | `BLUESKY_ENABLED` (on by default) |
| **RSS / Atom** | Any feed URL | None | `RSS_ENABLED` (on by default), `RSS_FEEDS_JSON` |
| **YouTube** | Public channel Atom feeds | None | `YOUTUBE_CHANNEL_IDS` |
| **Telegram** | Public channel previews | None | `TELEGRAM_CHANNELS` |
| **OPML** | Remote OPML feed list | None | `OPML_URL` |
| **Reddit** | Multi-subreddit via OAuth or private RSS feed | `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` or `REDDIT_FEED_URL` | `REDDIT_ENABLED` (off by default) |
| **X / Twitter** | Keyword search + user timelines via API v2 | `X_BEARER_TOKEN` | `X_ENABLED` (off by default) |

Source-specific variables: `HN_QUERIES`, `GH_QUERIES`, `GH_STARRED_USERNAME`, `GH_STARRED_MAX_REPOS`, `MASTODON_INSTANCE_URL`, `MASTODON_HASHTAGS`, `MASTODON_LANGUAGES`, `BLUESKY_QUERIES`, `BLUESKY_HANDLES`, `REDDIT_SUBREDDITS`, `X_QUERIES`, `X_USERNAMES`.

## How it works

Paperboy runs a six-stage pipeline every morning in GitHub Actions. Each stage uses flat files, with no database or external state.

### 1. Fetch: gather raw candidates

Each enabled source fetcher runs inside its own try/except block. If one source is down, the others still produce a digest. Each fetcher returns `Candidate` objects with a title, URL, source tag, publish timestamp, and source metadata (scores, comments, stars). Each object can also include a `discussion_url` for the HN, Reddit, Mastodon, Bluesky, or X thread.

When a social post links to an external article, the article becomes the primary URL and the social post becomes `discussion_url`. The digest then links to the content instead of the conversation about it. The fetcher prefers link cards. If a post has no link card, it extracts links from the post body.

### 2. Dedup and freshness: collapse noise

Before the LLM sees anything, Paperboy removes duplicates and stale items:

- URL canonicalization strips tracking parameters (`utm_*`, `fbclid`, `ref`, `gclid`). The same article from HN, Mastodon, and RSS becomes one entry.
- Title-similarity clustering merges items across sources that share more than 70% of their title tokens. It keeps the item with richer metadata.
- The freshness cutoff drops any item older than `max_age_hours` (default 24h) or missing a date.
- The seen cache excludes items shown in the last 45 days on a rolling window.
- The mute filter silently drops blocked domains and sources.

### 3. Curate: LLM scores every candidate

Paperboy batches the remaining candidates and sends them to the LLM with:

- Your taste profile (`taste.md`), a cumulative Markdown document of what you like and dislike. Paperboy seeds it from your topics on the first run. Each time you submit feedback, the LLM rewrites it with up to 100 new votes and preserves your core interests. It is Paperboy's long-term memory.
- Your configured topics.
- Your recent feedback (the last 50 likes and 50 dislikes) as concrete examples alongside the taste profile.

The LLM scores each candidate from 0 to 100 with a description, tags, and an `exploration` flag. It scores low-quality content (self-promotion, product listings, memes, and crossposts with no substance) near zero. Items marked `exploration=true` fill an exploration quota (default 10%) so your feed does not become an echo chamber.

Paperboy checks returned IDs against real candidates and discards hallucinated IDs. The final digest contains the top `max_items` (default 50), ranked by score. If the primary model fails, Paperboy automatically tries the configured fallback models.

### 4. Ingest feedback: the self-improvement loop

```
You read digest in Pages reader
         │
    vote ▲/▼ on items, mute domains
         │
    click "Send Feedback" → opens pre-filled GitHub issue
         │
    submit the issue
         │
    ┌────▼─── feedback.yml (or daily run) ──────┐
    │                                           │
    │  1. Fetch open paperboy-feedback issues   │
    │  2. Verify author = repo owner            │
    │  3. Parse votes from HTML comments        │
    │  4. Diff against existing feedback.jsonl  │
    │  5. LLM rewrites taste.md from new votes  │
    │  6. Apply mutes and saved.json bookmarks  │
    │  7. Auto-close the processed issue        │
    │                                           │
    └───────────────────────────────────────────┘
```

How taste evolves: the LLM reads your existing taste profile and new feedback, then rewrites the profile. It preserves your core interests and adjusts weights. `git log` on the `paperboy-state` branch shows how the profile changes over time.

Security: Paperboy accepts feedback only from the repo owner. It logs and ignores issues from anyone else.

### 5. Render: produce outputs

Paperboy renders the curated digest into:

- `digests/YYYY-MM-DD.md`: Markdown digest
- `data/digests.json`: structured JSON (last 14 days) for the Pages reader
- `site/index.html`: static single-page reader rebuilt on every run
- `digests/weekly-YYYY-WXX.md` (Sundays): weekly recap with an LLM theme summary
- ntfy notification (optional): top 5 items as a push notification

### 6. Persist: commit to state branch

All personal output goes to a separate `paperboy-state` branch, so `master` stays clean:

```
master (clean, fork-safe)          paperboy-state (your data)
├── config.yaml                    ├── data/
├── src/paperboy/                  │   ├── taste.md
├── tests/                         │   ├── feedback.jsonl
├── .github/workflows/             │   ├── seen.json
├── data/.gitkeep                  │   ├── mutes.json
└── digests/.gitkeep               │   ├── saved.json
                                   │   ├── health.json
                                   │   └── digests.json
                                   └── digests/
                                       ├── README.md
                                       ├── 2026-12-28.md
                                       └── weekly-2026-W52.md
```

The workflow loads state from `paperboy-state` at the start of each run, runs the pipeline, and pushes the updated state back. Every file is a flat file, and `git log` shows what changed and when.

## Repository layout

```text
config.yaml                  # Default sources, topics, LLM models, timezone
src/paperboy/                # Pipeline: fetchers, dedup, curator, formatter, Pages builder, CLI
tests/                       # Offline pytest suite (zero network/API calls)
.github/
  ISSUE_TEMPLATE/
    research.yml             # Form to submit any URL to research.yml
  workflows/
    daily_digest.yml         # Scheduled pipeline + Pages deploy + Job Summary
    pages_deploy.yml         # Fast Pages-only rebuild on pages.py changes
    feedback.yml             # Instant owner-gated feedback ingestion
    research.yml             # LLM research summary comments for paperboy-research issues
    sync_upstream.yml        # Weekly PR to sync forks with upstream master
    monthly_backup.yml       # Monthly tar.gz Release snapshot of paperboy-state
    ci.yml                   # pytest + paperboy --check on push/PR
```
