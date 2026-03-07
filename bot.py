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

# Two post types: pure football content (70%) and Predictify promotion (30%)
POST_TYPE_TIP = "tip"        # Pure football prediction / analysis
POST_TYPE_PROMO = "promo"    # How Predictify AI helps with predictions


def pick_post_type() -> str:
    """Randomly pick a post type — mostly tips, sometimes promo."""
    return POST_TYPE_TIP if random.random() < 0.7 else POST_TYPE_PROMO


def generate_tweet(trending_tweets: list[str], post_type: str) -> str | None:
    """Use DeepSeek to craft an original tweet inspired by trending football content."""
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        return None

    # Combine trending content as context
    context = "\n".join(f"- {t[:200]}" for t in trending_tweets[:8])

    if post_type == POST_TYPE_TIP:
        # Pure football value — no mention of Predictify
        styles = [
            "Share a bold, specific match prediction for an upcoming game.",
            "Give a football betting tip with reasoning (e.g., over/under, BTTS, correct score).",
            "Analyze a team's recent form and predict their next result.",
            "Share a surprising stat and what it means for an upcoming match.",
            "Give a quick preview of a big match this weekend with your predicted scoreline.",
            "Highlight an underdog pick for the weekend with a brief reason why.",
            "Share an interesting head-to-head stat between two teams about to play.",
        ]
        style = random.choice(styles)
        prompt = (
            f"{style}\n\n"
            "Here are some trending football tweets for context:\n"
            f"{context}\n\n"
            "Write ONE tweet (under 250 characters) that:\n"
            "- Gives a genuine football prediction, tip, or analysis\n"
            "- Sounds like a knowledgeable football fan sharing their take\n"
            "- Includes a specific team, match, or league when possible\n"
            "- Uses 1-2 relevant hashtags at the end\n"
            "- Does NOT mention any app, product, or tool\n"
            "- Does NOT include any links or URLs\n"
            "- Is engaging enough that football fans would like or retweet it\n\n"
            "Output ONLY the tweet text, nothing else."
        )
        system_msg = (
            "You are a football analysis account. You share sharp match predictions, "
            "betting tips, and tactical insights. You sound like a real fan who watches "
            "every game — confident, opinionated, and occasionally funny."
        )
    else:
        # Predictify promo — talk about how AI/Predictify helps
        styles = [
            "Share how Predictify's AI model helped you nail a recent prediction.",
            "Talk about why data-driven predictions beat gut feeling, mentioning Predictify.",
            "Share a specific result that Predictify's algorithm predicted correctly.",
            "Explain one thing Predictify does that makes football predictions smarter.",
            "Talk about how AI is changing football predictions, and how Predictify is leading it.",
            "Share your experience using Predictify for weekend match predictions.",
        ]
        style = random.choice(styles)
        prompt = (
            f"{style}\n\n"
            "Here are some trending football tweets for context:\n"
            f"{context}\n\n"
            "Write ONE tweet (under 250 characters) that:\n"
            "- Talks about how Predictify (an AI football prediction tool) helps with predictions\n"
            "- Sounds authentic and personal, not like an advertisement\n"
            "- Can mention a specific match or league for relevance\n"
            "- Uses 1-2 relevant hashtags at the end\n"
            "- Does NOT include any links or URLs\n"
            "- Is engaging enough that football fans would like or retweet it\n\n"
            "Output ONLY the tweet text, nothing else."
        )
        system_msg = (
            "You are @predictifyfoot on X — a football predictions account powered by AI. "
            "You share how Predictify helps you make better predictions. "
            "Your tone is personal and genuine — like someone who genuinely uses the tool, "
            "not a corporate account. Sometimes you're excited, sometimes casually impressed."
        )

    payload = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": system_msg},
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

FALLBACK_TIPS = [
    "Spurs at home have been leaking goals — expecting over 2.5 in their next match. The defense just isn't there right now. #PremierLeague",
    "Don't sleep on the draw this weekend. Three of the last five head-to-heads ended level. #FootballTips",
    "BTTS has hit in 7 of their last 10 away games. The pattern is too strong to ignore. #FootballPrediction",
    "Everyone's backing the favourite, but the xG numbers say this one is closer than the odds suggest. #SoccerBetting",
    "Home form vs away form tells two very different stories here. I'm backing the upset. #MatchPrediction",
    "Clean sheet? Not a chance. Both teams have scored in 8 of their last 10 meetings. #FootballTips",
    "The over 1.5 first-half goals line looks great value this weekend. Early pressure from both sides expected. #FootballPrediction",
    "Form says home win, but the stats say draw. Going with the numbers on this one. #FootballOdds",
]

FALLBACK_PROMOS = [
    "Ran this weekend's fixtures through Predictify and it flagged two results I wouldn't have spotted myself. AI sees what we miss. #FootballPrediction",
    "Three weeks in a row Predictify's model has outperformed my gut feeling. Starting to trust the algorithm more than my instincts. #FootballTips",
    "The thing about Predictify is it doesn't care about hype. It just looks at the data. That's why it keeps getting results right. #SoccerBetting",
    "Used Predictify to compare expected goals vs actual goals this season. Some teams are due for a correction. #MatchPrediction",
    "Predictify caught something interesting — big gap between a team's xG and results. Regression incoming. #FootballPrediction",
    "People ask how I pick my weekend accas. Honestly? I start with Predictify's data and go from there. #FootballTips",
    "AI football predictions still feel weird to some people, but Predictify has been scarily accurate this month. #FootballOdds",
    "Just checked Predictify for the midweek fixtures. A couple of confident picks already standing out. #ChampionsLeague",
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

        post_type = pick_post_type()
        print(f"  Type: {'Football tip' if post_type == POST_TYPE_TIP else 'Predictify promo'}")

        tweet_text = generate_tweet(trending_texts, post_type)

        if not tweet_text:
            fallbacks = FALLBACK_TIPS if post_type == POST_TYPE_TIP else FALLBACK_PROMOS
            tweet_text = random.choice(fallbacks)
            print("  Using fallback tweet.")

        # Check for duplicate content
        if tweet_text in posted_topics:
            print("  Duplicate detected, trying fallback.")
            fallbacks = FALLBACK_TIPS if post_type == POST_TYPE_TIP else FALLBACK_PROMOS
            tweet_text = random.choice(fallbacks)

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
