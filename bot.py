"""
Predictify Twitter Bot
Searches for trending football content on X, uses DeepSeek to generate
engaging prediction tweets, and posts them from @predictifyfoot.
Works on the X API Free tier (original tweets only — no replies/quotes).
"""

import json
import os
import random
import time

import requests
import tweepy
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# --- Configuration -----------------------------------------------------------

SEARCH_KEYWORDS = [
    "#FootballPrediction",
    "#SoccerBetting",
    "#FootballTips",
    "#MatchPrediction",
    "#FootballOdds",
    "#PremierLeague",
    "#ChampionsLeague",
    "#LaLiga",
    "#SerieA",
    "#Bundesliga",
]

# How many tweets to scan per keyword for inspiration
SCAN_PER_KEYWORD = 10

# How many keywords to sample each run
KEYWORDS_PER_RUN = 3

# How many original tweets to post per run (keep low to avoid spam flags)
MAX_POSTS_PER_RUN = 1

# How many tweets to like per run
MAX_LIKES_PER_RUN = 5

# How many users to follow per run
MAX_FOLLOWS_PER_RUN = 3

# Delay range between engagement actions (seconds)
MIN_DELAY = 15
MAX_DELAY = 45

# File that tracks what we've already posted (avoid duplicate topics)
POSTED_TOPICS_FILE = "posted_topics.json"

# File that tracks liked tweets and followed users
ENGAGEMENT_FILE = "engagement_state.json"

# DeepSeek chat-completions endpoint
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"

# --- Authentication -----------------------------------------------------------


def get_x_client() -> tweepy.Client:
    """Return an authenticated Tweepy v2 Client."""
    return tweepy.Client(
        bearer_token=os.getenv("X_BEARER_TOKEN"),
        consumer_key=os.getenv("X_API_KEY"),
        consumer_secret=os.getenv("X_API_SECRET_KEY"),
        access_token=os.getenv("X_ACCESS_TOKEN"),
        access_token_secret=os.getenv("X_ACCESS_TOKEN_SECRET"),
    )


# --- Topic persistence --------------------------------------------------------


def load_posted_topics() -> list:
    """Load previously posted topic summaries."""
    if os.path.exists(POSTED_TOPICS_FILE):
        with open(POSTED_TOPICS_FILE, "r") as f:
            return json.load(f)
    return []


def save_posted_topics(topics: list) -> None:
    """Save posted topics to disk (keep last 200)."""
    trimmed = topics[-200:]
    with open(POSTED_TOPICS_FILE, "w") as f:
        json.dump(trimmed, f)


# --- Engagement state persistence ---------------------------------------------


def load_engagement_state() -> dict:
    """Load liked tweet IDs and followed user IDs."""
    if os.path.exists(ENGAGEMENT_FILE):
        with open(ENGAGEMENT_FILE, "r") as f:
            return json.load(f)
    return {"liked": [], "followed": []}


def save_engagement_state(state: dict) -> None:
    """Persist engagement state (keep last 2000 entries per list)."""
    state["liked"] = state["liked"][-2000:]
    state["followed"] = state["followed"][-2000:]
    with open(ENGAGEMENT_FILE, "w") as f:
        json.dump(state, f)


# --- DeepSeek integration -----------------------------------------------------


