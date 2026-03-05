"""
Xpost Pulverizer - X (Twitter) Tweet Deletion Tool
===================================================
Bulk delete tweets using your Twitter/X data archive.

Usage:
  python xpost_pulverizer.py --archive data/tweets.js [OPTIONS]

Examples:
  python xpost_pulverizer.py -a data/tweets.js
  python xpost_pulverizer.py -a data/tweets.js -e 2022-12-31 --starts-with "RT @" --delete
  python xpost_pulverizer.py -a data/tweets.js --contains cringe ratio --max-likes 5 --delete
"""

import argparse
import json
import os
import time
from datetime import datetime, timezone
import math

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
except ImportError:
    print("❌ colorama not found. Install it with:")
    print("   pip install colorama")
    exit(1)

try:
    import tweepy
except ImportError:
    print("❌ tweepy not found. Install it with:")
    print("   pip install tweepy")
    exit(1)

# ============================================================================
# 🎨 UTILS FOR TUI
# ============================================================================

def get_time():
    """Returns formatted HH:MM:SS string."""
    return datetime.now().strftime("%H:%M:%S")

def print_panel_header(title: str, width: int = 60):
    """Prints the top border of a panel."""
    print(f"{Fore.CYAN}┌─[ {Fore.WHITE}{title}{Fore.CYAN} ]{'─' * (width - len(title) - 5)}┐{Style.RESET_ALL}")

def print_panel_footer(width: int = 60):
    """Prints the bottom border of a panel."""
    print(f"{Fore.CYAN}└{'─' * (width - 2)}┘{Style.RESET_ALL}")

def format_duration(seconds: float) -> str:
    """Formats seconds into readable string."""
    mins = math.floor(seconds / 60)
    secs = math.floor(seconds % 60)
    if mins > 0:
        return f"{mins}m {secs}s"
    return f"{secs}s"


# ============================================================================
# 🔧 DEFAULT CONFIGURATION (overridden by CLI args / env vars)
# ============================================================================

DEFAULTS = {
    "archive": "data/tweets.js",
    "start_date": None,
    "end_date": None,
    "starts_with": [],
    "contains": [],
    "max_likes": None,
    "max_retweets": None,
    "delete": False,
    "delay": 1.2,
    "log": "pulverizer_log.txt",
}


# ============================================================================
# 🔨 ENGINE
# ============================================================================

