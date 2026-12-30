"""Static GitHub Pages reader generator (Hacker News-inspired clean UI + QoL)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
import html as _html
from pathlib import Path

from paperboy.models import DigestItem


def load_digest_history(path: Path) -> list[dict]:
    """Load stored digest history (newest first)."""
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def update_digest_history(
    path: Path,
    digest_date: date,
    items: list[DigestItem],
    max_days: int = 14,
) -> list[dict]:
    """Upsert today's digest into data/digests.json and keep the newest max_days."""
    history = [d for d in load_digest_history(path) if d.get("date") != digest_date.isoformat()]
    entry = {
        "date": digest_date.isoformat(),
        "items": [
            {
                "id": item.candidate.id,
                "rank": item.rank,
                "title": item.candidate.title,
                "url": item.candidate.url,
                "source": item.candidate.source,
                "discussion_url": item.candidate.discussion_url,
                "score": item.score,
                "description": item.description,
                "reason": item.reason,
                "tags": item.tags,
                "exploration": item.exploration,
            }
            for item in items
        ],
    }
    history.append(entry)
    history.sort(key=lambda d: str(d.get("date", "")), reverse=True)
    trimmed = history[:max_days]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trimmed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return trimmed


_INDEX_HTML = r"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="color-scheme" content="light dark" />
    <meta name="theme-color" content="#362620" />
    <title>Paperboy</title>
    <link rel="manifest" href="manifest.json" />
    <link rel="alternate" type="application/atom+xml" href="feed.xml" title="Paperboy Digest" />
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><rect width='24' height='24' rx='4' fill='%23261812' stroke='%23ffb596'/><text x='12' y='17' text-anchor='middle' font-family='system-ui' font-weight='700' font-size='14' fill='%23ffb596'>P</text></svg>">
    <link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2/src/regular/style.css" />
    <link rel="stylesheet" href="https://unpkg.com/@phosphor-icons/web@2/src/fill/style.css" />
    <style>
      :root {
        /* Light tokens (warm paper) */
        --l-bg: #fff8f6;
        --l-sheet: #ffffff;
        --l-surface-low: #fff1ec;
        --l-surface-mid: #ffe9e1;
        --l-surface-high: #fee2d8;
        --l-text: #261812;
        --l-muted: #5a4136;
        --l-border: #e3bfb1;
        --l-primary: #a33e00;
        --l-on-primary: #ffffff;
        --l-primary-tint: #ffdbcd;
        --l-link: #0062a1;
        --l-error: #ba1a1a;
        --l-error-tint: #ffdad6;
        --l-focus: #fff1ec;
        --l-dock: #3d2d26;
        --l-dock-text: #ffede7;
        --l-masthead-bg: #3d2d26;
        --l-masthead-text: #ffede7;
        --l-masthead-border: #3d2d26;
        --l-masthead-ctrl-bg: #fff8f6;
        --l-masthead-ctrl-text: #261812;
        --l-masthead-ctrl-border: rgba(255, 237, 231, 0.25);
        --l-brand-bg: #ffede7;
        --l-brand-text: #3d2d26;
        --l-brand-border: #ffede7;

        /* Dark tokens (warm espresso) */
        --d-bg: #1d100a;
        --d-sheet: #261812;
        --d-surface-low: #2b1c16;
        --d-surface-mid: #362620;
        --d-surface-high: #42312a;
        --d-text: #f8ddd2;
        --d-muted: #e3bfb1;
        --d-border: #5a4136;
        --d-primary: #ffb596;
        --d-on-primary: #581e00;
        --d-primary-tint: #5a4136;
        --d-link: #9ccaff;
        --d-error: #ffb4ab;
        --d-error-tint: #93000a;
        --d-focus: #2b1c16;
        --d-dock: #42312a;
        --d-dock-text: #f8ddd2;
        --d-masthead-bg: #362620;
        --d-masthead-text: #f8ddd2;
        --d-masthead-border: #5a4136;
        --d-masthead-ctrl-bg: #261812;
        --d-masthead-ctrl-text: #f8ddd2;
        --d-masthead-ctrl-border: #5a4136;
        --d-brand-bg: #261812;
        --d-brand-text: #ffb596;
        --d-brand-border: #ffb596;

        /* Active theme (defaults to light, overridden by dark/prefers) */
        --bg: var(--l-bg);
        --sheet: var(--l-sheet);
        --surface-low: var(--l-surface-low);
        --surface-mid: var(--l-surface-mid);
        --surface-high: var(--l-surface-high);
        --text: var(--l-text);
        --muted: var(--l-muted);
        --border: var(--l-border);
        --primary: var(--l-primary);
        --on-primary: var(--l-on-primary);
        --primary-tint: var(--l-primary-tint);
        --link: var(--l-link);
        --error: var(--l-error);
        --error-tint: var(--l-error-tint);
        --focus-bg: var(--l-focus);
        --dock: var(--l-dock);
        --dock-text: var(--l-dock-text);
        --masthead-bg: var(--l-masthead-bg);
        --masthead-text: var(--l-masthead-text);
        --masthead-border: var(--l-masthead-border);
        --masthead-ctrl-bg: var(--l-masthead-ctrl-bg);
        --masthead-ctrl-text: var(--l-masthead-ctrl-text);
        --masthead-ctrl-border: var(--l-masthead-ctrl-border);
        --brand-bg: var(--l-brand-bg);
        --brand-text: var(--l-brand-text);
        --brand-border: var(--l-brand-border);

        --font-headline: system-ui, -apple-system, "Segoe UI", sans-serif;
        --font-body: system-ui, -apple-system, "Segoe UI", sans-serif;
        --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;

        color-scheme: light dark;
      }

      @media (prefers-color-scheme: dark) {
        :root:not([data-theme="light"]) {
          --bg: var(--d-bg);
          --sheet: var(--d-sheet);
          --surface-low: var(--d-surface-low);
          --surface-mid: var(--d-surface-mid);
          --surface-high: var(--d-surface-high);
          --text: var(--d-text);
          --muted: var(--d-muted);
          --border: var(--d-border);
          --primary: var(--d-primary);
          --on-primary: var(--d-on-primary);
          --primary-tint: var(--d-primary-tint);
          --link: var(--d-link);
          --error: var(--d-error);
          --error-tint: var(--d-error-tint);
          --focus-bg: var(--d-focus);
          --dock: var(--d-dock);
          --dock-text: var(--d-dock-text);
          --masthead-bg: var(--d-masthead-bg);
          --masthead-text: var(--d-masthead-text);
          --masthead-border: var(--d-masthead-border);
          --masthead-ctrl-bg: var(--d-masthead-ctrl-bg);
          --masthead-ctrl-text: var(--d-masthead-ctrl-text);
          --masthead-ctrl-border: var(--d-masthead-ctrl-border);
          --brand-bg: var(--d-brand-bg);
          --brand-text: var(--d-brand-text);
          --brand-border: var(--d-brand-border);
        }
      }

      :root[data-theme="dark"] {
        --bg: var(--d-bg);
        --sheet: var(--d-sheet);
        --surface-low: var(--d-surface-low);
        --surface-mid: var(--d-surface-mid);
        --surface-high: var(--d-surface-high);
        --text: var(--d-text);
        --muted: var(--d-muted);
        --border: var(--d-border);
        --primary: var(--d-primary);
        --on-primary: var(--d-on-primary);
        --primary-tint: var(--d-primary-tint);
        --link: var(--d-link);
        --error: var(--d-error);
        --error-tint: var(--d-error-tint);
        --focus-bg: var(--d-focus);
        --dock: var(--d-dock);
        --dock-text: var(--d-dock-text);
        --masthead-bg: var(--d-masthead-bg);
        --masthead-text: var(--d-masthead-text);
        --masthead-border: var(--d-masthead-border);
        --masthead-ctrl-bg: var(--d-masthead-ctrl-bg);
        --masthead-ctrl-text: var(--d-masthead-ctrl-text);
        --masthead-ctrl-border: var(--d-masthead-ctrl-border);
        --brand-bg: var(--d-brand-bg);
        --brand-text: var(--d-brand-text);
        --brand-border: var(--d-brand-border);
        color-scheme: dark;
      }

      :root[data-theme="light"] {
        color-scheme: light;
      }

      :root[data-fonts="google"] {
        --font-headline: "Mulish", system-ui, -apple-system, sans-serif;
        --font-body: "Instrument Sans", system-ui, -apple-system, sans-serif;
        --font-mono: "Spline Sans Mono", ui-monospace, SFMono-Regular, monospace;
      }

      * { box-sizing: border-box; }
      [hidden] { display: none !important; }

      body {
        margin: 0;
        font-family: var(--font-body);
        font-size: 14px;
        line-height: 1.45;
        background: var(--bg);
        color: var(--text);
        -webkit-font-smoothing: antialiased;
      }

      .sr-only {
        position: absolute;
        width: 1px;
        height: 1px;
        padding: 0;
        margin: -1px;
        overflow: hidden;
        clip: rect(0, 0, 0, 0);
        border: 0;
      }

      .ph, .ph-fill {
        font-size: 16px;
        line-height: 1;
        flex-shrink: 0;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        vertical-align: middle;
      }

      .ph-sm, .ph-sm.ph, .ph-sm.ph-fill { font-size: 14px; }
      .ph-lg, .ph-lg.ph, .ph-lg.ph-fill { font-size: 20px; }

      .shell {
        max-width: 1040px;
        min-height: 100vh;
        margin: 0 auto;
        padding: 16px;
        display: flex;
        flex-direction: column;
        gap: 16px;
      }

      /* Masthead */
      .masthead {
        background: var(--masthead-bg);
        color: var(--masthead-text);
        border: 1px solid var(--masthead-border);
        border-radius: 8px 8px 0 0;
        padding: 8px 16px;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }

      .masthead-left, .masthead-right {
        display: flex;
        align-items: center;
        gap: 10px;
      }

      .brand {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        color: var(--masthead-text);
        text-decoration: none;
        font-family: var(--font-headline);
        font-weight: 700;
        font-size: 18px;
        letter-spacing: -0.015em;
      }

      .brand-mark {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 24px;
        height: 24px;
        border-radius: 4px;
        border: 1px solid var(--brand-border);
        background: var(--brand-bg);
        color: var(--brand-text);
        font-family: var(--font-headline);
        font-weight: 700;
        font-size: 13px;
      }

      .date-select {
        appearance: none;
        -webkit-appearance: none;
        height: 28px;
        font-family: var(--font-mono);
        font-size: 12px;
        font-weight: 500;
        font-variant-numeric: tabular-nums;
        background-color: var(--masthead-ctrl-bg);
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%23261812' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
        background-repeat: no-repeat;
        background-position: right 8px center;
        background-size: 12px 12px;
        color: var(--masthead-ctrl-text);
        border: 1px solid var(--masthead-ctrl-border);
        border-radius: 6px;
        padding: 0 28px 0 10px;
        line-height: 26px;
        cursor: pointer;
        transition: border-color 100ms ease-out, color 100ms ease-out;
      }

      .date-select:hover,
      .date-select:focus-visible {
        border-color: var(--primary);
        outline: none;
      }

      .date-select option {
        background: var(--sheet);
        color: var(--text);
      }

      @media (prefers-color-scheme: dark) {
        :root:not([data-theme="light"]) .date-select {
          background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%23f8ddd2' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
        }
      }

      :root[data-theme="dark"] .date-select {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%23f8ddd2' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
      }

      .masthead-btn {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 4px;
        height: 28px;
        padding: 0 8px;
        border-radius: 6px;
        border: 1px solid var(--masthead-ctrl-border);
        background: var(--masthead-ctrl-bg);
        color: var(--masthead-ctrl-text);
        font-family: var(--font-mono);
        font-size: 12px;
        font-weight: 500;
        cursor: pointer;
        transition: border-color 100ms ease-out, color 100ms ease-out;
      }

      .masthead-btn:hover { border-color: var(--primary); color: var(--primary); }
      .masthead-btn.icon-only { width: 28px; padding: 0; }
      a.masthead-btn { text-decoration: none; }

      /* Main sheet */
      .sheet {
        flex: 1;
        background: var(--sheet);
        border: 1px solid var(--border);
        border-radius: 0 0 8px 8px;
        display: flex;
        flex-direction: column;
        overflow: hidden;
      }

      /* Toolbar */
      .toolbar {
        padding: 12px 16px;
        border-bottom: 1px solid var(--border);
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }

      .scope-tabs {
        display: inline-flex;
        align-items: center;
        gap: 16px;
      }

      .scope-tab {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 0 0 4px;
        border: 0;
        border-bottom: 2px solid transparent;
        background: none;
        color: var(--muted);
        font-family: var(--font-body);
        font-size: 13px;
        font-weight: 600;
        cursor: pointer;
        transition: color 100ms ease-out, border-color 100ms ease-out;
      }

      .scope-tab:hover { color: var(--text); }
      .scope-tab[aria-selected="true"] {
        color: var(--primary);
        border-bottom-color: var(--primary);
      }

      .toolbar-right {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 12px;
      }

      .search-box {
        display: flex;
        align-items: center;
        width: 256px;
        background: var(--bg);
        border: 1px solid var(--border);
        border-radius: 6px;
        padding: 0 8px;
        gap: 6px;
        transition: border-color 100ms ease-out;
      }

      .search-box:focus-within { border-color: var(--primary); }
      .search-box .ph { color: var(--muted); }

      .search-box input {
        width: 100%;
        border: 0;
        background: transparent;
        color: var(--text);
        font-family: var(--font-body);
        font-size: 13px;
        padding: 5px 0;
        outline: none;
      }

      .search-box input::placeholder { color: var(--muted); }

      kbd {
        font-family: var(--font-mono);
        font-size: 11px;
        font-weight: 500;
        padding: 1px 5px;
        border-radius: 4px;
        background: var(--surface-mid);
        color: var(--muted);
        border: 1px solid var(--border);
      }

      .density-tabs {
        display: inline-flex;
        align-items: center;
        padding: 2px;
        border-radius: 6px;
        background: var(--surface-mid);
        border: 1px solid var(--border);
        gap: 2px;
      }

      .density-tab {
        border: 1px solid transparent;
        background: transparent;
        color: var(--muted);
        font-family: var(--font-body);
        font-size: 12px;
        font-weight: 500;
        padding: 3px 8px;
        border-radius: 4px;
        cursor: pointer;
        transition: color 100ms ease-out, background 100ms ease-out;
      }

      .density-tab:hover { color: var(--text); }
      .density-tab[aria-selected="true"] {
        background: var(--sheet);
        color: var(--primary);
        border-color: var(--border);
        font-weight: 600;
      }

      /* Topic filter strip */
      .filter-strip {
        padding: 8px 16px;
        background: var(--surface-low);
        border-bottom: 1px solid var(--border);
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }

      .filter-rows {
        display: flex;
        flex-direction: column;
        gap: 6px;
        overflow: hidden;
        min-width: 0;
      }

      .filter-row {
        display: flex;
        align-items: center;
        gap: 8px;
        min-width: 0;
      }

      .filter-label {
        font-family: var(--font-mono);
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: var(--muted);
        flex-shrink: 0;
        width: 48px;
      }

      .topic-pills {
        display: flex;
        align-items: center;
        gap: 6px;
        overflow-x: auto;
        scrollbar-width: none;
        -ms-overflow-style: none;
        padding-bottom: 1px;
      }

      .topic-pills::-webkit-scrollbar { display: none; }

      .topic-pill {
        flex-shrink: 0;
        border: 1px solid var(--border);
        background: var(--sheet);
        color: var(--muted);
        font-family: var(--font-mono);
        font-size: 12px;
        font-weight: 500;
        padding: 2px 10px;
        border-radius: 9999px;
        cursor: pointer;
        transition: color 100ms ease-out, background 100ms ease-out, border-color 100ms ease-out;
      }

      .topic-pill:hover { color: var(--text); }
      .topic-pill[aria-pressed="true"] {
        background: var(--primary);
        color: var(--on-primary);
        border-color: var(--primary);
      }

      .source-pill {
        font-family: var(--font-body);
        font-weight: 600;
        letter-spacing: 0.01em;
      }

      .visible-counter {
        flex-shrink: 0;
        font-family: var(--font-mono);
        font-size: 12px;
        color: var(--muted);
        font-variant-numeric: tabular-nums;
      }

      /* Story list */
      .story-list {
        list-style: none;
        margin: 0;
        padding: 0;
      }

      .story-row {
        display: flex;
        align-items: flex-start;
        gap: 12px;
        padding: 12px 16px;
        border-bottom: 1px solid var(--border);
        transition: background 100ms ease-out;
      }

      .story-row:last-child { border-bottom: 0; }
      .story-row:hover { background: var(--focus-bg); }
      .story-row.focused { background: var(--focus-bg); }
      .story-row.is-hidden { opacity: 0.52; }
      .story-row.is-read { opacity: 0.55; }
      .story-row.is-read .title-link { color: var(--muted); }

      .ctx-menu {
        position: fixed;
        z-index: 500;
        min-width: 160px;
        padding: 4px 0;
        background: var(--sheet);
        border: 1px solid var(--border);
        border-radius: 8px;
        box-shadow: 0 8px 24px rgba(0,0,0,.25);
        font-family: var(--font-body);
        font-size: 13px;
      }

      .ctx-menu-item {
        display: flex;
        align-items: center;
        gap: 8px;
        width: 100%;
        padding: 8px 14px;
        border: 0;
        background: none;
        color: var(--fg);
        cursor: pointer;
        text-align: left;
      }

      .ctx-menu-item:hover { background: var(--focus-bg); }
      .ctx-menu-item .ph { font-size: 16px; }

      body[data-view="compact"] .story-row {
        padding: 8px 16px;
        align-items: center;
      }

      body[data-view="detailed"] .story-row {
        padding: 16px;
      }

      body[data-view="compact"] .desc,
      body[data-view="compact"] .reason,
      body[data-view="compact"] .subline,
      body[data-view="balanced"] .reason {
        display: none;
      }

      body[data-view="balanced"] .desc {
        display: -webkit-box;
        -webkit-line-clamp: 1;
        -webkit-box-orient: vertical;
        overflow: hidden;
      }

      .vote-col {
        display: flex;
        align-items: center;
        gap: 4px;
        flex-shrink: 0;
        padding-top: 1px;
      }

      .rank {
        width: 24px;
        text-align: right;
        font-family: var(--font-mono);
        font-size: 12px;
        color: var(--muted);
        font-variant-numeric: tabular-nums;
      }

      .vote-btns {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 1px;
      }

      .vote-btn {
        width: 24px;
        height: 18px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        border: 0;
        border-radius: 4px;
        background: transparent;
        color: var(--muted);
        font-size: 10px;
        line-height: 1;
        cursor: pointer;
        opacity: 0.7;
        transition: background 100ms ease-out, color 100ms ease-out, opacity 100ms ease-out;
      }

      .vote-btn:hover { opacity: 1; background: var(--surface-mid); }
      .vote-btn.up[aria-pressed="true"] {
        background: var(--primary-tint);
        color: var(--primary);
        opacity: 1;
      }
      .vote-btn.down[aria-pressed="true"] {
        background: var(--error-tint);
        color: var(--error);
        opacity: 1;
      }

      .story-body {
        flex: 1;
        min-width: 0;
        display: flex;
        flex-direction: column;
        gap: 3px;
      }

      .title-line {
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        gap: 6px;
      }

      .item-link {
        color: var(--text);
        text-decoration: none;
        font-size: 15px;
        font-weight: 600;
        line-height: 1.38;
        text-wrap: balance;
      }

      .item-link:visited { color: var(--muted); }
      .item-link:hover { text-decoration: underline; }

      .domain {
        font-family: var(--font-mono);
        font-size: 12px;
        color: var(--muted);
      }

      .subline {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
        font-family: var(--font-mono);
        font-size: 12px;
        color: var(--muted);
        font-variant-numeric: tabular-nums;
      }

      .subline a {
        color: var(--link);
        text-decoration: none;
      }

      .subline a:hover { text-decoration: underline; }

      .desc {
        margin: 2px 0 0;
        max-width: 65ch;
        font-size: 13px;
        line-height: 1.46;
        color: var(--muted);
        text-wrap: pretty;
      }

      .reason {
        margin: 2px 0 0;
        max-width: 65ch;
        font-size: 12.5px;
        line-height: 1.4;
        color: var(--primary);
        font-style: italic;
      }

      /* Right row triage actions */
      .row-actions {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        flex-shrink: 0;
        padding-top: 2px;
      }

      .act-btn {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        border: 1px solid transparent;
        border-radius: 4px;
        background: transparent;
        color: var(--muted);
        font-family: var(--font-body);
        font-size: 12px;
        font-weight: 500;
        padding: 4px 7px;
        cursor: pointer;
        transition: color 100ms ease-out, background 100ms ease-out, border-color 100ms ease-out;
      }

      .act-btn:hover {
        color: var(--text);
        background: var(--surface-mid);
      }

      .act-btn[aria-pressed="true"] {
        color: var(--primary);
        background: var(--primary-tint);
        border-color: var(--border);
      }

      .act-btn.star-btn[aria-pressed="true"] {
        color: #d4a017;
        background: rgba(212, 160, 23, 0.1);
        border-color: rgba(212, 160, 23, 0.3);
      }

      .act-btn.mute-btn {
        width: 28px;
        height: 28px;
        padding: 0;
        justify-content: center;
      }

      .act-btn.mute-btn:hover {
        color: var(--error);
        background: var(--error-tint);
      }

      .act-btn.mute-btn[aria-pressed="true"] {
        color: var(--error);
        background: var(--error-tint);
        border-color: var(--border);
      }
      .act-btn.mobile-save { display: none; }

      /* Empty state */
      .empty {
        padding: 48px 24px;
        text-align: center;
        color: var(--muted);
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 6px;
      }

      .empty-title {
        font-size: 15px;
        font-weight: 600;
        color: var(--text);
        margin: 0;
      }

      .empty-sub {
        font-size: 13px;
        margin: 0;
      }

      /* Footer */
      .health-footer {
        margin-top: auto;
        background: var(--surface-low);
        border-top: 1px solid var(--border);
        font-family: var(--font-mono);
        font-size: 12px;
        color: var(--muted);
      }

      .health-summary {
        padding: 10px 16px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        cursor: pointer;
        user-select: none;
      }

      .health-summary:hover { color: var(--text); }

      .health-summary-left {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 10px;
      }

      .health-toggle {
        background: none; border: none; color: inherit;
        font: inherit; cursor: pointer; padding: 0;
        display: flex; align-items: center; gap: 4px;
      }

      .health-toggle .ph { transition: transform 150ms ease; }
      .health-footer[open] .health-toggle .ph { transform: rotate(180deg); }

      .health-detail {
        display: none;
        padding: 0 16px 12px;
      }

      .health-footer[open] .health-detail { display: block; }

      .health-bars {
        display: flex;
        flex-direction: column;
        gap: 4px;
      }

      .health-bar-row {
        display: flex;
        align-items: center;
        gap: 8px;
      }

      .health-bar-label {
        width: 90px;
        text-align: right;
        flex-shrink: 0;
      }

      .health-bar-track {
        flex: 1;
        height: 10px;
        background: var(--surface-mid);
        border-radius: 5px;
        overflow: hidden;
      }

      .health-bar-fill {
        height: 100%;
        background: var(--primary);
        border-radius: 5px;
        transition: width 300ms ease;
      }

      .health-bar-count {
        width: 40px;
        flex-shrink: 0;
        font-variant-numeric: tabular-nums;
      }

      .health-meta {
        margin-top: 8px;
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
      }

      .health-stat { color: var(--muted); }
      .health-stat b { color: var(--text); font-weight: 600; }
      .health-err { color: var(--error); }

      /* Weather bar */
      .weather-bar {
        min-height: 39px;
        padding: 8px 16px;
        background: var(--surface-low);
        background: color-mix(in srgb, var(--surface-low) 65%, transparent);
        border-bottom: 1px solid var(--border);
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 8px 16px;
        font-size: 13px;
      }

      .weather-bar.is-loading .weather-main,
      .weather-bar.is-loading .weather-details {
        display: none;
      }

      .weather-skeleton {
        display: none;
        width: 100%;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
      }

      .weather-bar.is-loading .weather-skeleton {
        display: flex;
      }

      .skel {
        height: 14px;
        border-radius: 4px;
        background: var(--surface-high);
        animation: skel-pulse 1.4s ease-in-out infinite;
      }

      .skel-left { width: 170px; max-width: 50%; }
      .skel-right { width: 220px; max-width: 42%; }

      @keyframes skel-pulse {
        0%, 100% { opacity: 0.45; }
        50% { opacity: 0.9; }
      }

      @media (prefers-reduced-motion: reduce) {
        .skel { animation: none; opacity: 0.65; }
      }

      .weather-main {
        display: flex;
        align-items: center;
        gap: 8px;
      }

      .weather-main .ph {
        font-size: 18px;
        color: var(--primary);
      }

      .weather-temp {
        font-size: 15px;
        font-weight: 600;
        color: var(--text);
        font-variant-numeric: tabular-nums;
      }

      .weather-city {
        font-weight: 600;
        color: var(--text);
      }

      .weather-desc {
        color: var(--muted);
      }

      .weather-details {
        display: flex;
        align-items: center;
        gap: 10px;
        font-family: var(--font-mono);
        font-size: 12px;
        color: var(--muted);
        font-variant-numeric: tabular-nums;
      }

      .weather-unit-btn {
        background: var(--sheet);
        border: 1px solid var(--border);
        color: var(--text);
        font-family: var(--font-mono);
        font-size: 11px;
        padding: 1px 6px;
        border-radius: 4px;
        cursor: pointer;
      }

      .weather-unit-btn:hover { border-color: var(--primary); color: var(--primary); }

      /* Sticky Feedback Dock */
      .dock {
        position: sticky;
        bottom: 16px;
        z-index: 20;
        background: var(--dock);
        color: var(--dock-text);
        border: 1px solid var(--border);
        border-radius: 8px;
        padding: 10px 16px;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }

      .dock-info {
        display: flex;
        align-items: center;
        gap: 12px;
      }

      .dock-badge {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-width: 24px;
        height: 24px;
        padding: 0 6px;
        border-radius: 4px;
        background: var(--primary);
        color: var(--on-primary);
        font-family: var(--font-mono);
        font-size: 12px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
      }

      .dock-text { display: flex; flex-direction: column; }
      .dock-title { font-size: 13px; font-weight: 600; }
      .dock-sub {
        font-family: var(--font-mono);
        font-size: 12px;
        opacity: 0.85;
      }

      .dock-actions {
        display: inline-flex;
        align-items: center;
        gap: 8px;
      }

      .dock-clear {
        border: 0;
        background: transparent;
        color: var(--dock-text);
        font-family: var(--font-body);
        font-size: 13px;
        font-weight: 600;
        padding: 6px 10px;
        border-radius: 6px;
        cursor: pointer;
        opacity: 0.82;
      }

      .dock-clear:hover { opacity: 1; }

      .dock-send {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        border: 0;
        border-radius: 6px;
        background: var(--primary);
        color: var(--on-primary);
        font-family: var(--font-body);
        font-size: 13px;
        font-weight: 700;
        padding: 7px 12px;
        cursor: pointer;
        transition: filter 100ms ease-out;
      }

      .dock-send:hover { filter: brightness(1.06); }

      /* Native dialogs */
      dialog {
        width: min(520px, calc(100% - 32px));
        padding: 0;
        border: 1px solid var(--border);
        border-radius: 10px;
        background: var(--sheet);
        color: var(--text);
        box-shadow: 0 18px 48px rgba(0, 0, 0, 0.35);
      }

      dialog::backdrop {
        background: rgba(29, 16, 10, 0.55);
      }

      .modal-inner {
        padding: 20px;
        display: flex;
        flex-direction: column;
        gap: 14px;
      }

      .modal-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }

      .modal-title {
        margin: 0;
        font-family: var(--font-headline);
        font-size: 18px;
        font-weight: 700;
      }

      .modal-close {
        border: 0;
        background: transparent;
        color: var(--muted);
        padding: 4px;
        border-radius: 4px;
        cursor: pointer;
      }

      .modal-close:hover { color: var(--text); background: var(--surface-mid); }

      .modal-copy {
        margin: 0;
        font-size: 13px;
        color: var(--muted);
      }

      .modal-pre {
        margin: 0;
        max-height: 260px;
        overflow: auto;
        padding: 12px;
        border-radius: 6px;
        border: 1px solid var(--border);
        background: var(--surface-mid);
        font-family: var(--font-mono);
        font-size: 12px;
        white-space: pre-wrap;
        word-break: break-word;
      }

      .modal-actions {
        display: flex;
        justify-content: flex-end;
        gap: 8px;
      }

      .btn-secondary, .btn-primary {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-family: var(--font-body);
        font-size: 13px;
        font-weight: 600;
        padding: 7px 12px;
        border-radius: 6px;
        cursor: pointer;
        text-decoration: none;
      }

      .btn-secondary {
        background: transparent;
        color: var(--text);
        border: 1px solid var(--border);
      }

      .btn-primary {
        background: var(--primary);
        color: var(--on-primary);
        border: 1px solid var(--primary);
      }

      .shortcut-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 8px 16px;
        font-size: 13px;
      }

      .shortcut-item {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 4px 0;
        border-bottom: 1px solid var(--border);
      }

      .pref-section {
        border-top: 1px solid var(--border);
        padding-top: 12px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        flex-wrap: wrap;
      }

      .pref-label {
        font-size: 13px;
        font-weight: 600;
      }

      .pref-sub {
        font-size: 12px;
        color: var(--muted);
      }

      .weather-loc-controls {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
        width: 100%;
      }

      .weather-loc-controls input {
        flex: 1;
        min-width: 140px;
        font-family: var(--font-body);
        font-size: 12px;
        padding: 5px 8px;
        border-radius: 5px;
        border: 1px solid var(--border);
        background: var(--bg);
        color: var(--text);
      }

      .weather-loc-controls button {
        font-family: var(--font-body);
        font-size: 12px;
        font-weight: 500;
        padding: 5px 9px;
        border-radius: 5px;
        border: 1px solid var(--border);
        background: var(--surface-mid);
        color: var(--text);
        cursor: pointer;
      }

      .weather-loc-controls button:hover {
        border-color: var(--primary);
        color: var(--primary);
      }

      .weather-loc-status {
        width: 100%;
        font-size: 11px;
        color: var(--muted);
      }

      .font-toggle {
        display: inline-flex;
        padding: 2px;
        border-radius: 6px;
        background: var(--surface-mid);
        border: 1px solid var(--border);
        gap: 2px;
      }

      .font-toggle button {
        border: 1px solid transparent;
        background: transparent;
        color: var(--muted);
        font-family: var(--font-body);
        font-size: 12px;
        font-weight: 500;
        padding: 4px 9px;
        border-radius: 4px;
        cursor: pointer;
      }

      .font-toggle button[aria-pressed="true"] {
        background: var(--sheet);
        color: var(--primary);
        border-color: var(--border);
        font-weight: 600;
      }

      /* Mobile breakpoint */
      @media (max-width: 640px) {
        .shell {
          padding: 0 0 72px;
          gap: 0;
        }

        .masthead {
          border-radius: 0;
          padding: 8px 12px;
          gap: 8px;
        }

        .masthead-right { gap: 6px; }
        .masthead-btn#shortcuts-btn { display: none; }
        #md-link { display: none; }
        .brand { font-size: 16px; gap: 6px; }

        .sheet {
          border-left: 0;
          border-right: 0;
          border-radius: 0;
        }

        .toolbar {
          padding: 10px 12px;
          gap: 10px;
        }

        .toolbar-right {
          width: 100%;
          justify-content: space-between;
        }

        .search-box {
          width: 100%;
          order: -1;
        }

        .search-box kbd { display: none; }

        .filter-strip {
          padding: 8px 12px;
        }

        .weather-bar {
          padding: 8px 12px;
          gap: 8px;
        }

        #weather-wind,
        #weather-precip {
          display: none;
        }

        .skel-left { width: 130px; }
        .skel-right { width: 96px; }

        .visible-counter { display: none; }

        .story-row {
          padding: 12px;
          gap: 10px;
        }

        .vote-col {
          flex-direction: column-reverse;
          gap: 0;
          min-width: 32px;
        }

        .rank {
          width: auto;
          text-align: center;
          order: 2;
        }

        .vote-btns {
          display: contents;
        }

        .vote-btn {
          width: 32px;
          height: 28px;
          font-size: 12px;
        }

        .vote-btn.up { order: 3; }
        .vote-btn.down { order: 1; }

        .row-actions .desktop-act { display: none; }
        .row-actions .star-btn { display: none; }
        .act-btn.mobile-save {
          display: inline-flex;
          padding: 6px;
        }

        .dock {
          position: fixed;
          left: 0;
          right: 0;
          bottom: 0;
          border-radius: 0;
          border-left: 0;
          border-right: 0;
          border-bottom: 0;
          padding: 8px 12px;
        }

        .dock-title { display: none; }
        .dock-clear { display: none; }

        .shortcut-grid { grid-template-columns: 1fr; }
      }
    </style>
  </head>
  <body data-view="balanced">
    <div class="shell">
      <header class="masthead">
        <div class="masthead-left">
          <a class="brand" href="./">
            <span class="brand-mark" aria-hidden="true">P</span>
            <span>Paperboy</span>
          </a>
        </div>
        <div class="masthead-right">
          <label for="date-select" class="sr-only">Digest date</label>
          <select id="date-select" class="date-select" aria-label="Digest date"></select>
          <button type="button" id="shortcuts-btn" class="masthead-btn" aria-label="Keyboard shortcuts and appearance" title="Shortcuts &amp; fonts (?)">?</button>
          <button type="button" id="theme-toggle" class="masthead-btn icon-only" aria-label="Toggle dark mode" title="Toggle theme"></button>
          <a id="md-link" class="masthead-btn icon-only" aria-label="Markdown digest" title="Markdown digest" target="_blank" rel="noopener">
            <i class="ph ph-file-text" aria-hidden="true"></i>
          </a>
          <a id="gh-link" class="masthead-btn icon-only" aria-label="GitHub repository" title="GitHub repository" target="_blank" rel="noopener">
            <i class="ph ph-github-logo" aria-hidden="true"></i>
          </a>
        </div>
      </header>

      <main class="sheet">
        <div class="toolbar">
          <div role="tablist" aria-label="Feed views" class="scope-tabs">
            <button type="button" role="tab" id="tab-all" class="scope-tab" data-scope="all" aria-selected="true">
              <i class="ph ph-list" aria-hidden="true"></i>
              <span id="all-count-label">All (0)</span>
            </button>
            <button type="button" role="tab" id="tab-saved" class="scope-tab" data-scope="saved" aria-selected="false">
              <i class="ph ph-bookmark-simple" aria-hidden="true"></i>
              <span id="saved-count-label">Saved (0)</span>
            </button>
          </div>

          <div class="toolbar-right">
            <form role="search" onsubmit="return false;" class="search-box">
              <i class="ph ph-magnifying-glass" aria-hidden="true"></i>
              <input id="search" type="search" placeholder="Filter stories, domains..." aria-label="Search items" />
              <kbd>/</kbd>
            </form>

            <div class="density-tabs" role="tablist" aria-label="Digest view">
              <button type="button" role="tab" class="density-tab" data-view="compact" aria-selected="false">Compact</button>
              <button type="button" role="tab" class="density-tab" data-view="balanced" aria-selected="true">Balanced</button>
              <button type="button" role="tab" class="density-tab" data-view="detailed" aria-selected="false">Detailed</button>
            </div>
          </div>
        </div>

        <div class="filter-strip" id="filter-strip">
          <div class="filter-rows">
            <div class="filter-row"><span class="filter-label">Source</span><div id="source-pills" class="topic-pills" role="group" aria-label="Filter by source"></div></div>
            <div class="filter-row"><span class="filter-label">Topic</span><div id="topic-pills" class="topic-pills" role="group" aria-label="Filter by topic"></div></div>
          </div>
          <span id="visible-counter" class="visible-counter"></span>
        </div>

        <section id="weather-bar" class="weather-bar" hidden>
          <div class="weather-skeleton" aria-hidden="true">
            <span class="skel skel-left"></span>
            <span class="skel skel-right"></span>
          </div>
          <div class="weather-main">
            <i class="ph ph-sun" id="weather-icon" aria-hidden="true"></i>
            <span id="weather-temp" class="weather-temp"></span>
            <span id="weather-city" class="weather-city"></span>
            <span id="weather-desc" class="weather-desc"></span>
          </div>
          <div class="weather-details">
            <span id="weather-range"></span>
            <span id="weather-wind"></span>
            <span id="weather-precip"></span>
            <button id="weather-unit-toggle" type="button" class="weather-unit-btn">°C</button>
          </div>
        </section>

        <ol id="list" class="story-list"></ol>

        <div id="empty-state" class="empty" hidden>
          <p class="empty-title" id="empty-title">No stories match this filter</p>
          <p class="empty-sub" id="empty-sub">Clear your search query or switch back to all topics.</p>
        </div>

        <footer class="health-footer" id="health">
          <div class="health-summary" id="health-summary">
            <div class="health-summary-left" id="health-line"></div>
            <button type="button" class="health-toggle" id="health-toggle" aria-label="Toggle pipeline stats">
              <span>Stats</span>
              <i class="ph ph-caret-down" aria-hidden="true"></i>
            </button>
          </div>
          <div class="health-detail" id="health-detail"></div>
        </footer>

        <div id="ctx-menu" class="ctx-menu" hidden></div>
      </main>

      <aside id="bar" class="dock" aria-label="Queued feedback" hidden>
        <div class="dock-info">
          <span id="queue-badge" class="dock-badge">0</span>
          <div class="dock-text">
            <span id="queue-title" class="dock-title"></span>
            <span id="bar-summary" class="dock-sub"></span>
          </div>
        </div>
        <div class="dock-actions">
          <button type="button" id="clear-btn" class="dock-clear">Clear queue</button>
          <button type="button" id="send-feedback-btn" class="dock-send">
            <i class="ph ph-paper-plane-tilt ph-sm" aria-hidden="true"></i>
            <span id="send-feedback-label">Send feedback</span>
          </button>
        </div>
      </aside>
    </div>

    <dialog id="feedback-modal" aria-labelledby="feedback-modal-title">
      <div class="modal-inner">
        <div class="modal-head">
          <h2 id="feedback-modal-title" class="modal-title">GitHub Issue: paperboy-feedback</h2>
          <button type="button" class="modal-close" data-close-dialog="feedback-modal" aria-label="Close">
            <i class="ph ph-x ph-lg" aria-hidden="true"></i>
          </button>
        </div>
        <p class="modal-copy">
          Submitting opens one pre-filled issue in the repository. On the next run, Paperboy updates your taste profile and auto-closes it.
        </p>
        <pre id="feedback-payload" class="modal-pre"></pre>
        <div class="modal-actions">
          <button type="button" class="btn-secondary" data-close-dialog="feedback-modal">Cancel</button>
          <a id="submit-link" class="btn-primary" target="_blank" rel="noopener">Open GitHub Issue</a>
        </div>
      </div>
    </dialog>

    <dialog id="shortcuts-modal" aria-labelledby="shortcuts-modal-title">
      <div class="modal-inner">
        <div class="modal-head">
          <h2 id="shortcuts-modal-title" class="modal-title">Shortcuts &amp; Appearance</h2>
          <button type="button" class="modal-close" data-close-dialog="shortcuts-modal" aria-label="Close">
            <i class="ph ph-x ph-lg" aria-hidden="true"></i>
          </button>
        </div>
        <div class="shortcut-grid">
          <div class="shortcut-item"><span>Next / prev story</span><kbd>j / k</kbd></div>
          <div class="shortcut-item"><span>Open link</span><kbd>o / Enter</kbd></div>
          <div class="shortcut-item"><span>Open thread</span><kbd>c</kbd></div>
          <div class="shortcut-item"><span>Upvote / Downvote</span><kbd>u / d</kbd></div>
          <div class="shortcut-item"><span>Save / Star</span><kbd>b / s</kbd></div>
          <div class="shortcut-item"><span>Cycle density</span><kbd>v</kbd></div>
          <div class="shortcut-item"><span>Focus search</span><kbd>/</kbd></div>
          <div class="shortcut-item"><span>Toggle this panel</span><kbd>?</kbd></div>
        </div>
        <div class="pref-section">
          <div>
            <div class="pref-label">Fonts</div>
            <div class="pref-sub">System keeps zero external requests.</div>
          </div>
          <div class="font-toggle" role="group" aria-label="Font preference">
            <button type="button" data-fonts="system" aria-pressed="true">System</button>
            <button type="button" data-fonts="google" aria-pressed="false">Google Fonts</button>
          </div>
        </div>
        <div class="pref-section">
          <div>
            <div class="pref-label">Weather location</div>
            <div class="pref-sub">Stored only in this browser. Overrides <code>WEATHER_CITY</code>.</div>
          </div>
          <div class="weather-loc-controls">
            <input id="weather-city-input" type="text" placeholder="City name (e.g. Berlin)" aria-label="Weather city" />
            <button type="button" id="weather-city-save">Save</button>
            <button type="button" id="weather-geo-btn">Use my location</button>
            <button type="button" id="weather-loc-clear">Clear</button>
            <span id="weather-loc-status" class="weather-loc-status"></span>
          </div>
        </div>
      </div>
    </dialog>

    <script>
      const CONFIG = __PAPERBOY_CONFIG__;
      const VIEW_KEY = "paperboy_view";
      const VOTES_KEY = "paperboy_votes";
      const SAVED_KEY = "paperboy_saved";
      const SAVED_SYNC_KEY = "paperboy_saved_sync";
      const HIDDEN_KEY = "paperboy_hidden";
      const MUTES_KEY = "paperboy_mutes";
      const THEME_KEY = "paperboy_theme";
      const FONTS_KEY = "paperboy_fonts";
      const WEATHER_LOC_KEY = "paperboy_weather_loc";
      const GOOGLE_FONTS_URL = "https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;600&family=Mulish:wght@700&family=Spline+Sans+Mono:wght@500&display=swap";

      let digests = [];
      let health = null;
      let activeDate = "";
      let searchQuery = "";
      let scope = "all";
      let activeTopic = "all";
      let activeSource = "all";
      let focusIdx = -1;
      let visibleItems = [];

      const loadJson = (k, fallback) => {
        try { return JSON.parse(localStorage.getItem(k) || "") ?? fallback; } catch { return fallback; }
      };
      const saveJson = (k, v) => {
        try { localStorage.setItem(k, JSON.stringify(v)); } catch {}
      };
      const loadStr = (k) => {
        try { return localStorage.getItem(k) || ""; } catch { return ""; }
      };
      const saveStr = (k, v) => {
        try { localStorage.setItem(k, v); } catch {}
      };

      let votes = loadJson(VOTES_KEY, {});
      let saved = loadJson(SAVED_KEY, {});
      let savedSync = loadJson(SAVED_SYNC_KEY, { save: {}, unsave: [] });
      let hidden = loadJson(HIDDEN_KEY, {});
      let mutedDomains = loadJson(MUTES_KEY, []);
      let readItems = loadJson("pb_read", {});

      function phIcon(name, size = "") {
        const i = document.createElement("i");
        i.className = `ph ph-${name}${size ? " ph-" + size : ""}`;
        i.setAttribute("aria-hidden", "true");
        return i;
      }

      function phFillIcon(name, size = "") {
        const i = document.createElement("i");
        i.className = `ph-fill ph-${name}${size ? " ph-" + size : ""}`;
        i.setAttribute("aria-hidden", "true");
        return i;
      }

      const ICON_BOOKMARK = (filled) => filled ? phFillIcon("bookmark-simple") : phIcon("bookmark-simple");
      const ICON_STAR = (filled) => filled ? phFillIcon("star") : phIcon("star");
      const ICON_HIDE = () => phIcon("eye-slash");
      const ICON_MUTE = () => phIcon("prohibit");
      const ICON_SUN = () => phIcon("sun");
      const ICON_MOON = () => phIcon("moon");

      function effectiveTheme() {
        const stored = loadStr(THEME_KEY);
        if (stored === "light" || stored === "dark") return stored;
        return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
      }

      function applyTheme(theme) {
        if (theme === "light" || theme === "dark") {
          document.documentElement.dataset.theme = theme;
        }
        const btn = document.getElementById("theme-toggle");
        btn.replaceChildren(effectiveTheme() === "dark" ? ICON_SUN() : ICON_MOON());
      }

      function applyFonts(mode) {
        const chosen = mode === "google" ? "google" : "system";
        document.documentElement.dataset.fonts = chosen;
        document.querySelectorAll(".font-toggle button").forEach((b) => {
          b.setAttribute("aria-pressed", String(b.dataset.fonts === chosen));
        });
        if (chosen === "google" && !document.getElementById("paperboy-gfonts")) {
          const link = document.createElement("link");
          link.id = "paperboy-gfonts";
          link.rel = "stylesheet";
          link.href = GOOGLE_FONTS_URL;
          document.head.appendChild(link);
        }
        saveStr(FONTS_KEY, chosen);
      }

      function domainOf(url) {
        try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; }
      }

      function setView(view) {
        const chosen = ["compact", "balanced", "detailed"].includes(view) ? view : CONFIG.defaultView;
        document.body.dataset.view = chosen;
        document.querySelectorAll(".density-tab").forEach((btn) => {
          btn.setAttribute("aria-selected", String(btn.dataset.view === chosen));
        });
        saveStr(VIEW_KEY, chosen);
      }

      function setScope(next) {
        scope = next;
        focusIdx = -1;
        document.querySelectorAll(".scope-tab").forEach((btn) => {
          btn.setAttribute("aria-selected", String(btn.dataset.scope === scope));
        });
        renderItems();
      }

      function currentDigest() {
        return digests.find((d) => d.date === activeDate) || digests[0];
      }

      function buildFeedbackBody() {
        const lines = [`Paperboy feedback (${activeDate || "latest"}).`, ""];
        Object.values(votes).forEach((entry) => {
          const mark = entry.sentiment === "star" ? "★ Star" : entry.sentiment === "like" ? "▲ Like" : "▼ Dislike";
          lines.push(`### 1. [${entry.title}](${entry.url})`);
          lines.push(`\`${entry.source}\` · score ${entry.score} — ${entry.description || ""}`);
          lines.push(`- [x] ${mark} <!-- paperboy:item:${entry.id}:${entry.sentiment} -->`);
          lines.push("");
        });
        mutedDomains.forEach((dom) => {
          lines.push(`- [x] Mute domain \`${dom}\` <!-- paperboy:mute:domain:${dom} -->`);
        });
        Object.values(savedSync.save || {}).forEach((entry) => {
          const title = String(entry.title || "").replace(/\[/g, "\\[").replace(/\]/g, "\\]");
          lines.push(`- [x] Save [${title}](${entry.url}) \`${entry.source || "unknown"}\` <!-- paperboy:save:${entry.id} -->`);
        });
        (savedSync.unsave || []).forEach((id) => {
          lines.push(`- [x] Unsave <!-- paperboy:unsave:${id} -->`);
        });
        return lines.join("\n");
      }

      function buildFeedbackUrl() {
        const params = new URLSearchParams({
          title: `Paperboy Feedback — ${activeDate || "latest"}`,
          labels: CONFIG.feedbackLabel,
          body: buildFeedbackBody(),
        });
        return `https://github.com/${CONFIG.repo}/issues/new?${params.toString()}`;
      }

      function updateBar() {
        const entries = Object.values(votes);
        const stars = entries.filter((e) => e.sentiment === "star").length;
        const ups = entries.filter((e) => e.sentiment === "like").length;
        const downs = entries.filter((e) => e.sentiment === "dislike").length;
        const mutes = mutedDomains.length;
        const saveCount = Object.keys(savedSync.save || {}).length + (savedSync.unsave || []).length;
        const total = entries.length + mutes + saveCount;
        const bar = document.getElementById("bar");
        if (!total) {
          bar.hidden = true;
          return;
        }
        bar.hidden = false;
        document.getElementById("queue-badge").textContent = String(total);
        document.getElementById("queue-title").textContent = `${total} feedback action${total === 1 ? "" : "s"} queued`;
        const parts = [];
        if (stars) parts.push(`${stars} ★`);
        parts.push(`${ups} ▲`, `${downs} ▼`);
        if (mutes) parts.push(`${mutes} muted`);
        if (saveCount) parts.push(`${saveCount} saved`);
        document.getElementById("bar-summary").textContent = `${parts.join(" · ")} queued`;
        document.getElementById("send-feedback-label").textContent = `Send (${total})`;
      }

      function toggleVote(item, sentiment) {
        if (votes[item.id]?.sentiment === sentiment) delete votes[item.id];
        else votes[item.id] = {
          id: item.id, title: item.title, url: item.url, source: item.source,
          score: item.score, description: (item.description || "").slice(0, 140), sentiment,
        };
        saveJson(VOTES_KEY, votes);
        updateBar();
        renderItems();
      }

      function toggleStar(item) {
        toggleVote(item, "star");
      }

      function toggleSaved(item) {
        if (saved[item.id]) {
          delete saved[item.id];
          delete savedSync.save[item.id];
          if (!savedSync.unsave.includes(item.id)) savedSync.unsave.push(item.id);
        } else {
          saved[item.id] = item;
          savedSync.unsave = (savedSync.unsave || []).filter((id) => id !== item.id);
          savedSync.save[item.id] = {
            id: item.id,
            title: item.title,
            url: item.url,
            source: item.source || "unknown",
          };
        }
        saveJson(SAVED_KEY, saved);
        saveJson(SAVED_SYNC_KEY, savedSync);
        updateBar();
        renderItems();
      }

      function toggleHidden(item) {
        if (hidden[item.id]) delete hidden[item.id];
        else hidden[item.id] = true;
        saveJson(HIDDEN_KEY, hidden);
        renderItems();
      }

      function toggleMuteDomain(dom) {
        if (!dom) return;
        const idx = mutedDomains.indexOf(dom);
        if (idx >= 0) mutedDomains.splice(idx, 1);
        else mutedDomains.push(dom);
        saveJson(MUTES_KEY, mutedDomains);
        updateBar();
        renderItems();
      }

      function renderHealth() {
        const line = document.getElementById("health-line");
        const detail = document.getElementById("health-detail");
        const footer = document.getElementById("health");
        line.replaceChildren();
        detail.replaceChildren();
        if (!health || !health.sources) { footer.hidden = true; return; }
        footer.hidden = false;

        const sources = Object.entries(health.sources).sort((a, b) => b[1] - a[1]);
        const totalFetched = sources.reduce((s, [, v]) => s + v, 0);
        const kept = health.kept_fresh || 0;
        const errors = Object.keys(health.errors || {}).length;

        const summaryParts = [`${totalFetched} fetched`, `${kept} kept`];
        if (health.collapsed_dupes) summaryParts.push(`${health.collapsed_dupes} dupes`);
        if (health.dropped_stale) summaryParts.push(`${health.dropped_stale} stale`);
        if (errors) summaryParts.push(`${errors} error${errors > 1 ? "s" : ""}`);

        const summarySpan = document.createElement("span");
        summarySpan.textContent = summaryParts.join(" · ");
        if (errors) { const errSpan = document.createElement("span"); errSpan.className = "health-err"; errSpan.textContent = ` (${errors} source error${errors > 1 ? "s" : ""})`; summarySpan.appendChild(errSpan); }
        line.appendChild(summarySpan);

        const maxVal = Math.max(...sources.map(([, v]) => v), 1);
        const bars = document.createElement("div");
        bars.className = "health-bars";
        sources.forEach(([name, count]) => {
          const row = document.createElement("div");
          row.className = "health-bar-row";
          const lbl = document.createElement("span");
          lbl.className = "health-bar-label";
          lbl.textContent = SOURCE_LABELS[name] || name;
          const track = document.createElement("div");
          track.className = "health-bar-track";
          const fill = document.createElement("div");
          fill.className = "health-bar-fill";
          fill.style.width = `${(count / maxVal) * 100}%`;
          track.appendChild(fill);
          const cnt = document.createElement("span");
          cnt.className = "health-bar-count";
          cnt.textContent = String(count);
          row.append(lbl, track, cnt);
          bars.appendChild(row);
        });
        detail.appendChild(bars);

        const meta = document.createElement("div");
        meta.className = "health-meta";
        const stats = [
          ["Fetched", totalFetched],
          ["Kept (fresh)", kept],
          ["Stale dropped", health.dropped_stale || 0],
          ["Dupes collapsed", health.collapsed_dupes || 0],
          ["Muted dropped", health.dropped_muted || 0],
        ];
        stats.forEach(([label, val]) => {
          if (!val) return;
          const s = document.createElement("span");
          s.className = "health-stat";
          s.textContent = `${label}: `;
          const b = document.createElement("b");
          b.textContent = val;
          s.appendChild(b);
          meta.appendChild(s);
        });
        if (errors) {
          Object.entries(health.errors).forEach(([src, msg]) => {
            const s = document.createElement("span");
            s.className = "health-err";
            s.textContent = `${src}: ${msg}`;
            meta.appendChild(s);
          });
        }
        if (health.updated_at) {
          const s = document.createElement("span");
          s.className = "health-stat";
          const d = new Date(health.updated_at);
          s.textContent = `Updated: ${d.toLocaleString()}`;
          meta.appendChild(s);
        }
        detail.appendChild(meta);
      }

      const WMO_CODES = {
        0: ["Clear sky", "sun"],
        1: ["Partly cloudy", "cloud-sun"],
        2: ["Cloudy", "cloud"],
        3: ["Overcast", "cloud"],
        45: ["Fog", "cloud-fog"],
        48: ["Rime fog", "cloud-fog"],
        51: ["Light drizzle", "cloud-rain"],
        53: ["Drizzle", "cloud-rain"],
        55: ["Dense drizzle", "cloud-rain"],
        61: ["Light rain", "cloud-rain"],
        63: ["Rain", "cloud-rain"],
        65: ["Heavy rain", "cloud-rain"],
        71: ["Light snow", "cloud-snow"],
        73: ["Snow", "cloud-snow"],
        75: ["Heavy snow", "cloud-snow"],
        80: ["Rain showers", "cloud-rain"],
        81: ["Rain showers", "cloud-rain"],
        82: ["Heavy showers", "cloud-rain"],
        95: ["Thunderstorm", "cloud-lightning"],
      };

      let weatherCelsius = true;
      let weatherData = null;

      function setWeatherStatus(msg) {
        const el = document.getElementById("weather-loc-status");
        if (el) el.textContent = msg || "";
      }

      async function fetchWeatherByCoords(lat, lon, label) {
        const bar = document.getElementById("weather-bar");
        bar.hidden = false;
        bar.classList.add("is-loading");
        try {
          const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation&daily=temperature_2m_max,temperature_2m_min&timezone=auto&forecast_days=1`;
          const resp = await fetch(url);
          weatherData = await resp.json();
          weatherData._city = label;
          renderWeather();
          return true;
        } catch {
          bar.classList.remove("is-loading");
          bar.hidden = true;
          return false;
        }
      }

      async function loadWeather() {
        const bar = document.getElementById("weather-bar");
        const input = document.getElementById("weather-city-input");
        const localLoc = loadJson(WEATHER_LOC_KEY, null);
        if (localLoc && typeof localLoc.lat === "number" && typeof localLoc.lon === "number") {
          setWeatherStatus(`Using browser location (${localLoc.label || "Local"}).`);
          await fetchWeatherByCoords(localLoc.lat, localLoc.lon, localLoc.label || "Local");
          return;
        }
        const city = (localLoc && localLoc.city) || CONFIG.weatherCity;
        if (input && localLoc && localLoc.city) input.value = localLoc.city;
        if (!city) {
          bar.classList.remove("is-loading");
          bar.hidden = true;
          setWeatherStatus("No city set.");
          return;
        }
        bar.hidden = false;
        bar.classList.add("is-loading");
        try {
          const geoResp = await fetch(`https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(city)}&count=1&language=en`);
          const geo = await geoResp.json();
          const loc = (geo.results || [])[0];
          if (!loc) {
            bar.classList.remove("is-loading");
            bar.hidden = true;
            setWeatherStatus(`City not found: ${city}`);
            return;
          }
          setWeatherStatus(localLoc && localLoc.city ? `Saved locally: ${loc.name}` : `Using default: ${loc.name}`);
          await fetchWeatherByCoords(loc.latitude, loc.longitude, loc.name);
        } catch {
          bar.classList.remove("is-loading");
          bar.hidden = true;
        }
      }

      function renderWeather() {
        if (!weatherData?.current) return;
        const bar = document.getElementById("weather-bar");
        bar.classList.remove("is-loading");
        bar.hidden = false;
        const cur = weatherData.current;
        const daily = weatherData.daily || {};
        const code = cur.weather_code ?? 0;
        const wmo = WMO_CODES[code] || WMO_CODES[0];
        const desc = wmo[0];
        const iconName = wmo[1];

        const iconEl = document.getElementById("weather-icon");
        iconEl.className = `ph ph-${iconName}`;
        document.getElementById("weather-city").textContent = weatherData._city;
        document.getElementById("weather-desc").textContent = desc;
        updateWeatherValues();
      }

      document.getElementById("weather-unit-toggle").addEventListener("click", () => {
        if (!weatherData?.current) return;
        weatherCelsius = !weatherCelsius;
        updateWeatherValues();
      });

      document.getElementById("weather-city-save").addEventListener("click", () => {
        const val = (document.getElementById("weather-city-input").value || "").trim();
        if (!val) {
          setWeatherStatus("Enter a city name first.");
          return;
        }
        saveJson(WEATHER_LOC_KEY, { city: val });
        loadWeather();
      });

      document.getElementById("weather-geo-btn").addEventListener("click", () => {
        if (!navigator.geolocation) {
          setWeatherStatus("Geolocation is not supported by this browser.");
          return;
        }
        setWeatherStatus("Requesting location…");
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            const loc = {
              lat: Number(pos.coords.latitude.toFixed(2)),
              lon: Number(pos.coords.longitude.toFixed(2)),
              label: "Local",
            };
            saveJson(WEATHER_LOC_KEY, loc);
            document.getElementById("weather-city-input").value = "";
            loadWeather();
          },
          () => setWeatherStatus("Location permission denied or unavailable."),
          { timeout: 10000 }
        );
      });

      document.getElementById("weather-loc-clear").addEventListener("click", () => {
        try { localStorage.removeItem(WEATHER_LOC_KEY); } catch {}
        document.getElementById("weather-city-input").value = "";
        loadWeather();
      });

      function updateWeatherValues() {
        const cur = weatherData.current;
        const daily = weatherData.daily || {};
        const toF = (c) => Math.round(c * 9 / 5 + 32);
        const fmt = (c) => weatherCelsius ? `${Math.round(c)}°C` : `${toF(c)}°F`;
        document.getElementById("weather-temp").textContent = fmt(cur.temperature_2m);
        const hi = daily.temperature_2m_max?.[0];
        const lo = daily.temperature_2m_min?.[0];
        document.getElementById("weather-range").textContent = hi != null ? `H ${fmt(hi)} / L ${fmt(lo)}` : "";
        const wind = cur.wind_speed_10m;
        document.getElementById("weather-wind").textContent = weatherCelsius ? `Wind ${Math.round(wind)} km/h` : `Wind ${Math.round(wind * 0.621)} mph`;
        const precip = cur.precipitation;
        document.getElementById("weather-precip").textContent = precip != null ? `Precip ${precip} mm` : "";
        document.getElementById("weather-unit-toggle").textContent = weatherCelsius ? "°C" : "°F";
      }

      const SOURCE_LABELS = {
        hacker_news: "HN",
        github: "GitHub",
        github_starred: "Starred",
        mastodon: "Mastodon",
        bluesky: "Bluesky",
        rss: "RSS",
        reddit: "Reddit",
        x: "X",
        youtube: "YouTube",
        telegram: "Telegram",
      };

      function renderSourcePills(items) {
        const container = document.getElementById("source-pills");
        container.replaceChildren();
        const counts = new Map();
        items.forEach((item) => {
          const src = (item.source || "").split(":")[0];
          if (src) counts.set(src, (counts.get(src) || 0) + 1);
        });
        if (counts.size < 2) { container.hidden = true; return; }
        container.hidden = false;
        const sorted = Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);

        [["all", items.length], ...sorted].forEach(([src, count]) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "topic-pill source-pill";
          const label = src === "all" ? "all" : (SOURCE_LABELS[src] || src);
          btn.textContent = `${label} ${count}`;
          btn.setAttribute("aria-pressed", String(src === activeSource));
          btn.addEventListener("click", () => {
            activeSource = src;
            focusIdx = -1;
            renderItems();
          });
          container.appendChild(btn);
        });
      }

      function renderTopicPills(items) {
        const container = document.getElementById("topic-pills");
        container.replaceChildren();
        const counts = new Map();
        items.forEach((item) => {
          (item.tags || []).forEach((tag) => {
            const key = String(tag).trim().toLowerCase();
            if (key) counts.set(key, (counts.get(key) || 0) + 1);
          });
        });
        const topTags = Array.from(counts.entries())
          .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
          .slice(0, 8)
          .map(([tag]) => tag);

        if (activeTopic !== "all" && !topTags.includes(activeTopic)) {
          activeTopic = "all";
        }

        ["all", ...topTags].forEach((tag) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "topic-pill";
          btn.textContent = tag;
          btn.setAttribute("aria-pressed", String(tag === activeTopic));
          btn.addEventListener("click", () => {
            activeTopic = tag;
            focusIdx = -1;
            renderItems();
          });
          container.appendChild(btn);
        });
      }

      function renderItems() {
        const list = document.getElementById("list");
        const empty = document.getElementById("empty-state");
        list.replaceChildren();

        const digestItems = currentDigest()?.items || [];
        const savedList = Object.values(saved);
        document.getElementById("all-count-label").textContent = `All (${digestItems.length})`;
        document.getElementById("saved-count-label").textContent = `Saved (${savedList.length})`;

        let pool = digestItems;
        if (scope === "saved") pool = savedList;

        renderSourcePills(pool);
        renderTopicPills(pool);

        const q = searchQuery.trim().toLowerCase();
        visibleItems = pool.filter((item) => {
          if (scope === "all" && hidden[item.id]) return false;
          if (activeSource !== "all") {
            const src = (item.source || "").split(":")[0];
            if (src !== activeSource) return false;
          }
          if (activeTopic !== "all") {
            const tags = (item.tags || []).map((t) => String(t).toLowerCase());
            if (!tags.includes(activeTopic)) return false;
          }
          if (!q) return true;
          const hay = `${item.title} ${item.url} ${item.source} ${item.description || ""} ${(item.tags || []).join(" ")}`.toLowerCase();
          return hay.includes(q);
        });

        document.getElementById("visible-counter").textContent = `Showing ${visibleItems.length} of ${pool.length}`;

        if (focusIdx >= visibleItems.length) focusIdx = visibleItems.length - 1;
        if (!visibleItems.length) {
          empty.hidden = false;
          document.getElementById("empty-title").textContent =
            scope === "saved" ? "No saved items yet" :
            "No stories match this filter";
          document.getElementById("empty-sub").textContent =
            scope === "saved" ? "Bookmark stories to read them later here." :
            "Clear your search query or switch back to all topics.";
          return;
        }
        empty.hidden = true;

        visibleItems.forEach((item, idx) => {
          const row = document.createElement("li");
          row.className = "story-row" + (idx === focusIdx ? " focused" : "") + (hidden[item.id] ? " is-hidden" : "") + (readItems[item.id] ? " is-read" : "");
          row.dataset.id = item.id;

          const voteCol = document.createElement("div");
          voteCol.className = "vote-col";

          const rank = document.createElement("span");
          rank.className = "rank";
          rank.textContent = String(item.rank || idx + 1);

          const voteBtns = document.createElement("div");
          voteBtns.className = "vote-btns";
          const current = votes[item.id]?.sentiment || "";

          const upBtn = document.createElement("button");
          upBtn.type = "button";
          upBtn.className = "vote-btn up";
          upBtn.appendChild(phIcon("caret-up", "sm"));
          upBtn.setAttribute("aria-label", `Upvote ${item.title}`);
          upBtn.setAttribute("aria-pressed", String(current === "like"));
          upBtn.addEventListener("click", () => toggleVote(item, "like"));

          const downBtn = document.createElement("button");
          downBtn.type = "button";
          downBtn.className = "vote-btn down";
          downBtn.appendChild(phIcon("caret-down", "sm"));
          downBtn.setAttribute("aria-label", `Downvote ${item.title}`);
          downBtn.setAttribute("aria-pressed", String(current === "dislike"));
          downBtn.addEventListener("click", () => toggleVote(item, "dislike"));

          voteBtns.append(upBtn, downBtn);
          voteCol.append(rank, voteBtns);

          const body = document.createElement("div");
          body.className = "story-body";

          const titleLine = document.createElement("div");
          titleLine.className = "title-line";
          const link = document.createElement("a");
          link.className = "item-link title-link";
          link.href = item.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = item.title;
          link.addEventListener("click", () => {
            readItems[item.id] = true;
            saveStr("pb_read", JSON.stringify(readItems));
            row.classList.add("is-read");
          });
          titleLine.appendChild(link);

          const dom = domainOf(item.url);
          if (dom) {
            const domSpan = document.createElement("span");
            domSpan.className = "domain";
            domSpan.textContent = `(${dom})`;
            titleLine.appendChild(domSpan);
          }
          body.appendChild(titleLine);

          const sub = document.createElement("div");
          sub.className = "subline";
          sub.append(`${item.score} pts · ${item.source}`);
          if (item.discussion_url && item.discussion_url !== item.url) {
            sub.append(" · ");
            const srcLink = document.createElement("a");
            srcLink.href = item.discussion_url;
            srcLink.target = "_blank";
            srcLink.rel = "noopener noreferrer";
            srcLink.textContent = item.source === "hacker_news" ? "hn comments" : "source thread";
            sub.appendChild(srcLink);
          }
          body.appendChild(sub);

          if (item.description) {
            const desc = document.createElement("p");
            desc.className = "desc";
            desc.textContent = item.description;
            body.appendChild(desc);
          }
          if (item.reason) {
            const reason = document.createElement("p");
            reason.className = "reason";
            reason.textContent = item.reason;
            body.appendChild(reason);
          }

          const actions = document.createElement("div");
          actions.className = "row-actions";

          const isStarred = votes[item.id]?.sentiment === "star";
          const starBtn = document.createElement("button");
          starBtn.type = "button";
          starBtn.className = "act-btn star-btn";
          starBtn.setAttribute("aria-label", isStarred ? "Unstar" : "Star — very interested");
          starBtn.setAttribute("aria-pressed", String(isStarred));
          starBtn.append(ICON_STAR(isStarred), isStarred ? "Starred" : "Star");
          starBtn.addEventListener("click", () => toggleStar(item));

          const isSaved = Boolean(saved[item.id]);
          const saveBtn = document.createElement("button");
          saveBtn.type = "button";
          saveBtn.className = "act-btn desktop-act";
          saveBtn.setAttribute("aria-pressed", String(isSaved));
          saveBtn.append(ICON_BOOKMARK(isSaved), isSaved ? "Saved" : "Save");
          saveBtn.addEventListener("click", () => toggleSaved(item));

          const mobileSave = document.createElement("button");
          mobileSave.type = "button";
          mobileSave.className = "act-btn mobile-save";
          mobileSave.setAttribute("aria-label", isSaved ? "Remove bookmark" : "Save story");
          mobileSave.setAttribute("aria-pressed", String(isSaved));
          mobileSave.appendChild(ICON_BOOKMARK(isSaved));
          mobileSave.addEventListener("click", () => toggleSaved(item));

          actions.append(starBtn, saveBtn, mobileSave);

          if (readItems[item.id]) row.classList.add("is-read");

          if (dom) {
            row.addEventListener("contextmenu", (ev) => {
              ev.preventDefault();
              showContextMenu(ev.clientX, ev.clientY, item, dom);
            });
          }

          row.append(voteCol, body, actions);
          list.appendChild(row);
        });
      }

      function buildResearchIssueUrl(item) {
        const title = `Research: ${item.title}`.slice(0, 120);
        const lines = [
          `Please research this item and write a concise summary:`,
          ``,
          `- **Title:** ${item.title}`,
          `- **URL:** ${item.url}`,
          `- **Source:** \`${item.source}\``,
        ];
        if (item.discussion_url && item.discussion_url !== item.url) {
          lines.push(`- **Discussion:** ${item.discussion_url}`);
        }
        if (item.description) {
          lines.push(``, `> ${item.description}`);
        }
        lines.push(
          ``,
          `Questions to answer:`,
          `1. How does it work, and what problem does it solve?`,
          `2. What are the main alternatives and trade-offs?`,
          `3. Is it worth trying or tracking?`
        );
        const params = new URLSearchParams({
          labels: "paperboy-research",
          title,
          body: lines.join("\n"),
        });
        return `https://github.com/${CONFIG.repo}/issues/new?${params.toString()}`;
      }

      const ctxMenu = document.getElementById("ctx-menu");

      function showContextMenu(x, y, item, dom) {
        ctxMenu.replaceChildren();
        const isMuted = mutedDomains.includes(dom);
        const isHidden = Boolean(hidden[item.id]);

        const agentItem = document.createElement("a");
        agentItem.className = "ctx-menu-item";
        agentItem.href = buildResearchIssueUrl(item);
        agentItem.target = "_blank";
        agentItem.rel = "noopener noreferrer";
        agentItem.style.textDecoration = "none";
        agentItem.append(phIcon("robot"), "Ask Agent");
        agentItem.addEventListener("click", () => { ctxMenu.hidden = true; });

        const muteItem = document.createElement("button");
        muteItem.className = "ctx-menu-item";
        muteItem.append(phIcon("prohibit"), isMuted ? `Unmute ${dom}` : `Mute ${dom}`);
        muteItem.addEventListener("click", () => { toggleMuteDomain(dom); ctxMenu.hidden = true; });

        const hideItem = document.createElement("button");
        hideItem.className = "ctx-menu-item";
        hideItem.append(phIcon("eye-slash"), isHidden ? "Unhide" : "Hide");
        hideItem.addEventListener("click", () => { toggleHidden(item); ctxMenu.hidden = true; });

        ctxMenu.append(agentItem, hideItem, muteItem);

        const vw = window.innerWidth, vh = window.innerHeight;
        ctxMenu.hidden = false;
        const rect = ctxMenu.getBoundingClientRect();
        ctxMenu.style.left = `${Math.min(x, vw - rect.width - 8)}px`;
        ctxMenu.style.top = `${Math.min(y, vh - rect.height - 8)}px`;
      }

      document.addEventListener("click", (ev) => {
        if (!ctxMenu.contains(ev.target)) ctxMenu.hidden = true;
      });
      document.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape") ctxMenu.hidden = true;
      });

      document.querySelectorAll(".scope-tab").forEach((btn) => {
        btn.addEventListener("click", () => setScope(btn.dataset.scope));
      });
      document.querySelectorAll(".density-tab").forEach((btn) => {
        btn.addEventListener("click", () => setView(btn.dataset.view));
      });
      document.querySelectorAll(".font-toggle button").forEach((btn) => {
        btn.addEventListener("click", () => applyFonts(btn.dataset.fonts));
      });
      document.querySelectorAll("[data-close-dialog]").forEach((btn) => {
        btn.addEventListener("click", () => document.getElementById(btn.dataset.closeDialog)?.close());
      });

      document.getElementById("health-summary").addEventListener("click", () => {
        const footer = document.getElementById("health");
        footer.toggleAttribute("open");
      });

      document.getElementById("theme-toggle").addEventListener("click", () => {
        const next = effectiveTheme() === "dark" ? "light" : "dark";
        saveStr(THEME_KEY, next);
        applyTheme(next);
      });

      document.getElementById("shortcuts-btn").addEventListener("click", () => {
        document.getElementById("shortcuts-modal").showModal();
      });

      document.getElementById("send-feedback-btn").addEventListener("click", () => {
        document.getElementById("feedback-payload").textContent = buildFeedbackBody();
        document.getElementById("submit-link").href = buildFeedbackUrl();
        document.getElementById("feedback-modal").showModal();
      });

      document.getElementById("clear-btn").addEventListener("click", () => {
        votes = {};
        mutedDomains = [];
        savedSync = { save: {}, unsave: [] };
        saveJson(VOTES_KEY, votes);
        saveJson(MUTES_KEY, mutedDomains);
        saveJson(SAVED_SYNC_KEY, savedSync);
        updateBar();
        renderItems();
      });

      document.getElementById("date-select").addEventListener("change", (ev) => {
        activeDate = ev.target.value;
        activeTopic = "all";
        activeSource = "all";
        setScope("all");
      });

      document.getElementById("search").addEventListener("input", (ev) => {
        searchQuery = ev.target.value;
        focusIdx = -1;
        renderItems();
      });

      document.addEventListener("keydown", (ev) => {
        const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
        if (ev.key === "Escape") {
          if (inInput) document.activeElement.blur();
          if (searchQuery) {
            searchQuery = "";
            document.getElementById("search").value = "";
            renderItems();
          }
          return;
        }
        if (inInput) return;
        if (ev.key === "/") {
          ev.preventDefault();
          document.getElementById("search").focus();
          return;
        }
        if (ev.key === "?") {
          const dlg = document.getElementById("shortcuts-modal");
          if (dlg.open) dlg.close(); else dlg.showModal();
          return;
        }
        if (ev.key === "v") {
          const order = ["compact", "balanced", "detailed"];
          const cur = document.body.dataset.view || CONFIG.defaultView;
          setView(order[(order.indexOf(cur) + 1) % order.length]);
          return;
        }
        if (!visibleItems.length) return;
        if (ev.key === "j") {
          focusIdx = Math.min(visibleItems.length - 1, focusIdx + 1);
          renderItems();
          document.querySelector(".story-row.focused")?.scrollIntoView({ block: "nearest" });
        } else if (ev.key === "k") {
          focusIdx = Math.max(0, focusIdx - 1);
          renderItems();
          document.querySelector(".story-row.focused")?.scrollIntoView({ block: "nearest" });
        } else if (focusIdx >= 0) {
          const item = visibleItems[focusIdx];
          if (ev.key === "o" || ev.key === "Enter") {
            readItems[item.id] = true;
            saveStr("pb_read", JSON.stringify(readItems));
            document.querySelector(`.story-row[data-id="${item.id}"]`)?.classList.add("is-read");
            window.open(item.url, "_blank", "noopener");
          }
          else if (ev.key === "c" && item.discussion_url) window.open(item.discussion_url, "_blank", "noopener");
          else if (ev.key === "u") toggleVote(item, "like");
          else if (ev.key === "d") toggleVote(item, "dislike");
          else if (ev.key === "b") toggleSaved(item);
          else if (ev.key === "s") toggleStar(item);
        }
      });

      applyTheme(loadStr(THEME_KEY));
      applyFonts(loadStr(FONTS_KEY) || "system");
      setView(loadStr(VIEW_KEY) || CONFIG.defaultView);
      if (CONFIG.repo) {
        document.getElementById("gh-link").href = `https://github.com/${CONFIG.repo}`;
        document.getElementById("md-link").href = `https://github.com/${CONFIG.repo}/blob/paperboy-state/digests/`;
      }
      updateBar();
      loadWeather();

      fetch(`digests.json?v=${Date.now()}`)
        .then((r) => r.json())
        .then((data) => {
          if (Array.isArray(data)) {
            digests = data;
          } else if (data && Array.isArray(data.digests)) {
            digests = data.digests;
            health = data.health || null;
            if (data.saved && typeof data.saved === "object") {
              Object.entries(data.saved).forEach(([id, entry]) => {
                if (!saved[id] && !(savedSync.unsave || []).includes(id)) {
                  saved[id] = entry;
                }
              });
              saveJson(SAVED_KEY, saved);
            }
          }
          const select = document.getElementById("date-select");
          select.replaceChildren();
          for (const d of digests) {
            const opt = document.createElement("option");
            opt.value = d.date;
            opt.textContent = `${d.date} (${d.items.length})`;
            select.appendChild(opt);
          }
          activeDate = digests[0]?.date || "";
          renderHealth();
          renderItems();
        })
        .catch(() => renderItems());
    </script>
  </body>
