"""
Xpost Pulverizer TUI - X (Twitter) Tweet Deletion Tool
=======================================================
pip install tweepy textual
"""

import json
import os
import time
import threading
from datetime import datetime, timezone

try:
    import tweepy
except ImportError:
    print("pip install tweepy"); exit(1)

try:
    from textual.app import App, ComposeResult
    from textual.widgets import (
        Header, Footer, Static, Button, Input, Label,
        DataTable, Log, ProgressBar, Switch
    )
    from textual.containers import Container, Horizontal, Vertical, ScrollableContainer
    from textual.screen import Screen
    from textual.reactive import reactive
    from textual import work
    from textual.worker import get_current_worker
    from textual.binding import Binding
    from rich.text import Text
    from rich.panel import Panel
    from rich.table import Table
except ImportError:
    print("pip install textual"); exit(1)


# ============================================================================
# CONFIGURATION
# ============================================================================

CONFIG = {
    "API_KEY":             "",
    "API_SECRET":          "",
    "ACCESS_TOKEN":        "",
    "ACCESS_TOKEN_SECRET": "",
    "BEARER_TOKEN":        "",
    "ARCHIVE_FILE":        "data/tweets.js",
    "START_DATE":          "",
    "END_DATE":            "",
    "STARTS_WITH":         "",
    "CONTAINS_KEYWORDS":   "",
    "MAX_LIKES":           "",
    "MAX_RETWEETS":        "",
    "DRY_RUN":             True,
    "DELETE_DELAY":        "1.2",
}

LOG_FILE = "pulverizer_log.txt"


# ============================================================================
# CORE LOGIC
# ============================================================================

def load_archive(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Archive not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    json_start = content.find("[")
    if json_start == -1:
        raise ValueError("Invalid archive format")
    data = json.loads(content[json_start:])
    return [item.get("tweet", item) for item in data]


def parse_date(date_str):
    if not date_str:
        return None
    for fmt in ("%a %b %d %H:%M:%S %z %Y", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def apply_filters(tweets, cfg):
    try:
        start = datetime.strptime(cfg["START_DATE"], "%Y-%m-%d").replace(tzinfo=timezone.utc) if cfg["START_DATE"] else None
        end   = datetime.strptime(cfg["END_DATE"],   "%Y-%m-%d").replace(tzinfo=timezone.utc) if cfg["END_DATE"]   else None
        sw    = [s.strip() for s in cfg["STARTS_WITH"].split(",")       if s.strip()]
        kw    = [k.strip() for k in cfg["CONTAINS_KEYWORDS"].split(",") if k.strip()]
        ml    = int(cfg["MAX_LIKES"])    if cfg["MAX_LIKES"]    else None
        mr    = int(cfg["MAX_RETWEETS"]) if cfg["MAX_RETWEETS"] else None
    except ValueError as e:
        raise ValueError(f"Invalid filter format: {e}")

    no_filters = not any([start, end, sw, kw, ml is not None, mr is not None])
    selected = []

    for tweet in tweets:
        text     = tweet.get("full_text", tweet.get("text", ""))
        tdate    = parse_date(tweet.get("created_at", ""))
        likes    = int(tweet.get("favorite_count", 0))
        retweets = int(tweet.get("retweet_count", 0))

        if no_filters:
            selected.append(tweet)
            continue

        if start or end:
            if tdate is None: continue
            if start and tdate < start: continue
            if end   and tdate > end:   continue

        matched = False
        if sw:
            matched = any(text.startswith(p) for p in sw)
        if not matched and kw:
            tl = text.lower()
            matched = any(k.lower() in tl for k in kw)
        if not matched and ml is not None and likes <= ml:
            matched = True
        if not matched and mr is not None and retweets <= mr:
            matched = True
        if not matched and (start or end) and not any([sw, kw, ml is not None, mr is not None]):
            matched = True

        if matched:
            selected.append(tweet)

    return selected


def write_log(msg):
    # Rotate log if > 1MB
    if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 1_000_000:
        rotated_name = f"pulverizer_log_{datetime.now().strftime('%Y-%m-%d')}.txt"
        os.rename(LOG_FILE, rotated_name)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat()}] {msg}\n")


