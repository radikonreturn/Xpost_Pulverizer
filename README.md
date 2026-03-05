# Xpost Pulverizer

Bulk tweet deletion tool for X (Twitter). Uses your tweet archive to find and delete tweets based on filters.

## Setup

```bash
pip install -r requirements.txt
```

## Usage

```bash
python xpost_pulverizer.py --archive data/tweets.js [OPTIONS]
```

### Quick Examples

```bash
# List all tweets (dry run, safe)
python xpost_pulverizer.py -a data/tweets.js

# Delete tweets before 2022
python xpost_pulverizer.py -a data/tweets.js -e 2021-12-31 --delete

# Delete retweets
python xpost_pulverizer.py -a data/tweets.js --starts-with "RT @" --delete

# Delete tweets with cringe keywords and low engagement
python xpost_pulverizer.py -a data/tweets.js --contains cringe ratio --max-likes 5 --delete

# Combine: RTs before 2022 with 0 likes
python xpost_pulverizer.py -a data/tweets.js -e 2021-12-31 --starts-with "RT @" --max-likes 0 --delete
```

### All Options

| Flag | Short | Description | Default |
|---|---|---|---|
| `--archive` | `-a` | Tweet archive file path | `data/tweets.js` |
| `--start-date` | `-s` | Start date (YYYY-MM-DD) | None |
| `--end-date` | `-e` | End date (YYYY-MM-DD) | None |
| `--starts-with` | | Prefixes to match | None |
| `--contains` | `-k` | Keywords to match | None |
| `--max-likes` | | Like threshold | None |
| `--max-retweets` | | Retweet threshold | None |
| `--delete` | | Actually delete (default: dry run) | `false` |
| `--delay` | | Seconds between API calls | `1.2` |
| `--log` | | Log file path | `pulverizer_log.txt` |

### API Keys

Set via environment variables:
```bash
export XPOST_API_KEY=your_key
export XPOST_API_SECRET=your_secret
export XPOST_ACCESS_TOKEN=your_token
export XPOST_ACCESS_TOKEN_SECRET=your_token_secret
export XPOST_BEARER_TOKEN=your_bearer_token
```

Or pass as CLI flags: `--api-key`, `--api-secret`, `--access-token`, `--access-token-secret`, `--bearer-token`

## ⚠️ Warning

- Deletion is **permanent** and cannot be undone
- Dry run is the default — you must pass `--delete` to actually delete
- Rate limit protection is built in (3 retries with 15min waits)