</html>
"""


def render_atom_feed(
    history: list[dict],
    repo: str,
    reader_url: str | None = None,
    max_entries: int = 50,
) -> str:
    """Render an Atom 1.0 XML feed from recent digest history."""
    base_url = reader_url
    if not base_url and "/" in repo:
        owner, name = repo.split("/", 1)
        base_url = f"https://{owner.lower()}.github.io/{name}/"
    base_url = base_url or "https://example.com/"

    latest_date = str(history[0].get("date", "")) if history else ""
    updated = f"{latest_date}T06:00:00Z" if latest_date else datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom">',
        "  <title>Paperboy Daily Digest</title>",
        f'  <id>{_html.escape(base_url, quote=True)}feed.xml</id>',
        f'  <link href="{_html.escape(base_url, quote=True)}" rel="alternate"/>',
        f'  <link href="{_html.escape(base_url, quote=True)}feed.xml" rel="self"/>',
        f"  <updated>{_html.escape(updated)}</updated>",
    ]

    entries_written = 0
    for digest in history:
        day = str(digest.get("date", ""))
        entry_updated = f"{day}T06:00:00Z" if day else updated
        for item in digest.get("items") or []:
            if entries_written >= max_entries:
                break
            item_id = _html.escape(str(item.get("id", "")), quote=True)
            title = _html.escape(str(item.get("title", "Untitled")))
            url = _html.escape(str(item.get("url", base_url)), quote=True)
            source = _html.escape(str(item.get("source", "unknown")))
            score = item.get("score", "")
            desc = _html.escape(str(item.get("description", "")))
            summary = f"[{source} · score {score}] {desc}".strip()
            lines.extend([
                "  <entry>",
                f"    <title>{title}</title>",
                f'    <id>urn:paperboy:{item_id}:{_html.escape(day, quote=True)}</id>',
                f'    <link href="{url}"/>',
                f"    <updated>{_html.escape(entry_updated)}</updated>",
                f"    <summary>{summary}</summary>",
                "  </entry>",
            ])
            entries_written += 1
        if entries_written >= max_entries:
            break

    lines.append("</feed>")
    return "\n".join(lines) + "\n"


def _build_manifest() -> dict:
    """Build a minimal installable PWA manifest."""
    icon_svg = (
        "data:image/svg+xml,"
        "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 192 192'%3E"
        "%3Crect width='192' height='192' rx='32' fill='%23261812' stroke='%23ffb596' stroke-width='8'/%3E"
        "%3Ctext x='96' y='128' text-anchor='middle' font-family='system-ui' font-weight='700' font-size='104' fill='%23ffb596'%3EP%3C/text%3E"
        "%3C/svg%3E"
    )
    return {
        "name": "Paperboy",
        "short_name": "Paperboy",
        "description": "Personal daily news, project, and repository curator.",
        "start_url": "./",
        "display": "standalone",
        "background_color": "#1d100a",
        "theme_color": "#362620",
        "icons": [
            {
                "src": icon_svg,
                "sizes": "192x192 512x512",
                "type": "image/svg+xml",
                "purpose": "any",
            }
        ],
    }


def build_site(
    site_dir: Path,
    history: list[dict],
    repo: str,
    feedback_label: str = "paperboy-feedback",
    default_view: str = "balanced",
    health: dict | None = None,
    weather_city: str | None = None,
    saved: dict[str, dict] | None = None,
) -> None:
    """Write static GitHub Pages reader files (index.html, digests.json, feed.xml, manifest.json)."""
    site_dir.mkdir(parents=True, exist_ok=True)
    cfg_dict: dict = {
        "repo": repo,
        "feedbackLabel": feedback_label,
        "defaultView": default_view,
    }
    if weather_city:
        cfg_dict["weatherCity"] = weather_city
    config_json = json.dumps(cfg_dict).replace("</", r"<\/")
    (site_dir / "index.html").write_text(
        _INDEX_HTML.replace("__PAPERBOY_CONFIG__", config_json),
        encoding="utf-8",
    )
    if health is not None or saved is not None:
        payload: dict | list = {"digests": history, "health": health or {}}
        if saved is not None:
            payload["saved"] = saved
    else:
        payload = history
    (site_dir / "digests.json").write_text(
        json.dumps(payload, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (site_dir / "feed.xml").write_text(
        render_atom_feed(history, repo=repo),
        encoding="utf-8",
    )
    (site_dir / "manifest.json").write_text(
        json.dumps(_build_manifest(), indent=2) + "\n",
        encoding="utf-8",
    )