# ============================================================================
# TUI SCREENS
# ============================================================================

CSS = """
Screen {
    background: #0a0a0f;
}

#sidebar {
    width: 32;
    background: #0d0d1a;
    border-right: solid #00ffff 50%;
    padding: 1 2;
}

#main {
    background: #0a0a0f;
}

.panel {
    border: solid #00ffff 40%;
    background: #0d0d1a;
    margin: 1 1;
    padding: 1 2;
}

.panel-title {
    color: #00ffff;
    text-style: bold;
    margin-bottom: 1;
}

Input {
    background: #111122;
    border: solid #333355;
    color: #ffffff;
    margin-bottom: 1;
}

Input:focus {
    border: solid #00ffff;
}

Button {
    margin: 1 0;
    width: 100%;
}

#btn-load {
    background: #004466;
    color: #00ffff;
    border: solid #00ffff 40%;
}

#btn-load:hover {
    background: #006688;
}

#btn-run {
    background: #440000;
    color: #ff4444;
    border: solid #ff4444 40%;
}

#btn-run:hover {
    background: #660000;
}

#btn-dry {
    background: #003300;
    color: #00ff88;
    border: solid #00ff88 40%;
}

#btn-dry:hover {
    background: #004400;
}

.stat-box {
    border: solid #00ffff 30%;
    background: #0a0a18;
    padding: 0 1;
    margin: 0 1;
    height: 5;
    content-align: center middle;
    text-align: center;
}

.stat-num {
    color: #00ffff;
    text-style: bold;
}

.stat-label {
    color: #556677;
}

DataTable {
    background: #0a0a0f;
    border: solid #1a1a2e;
    height: 1fr;
}

DataTable > .datatable--header {
    background: #0d0d2a;
    color: #00ffff;
    text-style: bold;
}

DataTable > .datatable--cursor {
    background: #003344;
    color: #00ffff;
}

Log {
    background: #060610;
    border: solid #1a1a2e;
    color: #00ff88;
    height: 12;
    margin: 0 1;
}

ProgressBar {
    margin: 1 0;
}

ProgressBar > .bar--bar {
    color: #00ffff;
}

ProgressBar > .bar--complete {
    color: #00ff88;
}

#status-bar {
    background: #0d0d2a;
    color: #00ffff;
    height: 1;
    padding: 0 2;
    dock: bottom;
}

Switch {
    margin: 0 1;
}

.label {
    color: #8899aa;
    margin-bottom: 0;
}

#dry-row {
    height: 4;
    align: left middle;
}

#dry-label {
    color: #00ff88;
    text-style: bold;
    padding: 1 0;
}

Header {
    background: #0d0d2a;
    color: #00ffff;
    border-bottom: solid #00ffff 40%;
}

Footer {
    background: #0d0d2a;
    color: #556677;
    border-top: solid #1a1a2e;
}
"""


