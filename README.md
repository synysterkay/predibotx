# Predictify Twitter Bot

Automated X (Twitter) bot that searches for football-related posts and replies with predictions powered by the DeepSeek API, promoting the **Predictify** app.

## Features

- Searches for tweets using keywords like `#FootballPrediction`, `#SoccerBetting`, `#FootballTips`
- Generates dynamic, context-aware replies via the DeepSeek chat API
- Falls back to curated static comments when the API is unavailable
- Tracks replied tweets to avoid duplicate replies
- Respects rate limits with built-in delays and back-off
- Runs automatically every hour via GitHub Actions

## Project Structure

```
├── bot.py                              # Main bot script
├── requirements.txt                    # Python dependencies
├── .env.example                        # Template for local environment variables
├── .gitignore                          # Git ignore rules
└── .github/workflows/football-bot.yml  # GitHub Actions workflow
```

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/<repo-name>.git
cd <repo-name>
```

### 2. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 3. Configure API keys

Copy the example env file and fill in your credentials:

```bash
cp .env.example .env
```

You will need:

| Key | Source |
|-----|--------|
| `X_API_KEY` | X Developer Portal → App → Keys and Tokens |
| `X_API_SECRET_KEY` | X Developer Portal → App → Keys and Tokens |
| `X_ACCESS_TOKEN` | X Developer Portal → App → Keys and Tokens |
| `X_ACCESS_TOKEN_SECRET` | X Developer Portal → App → Keys and Tokens |
| `X_BEARER_TOKEN` | X Developer Portal → App → Keys and Tokens |
| `DEEPSEEK_API_KEY` | [DeepSeek Platform](https://platform.deepseek.com/) |

### 4. Run locally

```bash
python bot.py
```

## GitHub Actions Deployment

The bot runs automatically every hour via the workflow in `.github/workflows/football-bot.yml`.

### Add secrets to your repository

1. Go to **Settings → Secrets and variables → Actions → New repository secret**
2. Add each key from the table above as a secret

The workflow also supports manual triggering from the **Actions** tab (`workflow_dispatch`).

## Rate Limits & Compliance

- The bot sleeps between replies and backs off on rate-limit errors
- Only processes up to 5 tweets per keyword per run
- Skips retweets and replies to find original content
- Replies are kept under 280 characters

**Important:** Review X's [Automation Rules](https://help.twitter.com/en/rules-and-policies/x-automation) and ensure your usage complies with their policies.