def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="xpost_pulverizer",
        description="🔥 Xpost Pulverizer - Bulk delete tweets from your X/Twitter archive",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  %(prog)s -a data/tweets.js                          Dry run, list all tweets
  %(prog)s -a data/tweets.js -e 2022-12-31            Tweets before 2023
  %(prog)s -a data/tweets.js --starts-with "RT @"     Retweets only
  %(prog)s -a data/tweets.js --max-likes 5 --delete   Delete low-engagement
        """,
    )

    # Archive
    parser.add_argument(
        "-a", "--archive",
        default=DEFAULTS["archive"],
        help=f"Path to tweet archive file (default: {DEFAULTS['archive']})",
    )

    # Date filters
    parser.add_argument(
        "-s", "--start-date",
        default=DEFAULTS["start_date"],
        metavar="YYYY-MM-DD",
        help="Only include tweets on or after this date",
    )
    parser.add_argument(
        "-e", "--end-date",
        default=DEFAULTS["end_date"],
        metavar="YYYY-MM-DD",
        help="Only include tweets on or before this date",
    )

    # Text filters
    parser.add_argument(
        "--starts-with",
        nargs="+",
        default=DEFAULTS["starts_with"],
        metavar="TEXT",
        help='Delete tweets starting with these strings (e.g. "RT @" "http")',
    )
    parser.add_argument(
        "-k", "--contains",
        nargs="+",
        default=DEFAULTS["contains"],
        metavar="WORD",
        help="Delete tweets containing these keywords",
    )

    # Engagement filters
    parser.add_argument(
        "--max-likes",
        type=int,
        default=DEFAULTS["max_likes"],
        metavar="N",
        help="Delete tweets with N or fewer likes",
    )
    parser.add_argument(
        "--max-retweets",
        type=int,
        default=DEFAULTS["max_retweets"],
        metavar="N",
        help="Delete tweets with N or fewer retweets",
    )

    # Run mode
    parser.add_argument(
        "--delete",
        action="store_true",
        default=DEFAULTS["delete"],
        help="Actually delete tweets (default: dry run)",
    )

    # Advanced
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULTS["delay"],
        metavar="SEC",
        help=f"Seconds between API calls (default: {DEFAULTS['delay']})",
    )
    parser.add_argument(
        "--log",
        default=DEFAULTS["log"],
        metavar="FILE",
        help=f"Log file path (default: {DEFAULTS['log']})",
    )

    # API credentials (prefer env vars)
    parser.add_argument("--api-key", default=os.environ.get("XPOST_API_KEY", ""), help=argparse.SUPPRESS)
    parser.add_argument("--api-secret", default=os.environ.get("XPOST_API_SECRET", ""), help=argparse.SUPPRESS)
    parser.add_argument("--access-token", default=os.environ.get("XPOST_ACCESS_TOKEN", ""), help=argparse.SUPPRESS)
    parser.add_argument("--access-token-secret", default=os.environ.get("XPOST_ACCESS_TOKEN_SECRET", ""), help=argparse.SUPPRESS)
    parser.add_argument("--bearer-token", default=os.environ.get("XPOST_BEARER_TOKEN", ""), help=argparse.SUPPRESS)

    return parser


def load_archive(file_path: str) -> list[dict]:
    """Load and parse tweet archive file."""
    if not os.path.exists(file_path):
        print(f"\n{Fore.RED}[ERR] Archive file not found: {file_path}")
        print(f"{Fore.RED}      Download your archive from X and place it in the 'data/' folder.")
        exit(1)

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    json_start = content.find("[")
    if json_start == -1:
        print(f"\n{Fore.RED}[ERR] Invalid archive file format.")
        exit(1)

    try:
        data = json.loads(content[json_start:])
    except json.JSONDecodeError as e:
        print(f"\n{Fore.RED}[ERR] JSON parse error: {e}")
        exit(1)

    tweets = []
    for item in data:
        tweet = item.get("tweet", item)
        tweets.append(tweet)

    print_panel_header("ARCHIVE")
    print(f"{Fore.CYAN}│ {Fore.WHITE}[{get_time()}] {Fore.GREEN}[OK]{Fore.WHITE} Loaded {len(tweets):,} tweets from {file_path}{' ' * max(0, 56 - 15 - len(str(len(tweets))) - len(file_path))}│")
    print_panel_footer()
    
    return tweets


def parse_date(date_str: str) -> datetime | None:
    """Parse tweet date string into datetime object."""
    if not date_str:
        return None
    # Twitter archive format: "Mon Oct 10 20:19:24 +0000 2011"
    try:
        return datetime.strptime(date_str, "%a %b %d %H:%M:%S %z %Y")
    except ValueError:
        try:
            return datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S.%fZ")
        except ValueError:
            try:
                return datetime.strptime(date_str[:19], "%Y-%m-%dT%H:%M:%S")
            except ValueError:
                return None


def apply_filters(tweets: list[dict], args: argparse.Namespace) -> list[dict]:
    """Filter tweets based on CLI arguments."""
    selected = []

    start = datetime.strptime(args.start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc) if args.start_date else None
    end = datetime.strptime(args.end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc) if args.end_date else None

    has_other_filters = (
        args.starts_with
        or args.contains
        or args.max_likes is not None
        or args.max_retweets is not None
    )

    for tweet in tweets:
        text = tweet.get("full_text", tweet.get("text", ""))
        tweet_date = parse_date(tweet.get("created_at", ""))

        likes = int(tweet.get("favorite_count", 0))
        retweets = int(tweet.get("retweet_count", 0))

        # Date filter acts as a gate: skip tweets outside range entirely
        if start or end:
            if tweet_date is None:
                continue
            if start and tweet_date < start:
                continue
            if end and tweet_date > end:
                continue

        # If other filters exist, apply them as OR within date range
        if has_other_filters:
            matched = False

            # Text prefix filter
            if args.starts_with:
                for prefix in args.starts_with:
                    if text.startswith(prefix):
                        matched = True
                        break

            # Keyword filter
            if args.contains:
                text_lower = text.lower()
                for keyword in args.contains:
                    if keyword.lower() in text_lower:
                        matched = True
                        break

            # Engagement filter
            if args.max_likes is not None and likes <= args.max_likes:
                matched = True
            if args.max_retweets is not None and retweets <= args.max_retweets:
                matched = True

            if matched:
                selected.append(tweet)
        elif start or end:
            # Only date filters active: select all tweets in range
            selected.append(tweet)
        else:
            # No filters active at all: select everything
            selected.append(tweet)

    return selected


def connect_api(args: argparse.Namespace):
    """Create Twitter API v2 client."""
    if not all([args.api_key, args.api_secret, args.access_token, args.access_token_secret]):
        print(f"\n{Fore.RED}[ERR] API credentials missing!")
        print(f"{Fore.RED}      Pass via CLI flags or set env vars:")
        print(f"{Fore.RED}      XPOST_API_KEY, XPOST_API_SECRET, XPOST_ACCESS_TOKEN, XPOST_ACCESS_TOKEN_SECRET")
        exit(1)

    client = tweepy.Client(
        bearer_token=args.bearer_token or None,
        consumer_key=args.api_key,
        consumer_secret=args.api_secret,
        access_token=args.access_token,
        access_token_secret=args.access_token_secret,
        wait_on_rate_limit=True,
    )
    return client


def rotate_log(log_file: str):
    """Rotate log file if it exceeds 1MB."""
    if os.path.exists(log_file) and os.path.getsize(log_file) > 1_000_000:
        rotated_name = f"pulverizer_log_{datetime.now().strftime('%Y-%m-%d')}.txt"
        os.rename(log_file, rotated_name)
        print(f"{Fore.YELLOW}[WAIT] Log rotated: {log_file} → {rotated_name}")


def write_log(log_file: str, message: str):
    """Write to log file."""
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat()}] {message}\n")


def delete_tweets(client, tweets: list[dict], args: argparse.Namespace, total_loaded: int):
    """Delete tweets or list them in dry run mode."""
    total = len(tweets)
    dry_run = not args.delete

    print()
    print_panel_header("FILTER RESULTS")
    print(f"{Fore.CYAN}│{Fore.WHITE}  Total loaded   : {total_loaded:,}{' ' * max(0, 37 - len(str(total_loaded)))}│")
    print(f"{Fore.CYAN}│{Fore.WHITE}  Matched        : {total:,}{' ' * max(0, 37 - len(str(total)))}│")
    print(f"{Fore.CYAN}│{Fore.WHITE}  Skipped        : {total_loaded - total:,}{' ' * max(0, 37 - len(str(total_loaded - total)))}│")
    print_panel_footer()
    print()

    if total == 0:
        print(f"{Fore.CYAN}┌─[ SUMMARY ]──────────────────────────────────────────────┐")
        print(f"{Fore.CYAN}│{Fore.WHITE}  No tweets matched filters. Exiting.                     {Fore.CYAN}│")
        print_panel_footer()
        return

    if not dry_run and client is None:
        print(f"\n{Fore.RED}[ERR] API client is None but --delete is set. Cannot delete.")
        return

    print_panel_header("DELETE QUEUE")

    if not dry_run:
        print(f"{Fore.CYAN}│{Fore.RED}  [WARNING] LIVE DELETE MODE ACTIVE                       {Fore.CYAN}│")
        print(f"{Fore.CYAN}│{Fore.RED}  Press ENTER to continue, Ctrl+C to abort...             {Fore.CYAN}│")
        print_panel_footer()
        try:
            input()
            print()
            print_panel_header("DELETE QUEUE")
        except KeyboardInterrupt:
            print(f"\n{Fore.RED}[ERR] Aborted by user.")
            return

    deleted = 0
    errors = 0
    start_time = time.time()

    for i, tweet in enumerate(tweets, 1):
        tweet_id = tweet.get("id_str", tweet.get("id", "?"))
        # Strip newlines for single-line display
        text_full = tweet.get("full_text", tweet.get("text", "")).replace('\n', ' ')
        text = text_full[:30] + ("..." if len(text_full) > 30 else "")
        date_full = tweet.get("created_at", "?")
        date_short = date_full[:10] if len(date_full) >= 10 else date_full
        
        idx_str = f"[{i:03d}/{total}]"

        if dry_run:
            print(f"{Fore.CYAN}│{Fore.WHITE}  {idx_str}  {date_short}  {text:<33}{Fore.CYAN}│")
            write_log(args.log, f"[DRY] id={tweet_id} | {text_full}")
        else:
            max_retries = 3
            success = False
            for attempt in range(1, max_retries + 1):
                try:
                    client.delete_tweet(tweet_id)
                    deleted += 1
                    
                    status = f"{Fore.GREEN}[OK]{Fore.WHITE}"
                    print(f"{Fore.CYAN}│{Fore.WHITE}  {idx_str}  {status} {text:<34}{Fore.CYAN}│")
                    
                    write_log(args.log, f"[DELETED] id={tweet_id} | {text_full}")
                    success = True
                    time.sleep(args.delay)
                    break
                except tweepy.TooManyRequests:
                    print(f"{Fore.CYAN}│{Fore.YELLOW}  [WAIT] Rate limit hit (attempt {attempt}/{max_retries}) - 15m wait... {' '*2}│")
                    write_log(args.log, f"[RATE_LIMIT] Attempt {attempt}/{max_retries}, waiting...")
                    time.sleep(15 * 60)
                except Exception as e:
                    err_msg = str(e)[:30]
                    print(f"{Fore.CYAN}│{Fore.RED}  [ERR] {err_msg:<50}│")
                    write_log(args.log, f"[ERROR] id={tweet_id} | attempt {attempt} | {e}")
                    break
            if not success:
                errors += 1
                write_log(args.log, f"[FAILED] id={tweet_id} | exhausted all retries")

    print_panel_footer()
    print()

    duration_str = format_duration(time.time() - start_time)

    # Summary
    print_panel_header("SUMMARY")
    if dry_run:
        print(f"{Fore.CYAN}│{Fore.WHITE}  Status   : {Fore.CYAN}DRY RUN{Fore.WHITE} (add --delete to run live)           │")
        print(f"{Fore.CYAN}│{Fore.WHITE}  Listed   :  {total:<48}│")
    else:
        print(f"{Fore.CYAN}│{Fore.WHITE}  Status   : {Fore.GREEN}COMPLETED                                  {Fore.CYAN}│")
        print(f"{Fore.CYAN}│{Fore.WHITE}  Deleted  :  {deleted:<48}│")
        print(f"{Fore.CYAN}│{Fore.WHITE}  Errors   :  {errors:<48}│")
    
    # 58 chars inner width. "  Log      :  pulverizer_log.txt        "
    log_line = f"  Log      :  {args.log}"
    print(f"{Fore.CYAN}│{Fore.WHITE}{log_line}{' ' * max(0, 58 - len(log_line))}│")
    
    dur_line = f"  Duration :  {duration_str}"
    print(f"{Fore.CYAN}│{Fore.WHITE}{dur_line}{' ' * max(0, 58 - len(dur_line))}│")
    
    print_panel_footer()
    print()


# ============================================================================
# 🚀 RUN
# ============================================================================

def main():
    parser = build_parser()
    args = parser.parse_args()

    # Build filter string for banner
    filters_str = []
    if args.start_date or args.end_date:
        filters_str.append(f"date={args.start_date or 'any'}-{args.end_date or 'any'}")
    if args.starts_with:
        filters_str.append(f"starts={args.starts_with}")
    if args.contains:
        filters_str.append(f"keys={args.contains}")
    if args.max_likes is not None:
        filters_str.append(f"likes<={args.max_likes}")
    if args.max_retweets is not None:
        filters_str.append(f"rts<={args.max_retweets}")
    f_disp = " ".join(filters_str) if filters_str else "All Tweets"

    mode_str = f"{Fore.GREEN}LIVE{Fore.WHITE}" if args.delete else f"{Fore.CYAN}DRY RUN{Fore.WHITE}"

    print()
    print_panel_header("XPOST PULVERIZER v1.0")
    print(f"{Fore.CYAN}│{Fore.WHITE}  X (Twitter) Tweet Deletion Tool                     {Fore.CYAN}│")
    
    # Left align manual padding
    arc_mode = f"  Archive: {args.archive[:15]}  |  Mode: "
    print(f"{Fore.CYAN}│{Fore.WHITE}{arc_mode}{mode_str}{' ' * max(0, 58 - len(arc_mode) - (4 if args.delete else 7))}│")
    
    filt_line = f"  Filters: {f_disp[:45]}"
    print(f"{Fore.CYAN}│{Fore.WHITE}{filt_line}{' ' * max(0, 58 - len(filt_line))}│")
    print_panel_footer()
    print()

    # Rotate log if needed
    rotate_log(args.log)

    # Load archive
    all_tweets = load_archive(args.archive)

    # Apply filters
    filtered_tweets = apply_filters(all_tweets, args)

    # Connect to API (skip in dry run)
    client = None
    if args.delete:
        client = connect_api(args)

    # Delete or list
    delete_tweets(client, filtered_tweets, args, len(all_tweets))


if __name__ == "__main__":
    main()