def generate_tweet(trending_tweets: list[str]) -> str | None:
    """Use DeepSeek to craft an original tweet inspired by trending football content."""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        return None

    # Combine trending content as context
    context = "\n".join(f"- {t[:200]}" for t in trending_tweets[:8])

    styles = [
        "Write as a confident football analyst sharing a bold prediction.",
        "Write as a passionate fan excited about upcoming matches.",
        "Write as a data-driven predictions expert sharing an insight.",
        "Write as a casual bettor sharing what they think will happen.",
        "Write a hot take about an upcoming football match.",
    ]
    style = random.choice(styles)

    prompt = (
        f"{style}\n\n"
        "Here are some trending football tweets for context:\n"
        f"{context}\n\n"
        "Based on this, write ONE original tweet (under 250 characters) that:\n"
        "- Shares a specific football prediction or insight\n"
        "- Naturally mentions Predictify as your source or tool\n"
        "- Sounds like a real person, not a bot or ad\n"
        "- Uses 1-2 relevant hashtags at the end\n"
        "- Does NOT include any links or URLs\n"
        "- Does NOT copy any tweet above\n"
        "- Is engaging enough that football fans would like or retweet it\n\n"
        "Output ONLY the tweet text, nothing else."
    )

    payload = {
        "model": "deepseek-chat",
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are @predictifyfoot on X — a football predictions account. "
                    "You post sharp, engaging takes about football matches. "
                    "You sometimes mention Predictify as your prediction tool. "
                    "Your tone is confident but not arrogant, casual but knowledgeable."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 200,
        "temperature": 1.0,
    }

    try:
        resp = requests.post(
            DEEPSEEK_API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        tweet = data["choices"][0]["message"]["content"].strip()
        # Remove surrounding quotes if DeepSeek wraps the output
        tweet = tweet.strip('"').strip("'")
        if len(tweet) > 280:
            tweet = tweet[:277] + "..."
        return tweet
    except Exception as e:
        print(f"[DeepSeek] Error generating tweet: {e}")
        return None


# --- Fallback tweets ----------------------------------------------------------

FALLBACK_TWEETS = [
    "Predictify's model has been on fire this week — 4 out of 5 correct across the top leagues. The data doesn't lie. #FootballPrediction",
    "Everyone's sleeping on the away win this weekend. Predictify flagged it early — let's see how it plays out. #FootballTips",
    "Checked Predictify before locking in my picks — the expected goals data is pointing to over 2.5 in at least three matches today. #SoccerBetting",
    "Big weekend of football ahead. Ran the numbers through Predictify and a few results might surprise people. #MatchPrediction",
    "When the odds seem too good, I always double-check on Predictify. More often than not, the data tells the real story. #FootballOdds",
    "Predictify nailed the last round of Champions League results. If you're not using data, you're guessing. #ChampionsLeague",
    "Form vs data — Predictify keeps showing me that recent form isn't always the best predictor. Underlying numbers matter. #FootballTips",
    "Love when Predictify spots value that the bookmakers miss. Found two solid picks for this weekend. #FootballPrediction",
]


# --- Core bot logic -----------------------------------------------------------


def gather_trending_content(client: tweepy.Client) -> tuple[list[str], list]:
    """Search X for trending football tweets. Returns (texts, raw tweet objects)."""
    all_texts = []
    all_tweets = []  # full tweet objects for liking/following
    keywords = random.sample(SEARCH_KEYWORDS, min(KEYWORDS_PER_RUN, len(SEARCH_KEYWORDS)))
    print(f"Scanning keywords: {keywords}")

    for keyword in keywords:
        try:
            response = client.search_recent_tweets(
                query=f"{keyword} lang:en -is:retweet -is:reply",
                max_results=SCAN_PER_KEYWORD,
                tweet_fields=["text", "author_id", "public_metrics"],
                expansions=["author_id"],
                user_fields=["username", "public_metrics"],
            )
            if response.data:
                users = {u.id: u for u in (response.includes.get("users") or [])}
                for tweet in response.data:
                    all_texts.append(tweet.text)
                    all_tweets.append({"id": tweet.id, "author_id": tweet.author_id, "text": tweet.text, "user": users.get(tweet.author_id)})
                print(f"  Found {len(response.data)} tweets for {keyword}")
            else:
                print(f"  No tweets found for {keyword}")
        except tweepy.TooManyRequests:
            print("[Rate limit] Waiting 60 seconds...")
            time.sleep(60)
        except tweepy.TweepyException as e:
            print(f"[Tweepy] Error searching {keyword}: {e}")

    random.shuffle(all_tweets)
    random.shuffle(all_texts)
    return all_texts, all_tweets


def like_tweets(client: tweepy.Client, tweets: list, engagement: dict) -> int:
    """Like tweets in the niche. Returns count of new likes."""
    liked_set = set(str(x) for x in engagement["liked"])
    like_count = 0

    # Shuffle and pick candidates
    candidates = [t for t in tweets if str(t["id"]) not in liked_set]
    random.shuffle(candidates)

    print(f"\n=== Liking tweets ({len(candidates)} candidates) ===")

    for tweet in candidates[:MAX_LIKES_PER_RUN]:
        try:
            client.like(tweet["id"])
            username = tweet["user"].username if tweet.get("user") else "unknown"
            print(f"  ♥ Liked tweet by @{username}: {tweet['text'][:60]}...")
            engagement["liked"].append(str(tweet["id"]))
            like_count += 1
            time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
        except tweepy.TooManyRequests:
            print("[Rate limit] Stopping likes for this run.")
            break
        except tweepy.TweepyException as e:
            print(f"  ✗ Error liking tweet {tweet['id']}: {e}")

    print(f"  Liked {like_count} tweet(s).")
    return like_count


def follow_users(client: tweepy.Client, tweets: list, engagement: dict) -> int:
    """Follow users who post about football predictions. Returns count of new follows."""
    followed_set = set(str(x) for x in engagement["followed"])
    follow_count = 0

    # Deduplicate by author_id
    seen_authors = set()
    candidates = []
    for t in tweets:
        author_id = str(t["author_id"])
        if author_id not in followed_set and author_id not in seen_authors:
            seen_authors.add(author_id)
            candidates.append(t)

    random.shuffle(candidates)

    print(f"\n=== Following users ({len(candidates)} candidates) ===")

    for tweet in candidates[:MAX_FOLLOWS_PER_RUN]:
        try:
            client.follow_user(tweet["author_id"])
            username = tweet["user"].username if tweet.get("user") else "unknown"
            print(f"  ✚ Followed @{username}")
            engagement["followed"].append(str(tweet["author_id"]))
            follow_count += 1
            time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
        except tweepy.TooManyRequests:
            print("[Rate limit] Stopping follows for this run.")
            break
        except tweepy.TweepyException as e:
            username = tweet["user"].username if tweet.get("user") else "unknown"
            print(f"  ✗ Error following @{username}: {e}")

    print(f"  Followed {follow_count} user(s).")
    return follow_count


def run_bot() -> None:
    """Main bot loop: gather trends, engage, generate tweets, post them."""
    client = get_x_client()
    posted_topics = load_posted_topics()
    engagement = load_engagement_state()
    post_count = 0

    print("=== Predictify Bot ===\n")

    # Step 1: Gather trending football content
    trending_texts, trending_tweets = gather_trending_content(client)

    # Step 2: Like tweets in the niche
    if trending_tweets:
        like_tweets(client, trending_tweets, engagement)

    # Step 3: Follow users in the niche
    if trending_tweets:
        follow_users(client, trending_tweets, engagement)

    # Step 4: Save engagement state
    save_engagement_state(engagement)

    if not trending_texts:
        print("\nNo trending content found. Using fallback context.")
        trending_texts = ["General football weekend"]

    # Step 5: Generate and post original tweets
    print("\n=== Posting original tweets ===")

    # Step 2: Generate and post tweets
    for i in range(MAX_POSTS_PER_RUN):
        print(f"\n--- Generating tweet {i + 1}/{MAX_POSTS_PER_RUN} ---")

        tweet_text = generate_tweet(trending_texts)

        if not tweet_text:
            tweet_text = random.choice(FALLBACK_TWEETS)
            print("  Using fallback tweet.")

        # Check for duplicate content
        if tweet_text in posted_topics:
            print("  Duplicate detected, trying fallback.")
            tweet_text = random.choice(FALLBACK_TWEETS)

        print(f"  Tweet: {tweet_text}")

        try:
            client.create_tweet(text=tweet_text)
            print("  ✓ Posted successfully!")
            posted_topics.append(tweet_text)
            post_count += 1

            if i < MAX_POSTS_PER_RUN - 1:
                delay = random.uniform(30, 90)
                print(f"  Waiting {delay:.0f}s before next post...")
                time.sleep(delay)

        except tweepy.TooManyRequests:
            print("[Rate limit] Pausing for 15 minutes...")
            time.sleep(900)
        except tweepy.TweepyException as e:
            print(f"  ✗ Error posting: {e}")

    save_posted_topics(posted_topics)
    print(f"\nDone. Posted {post_count} tweet(s) this run.")


# --- Entry point --------------------------------------------------------------

if __name__ == "__main__":
    run_bot()