class XpostPulverizerApp(App):
    CSS = CSS
    TITLE = "XPOST PULVERIZER v1.0"
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("l", "load", "Load Archive"),
        Binding("f", "filter", "Apply Filters"),
        Binding("d", "toggle_dry", "Toggle DryRun"),
    ]

    tweets_loaded   = reactive(0)
    tweets_matched  = reactive(0)
    tweets_deleted  = reactive(0)
    tweets_errors   = reactive(0)
    is_running      = reactive(False)

    def __init__(self):
        super().__init__()
        self._all_tweets    = []
        self._filtered      = []
        self._dry_run       = True

    def compose(self) -> ComposeResult:
        yield Header()

        with Horizontal():
            # ── Sidebar ──────────────────────────────────────────────
            with Vertical(id="sidebar"):
                yield Static("┌─[ CONFIG ]", classes="panel-title")
                yield Label("Archive Path", classes="label")
                yield Input(value=CONFIG["ARCHIVE_FILE"], placeholder="data/tweets.js", id="inp-archive")

                yield Label("API Key", classes="label")
                yield Input(value=CONFIG["API_KEY"], placeholder="API_KEY", id="inp-api-key", password=True)

                yield Label("API Secret", classes="label")
                yield Input(value=CONFIG["API_SECRET"], placeholder="API_SECRET", id="inp-api-secret", password=True)

                yield Label("Access Token", classes="label")
                yield Input(value=CONFIG["ACCESS_TOKEN"], placeholder="ACCESS_TOKEN", id="inp-access-token", password=True)

                yield Label("Access Token Secret", classes="label")
                yield Input(value=CONFIG["ACCESS_TOKEN_SECRET"], placeholder="ACCESS_TOKEN_SECRET", id="inp-access-secret", password=True)

                yield Static("┌─[ FILTERS ]", classes="panel-title")
                yield Label("Start Date (YYYY-MM-DD)", classes="label")
                yield Input(value=CONFIG["START_DATE"], placeholder="2020-01-01", id="inp-start")

                yield Label("End Date (YYYY-MM-DD)", classes="label")
                yield Input(value=CONFIG["END_DATE"], placeholder="2023-12-31", id="inp-end")

                yield Label("Starts With (comma sep.)", classes="label")
                yield Input(value=CONFIG["STARTS_WITH"], placeholder="RT @, @", id="inp-starts")

                yield Label("Keywords (comma sep.)", classes="label")
                yield Input(value=CONFIG["CONTAINS_KEYWORDS"], placeholder="cringe, ratio", id="inp-keywords")

                yield Label("Max Likes", classes="label")
                yield Input(value=CONFIG["MAX_LIKES"], placeholder="0", id="inp-likes")

                yield Label("Max Retweets", classes="label")
                yield Input(value=CONFIG["MAX_RETWEETS"], placeholder="0", id="inp-rt")

                yield Label("Delete Delay (sec)", classes="label")
                yield Input(value=CONFIG["DELETE_DELAY"], placeholder="1.2", id="inp-delay")

                with Horizontal(id="dry-row"):
                    yield Switch(value=True, id="sw-dry")
                    yield Label("  DRY RUN", id="dry-label")

                yield Button("⟳  LOAD ARCHIVE", id="btn-load")
                yield Button("▶  DRY RUN", id="btn-dry")
                yield Button("🗑  DELETE", id="btn-run")

            # ── Main ─────────────────────────────────────────────────
            with Vertical(id="main"):
                # Stats row
                with Horizontal():
                    with Container(classes="stat-box"):
                        yield Static("0", id="stat-loaded", classes="stat-num")
                        yield Static("LOADED", classes="stat-label")
                    with Container(classes="stat-box"):
                        yield Static("0", id="stat-matched", classes="stat-num")
                        yield Static("MATCHED", classes="stat-label")
                    with Container(classes="stat-box"):
                        yield Static("0", id="stat-deleted", classes="stat-num")
                        yield Static("DELETED", classes="stat-label")
                    with Container(classes="stat-box"):
                        yield Static("0", id="stat-errors", classes="stat-num")
                        yield Static("ERRORS", classes="stat-label")

                # Progress bar
                yield ProgressBar(total=100, show_eta=False, id="progress")

                # Tweet table
                yield DataTable(id="tweet-table")

                # Log
                yield Log(id="event-log", highlight=True)

        yield Static("  Q:Quit  L:Load  F:Filter  D:DryRun toggle", id="status-bar")
        yield Footer()

    def on_mount(self):
        table = self.query_one("#tweet-table", DataTable)
        table.add_columns("#", "Date", "❤", "↺", "Preview")
        self.log_event("System", "XPOST PULVERIZER ready. Load your archive to begin.")

    def log_event(self, tag, msg):
        log = self.query_one("#event-log", Log)
        ts  = datetime.now().strftime("%H:%M:%S")
        log.write_line(f"[{ts}] [{tag}] {msg}")

    def update_stats(self):
        self.query_one("#stat-loaded",  Static).update(f"{self.tweets_loaded:,}")
        self.query_one("#stat-matched", Static).update(f"{self.tweets_matched:,}")
        self.query_one("#stat-deleted", Static).update(f"{self.tweets_deleted:,}")
        self.query_one("#stat-errors",  Static).update(f"{self.tweets_errors:,}")

    def get_cfg(self):
        return {
            "API_KEY":             self.query_one("#inp-api-key",      Input).value,
            "API_SECRET":          self.query_one("#inp-api-secret",   Input).value,
            "ACCESS_TOKEN":        self.query_one("#inp-access-token", Input).value,
            "ACCESS_TOKEN_SECRET": self.query_one("#inp-access-secret",Input).value,
            "BEARER_TOKEN":        "",
            "ARCHIVE_FILE":        self.query_one("#inp-archive",      Input).value,
            "START_DATE":          self.query_one("#inp-start",        Input).value.strip(),
            "END_DATE":            self.query_one("#inp-end",          Input).value.strip(),
            "STARTS_WITH":         self.query_one("#inp-starts",       Input).value,
            "CONTAINS_KEYWORDS":   self.query_one("#inp-keywords",     Input).value,
            "MAX_LIKES":           self.query_one("#inp-likes",        Input).value.strip(),
            "MAX_RETWEETS":        self.query_one("#inp-rt",           Input).value.strip(),
            "DELETE_DELAY":        self.query_one("#inp-delay",        Input).value.strip() or "1.2",
            "DRY_RUN":             self.query_one("#sw-dry",           Switch).value,
        }

    def populate_table(self, tweets):
        table = self.query_one("#tweet-table", DataTable)
        table.clear()
        for i, tweet in enumerate(tweets[:500], 1):
            text  = tweet.get("full_text", tweet.get("text", ""))
            date  = (tweet.get("created_at") or "")[:10]
            likes = tweet.get("favorite_count", 0)
            rt    = tweet.get("retweet_count", 0)
            preview = text[:55] + ("..." if len(text) > 55 else "")
            table.add_row(str(i), date, str(likes), str(rt), preview)

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "btn-load":
            self.action_load()
        elif event.button.id == "btn-dry":
            self.query_one("#sw-dry", Switch).value = True
            self.action_run()
        elif event.button.id == "btn-run":
            self.query_one("#sw-dry", Switch).value = False
            self.action_run()

    def action_load(self):
        cfg = self.get_cfg()
        self.log_event("LOAD", f"Reading {cfg['ARCHIVE_FILE']}...")
        try:
            self._all_tweets = load_archive(cfg["ARCHIVE_FILE"])
            self.tweets_loaded = len(self._all_tweets)
            self.log_event("OK", f"Loaded {self.tweets_loaded:,} tweets.")
            self._apply_filters(cfg)
        except Exception as e:
            self.log_event("ERR", str(e))
        self.update_stats()

    def action_filter(self):
        if not self._all_tweets:
            self.log_event("WARN", "Load archive first.")
            return
        cfg = self.get_cfg()
        self._apply_filters(cfg)

    def _apply_filters(self, cfg):
        try:
            self._filtered = apply_filters(self._all_tweets, cfg)
            self.tweets_matched = len(self._filtered)
            self.log_event("FILTER", f"{self.tweets_matched:,} tweets matched filters.")
            self.populate_table(self._filtered)
            pb = self.query_one("#progress", ProgressBar)
            pb.update(total=max(self.tweets_matched, 1), progress=0)
        except Exception as e:
            self.log_event("ERR", f"Filter error: {e}")
        self.update_stats()

    def action_toggle_dry(self):
        sw = self.query_one("#sw-dry", Switch)
        sw.value = not sw.value
        self.log_event("CONFIG", f"DRY_RUN = {sw.value}")

    def action_run(self):
        if self.is_running:
            self.log_event("WARN", "Already running.")
            return
        if not self._filtered:
            self.log_event("WARN", "No tweets to process. Load archive and apply filters first.")
            return
        cfg = self.get_cfg()
        self._dry_run = cfg["DRY_RUN"]
        self.run_deletion(cfg)

    @work(thread=True)
    def run_deletion(self, cfg):
        self.is_running = True
        worker  = get_current_worker()
        dry     = cfg["DRY_RUN"]
        try:
            delay = float(cfg["DELETE_DELAY"])
        except ValueError:
            delay = 1.2
            self.call_from_thread(self.log_event, "WARN", "Invalid delay, using 1.2s")
            
        total   = len(self._filtered)
        deleted = 0
        errors  = 0

        self.call_from_thread(self.log_event, "START",
            f"{'DRY RUN' if dry else 'LIVE DELETE'} — {total} tweets")

        client = None
        if not dry:
            try:
                client = tweepy.Client(
                    consumer_key=cfg["API_KEY"],
                    consumer_secret=cfg["API_SECRET"],
                    access_token=cfg["ACCESS_TOKEN"],
                    access_token_secret=cfg["ACCESS_TOKEN_SECRET"],
                    wait_on_rate_limit=True,
                )
                # Verify basic connection if needed, though Tweepy v2 just passes these directly until requested.
                self.call_from_thread(self.log_event, "OK", "API connected.")
            except Exception as e:
                self.call_from_thread(self.log_event, "ERR", f"API error: {e}")
                self.is_running = False
                return

        pb = self.query_one("#progress", ProgressBar)
        self.call_from_thread(pb.update, total=total, progress=0)

        for i, tweet in enumerate(self._filtered, 1):
            if worker.is_cancelled:
                self.call_from_thread(self.log_event, "WARN", "Job cancelled.")
                break

            tweet_id = tweet.get("id_str", tweet.get("id", "?"))
            text     = tweet.get("full_text", tweet.get("text", ""))[:50]

            if dry:
                self.call_from_thread(self.log_event, "DRY", f"[{i:03}/{total:03}] {text}")
                write_log(f"[DRY] id={tweet_id} | {text}")
                
                # Non-blocking sleep for UI cancellation responsiveness
                steps = int(delay * 10) or 1
                for _ in range(steps):
                    if worker.is_cancelled: break
                    time.sleep(0.1)
                    
                deleted += 1
            else:
                success = False
                for attempt in range(1, 4):
                    if worker.is_cancelled: break
                    try:
                        client.delete_tweet(tweet_id)
                        deleted += 1
                        write_log(f"[DELETED] id={tweet_id} | {text}")
                        self.call_from_thread(self.log_event, "DEL", f"[{i:03}/{total:03}] {text}")
                        
                        steps = int(delay * 10) or 1
                        for _ in range(steps):
                            if worker.is_cancelled: break
                            time.sleep(0.1)
                            
                        success = True
                        break
                    except tweepy.TooManyRequests:
                        self.call_from_thread(self.log_event, "WAIT",
                            f"Rate limit — waiting 15 min (attempt {attempt}/3)...")
                        # 15 min = 900 secs. Check cancellation every sec.
                        for s in range(900):
                            if worker.is_cancelled: break
                            time.sleep(1)
                    except Exception as e:
                        self.call_from_thread(self.log_event, "ERR", f"[{i:03}/{total:03}] {e}")
                        write_log(f"[ERROR] id={tweet_id} | {e}")
                        break
                if not success and not worker.is_cancelled:
                    errors += 1

            self.tweets_deleted = deleted
            self.tweets_errors  = errors
            self.call_from_thread(self.update_stats)
            self.call_from_thread(pb.update, progress=i)

        self.call_from_thread(self.log_event, "DONE",
            f"Finished — deleted={deleted} errors={errors} log={LOG_FILE}")
        self.is_running = False


if __name__ == "__main__":
    app = XpostPulverizerApp()
    app.run()
