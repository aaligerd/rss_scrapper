import feedparser
import re
import pandas as pd
from sqlalchemy import create_engine, text
from datetime import datetime
import time
import os

# --- 1. CONFIGURATION ---
# These will be set in your Docker Compose file or .env file
DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:root@localhost:5432/rss_feed_db")
RSS_URL = "https://newseisamay.com/rss/latest.xml"
FETCH_INTERVAL = int(os.getenv("FETCH_INTERVAL", 900)) # Default 15 minutes

engine = create_engine(DB_URL)

def extract_l1_l2v2(entry):
    l1, l2 = "General", "None"
    
    # Method A: Category Tags
    if hasattr(entry, 'tags') and entry.tags:
        all_categories = []
        for t in entry.tags:
            parts = [p.strip() for p in t['term'].split(',')]
            all_categories.extend(parts)
        all_categories = [c for c in all_categories if c]
        if all_categories:
            l1 = all_categories[0]
            l2 = all_categories[1] if len(all_categories) > 1 else "None"
            return l1, l2

    # Method B: URL Fallback
    url = entry.link
    path = re.sub(r'https?://[^/]+/', '', url)
    segments = [s for s in path.split('/') if s]
    if len(segments) > 0 and not segments[0].endswith(('.cms', '.html', '.php')):
        l1 = segments[0]
        l2 = segments[1] if len(segments) > 1 and not segments[1].endswith(('.cms', '.html')) else "None"
    
    return l1, l2

def save_to_postgres(df):
    if df.empty:
        print("No new data to save.")
        return

    with engine.begin() as conn:
        # Create table if it doesn't exist (Initial setup)
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS news_articles (
                id SERIAL PRIMARY KEY,
                guid TEXT UNIQUE,
                title TEXT,
                link TEXT,
                author TEXT,
                published_at TIMESTAMP,
                l1_category TEXT,
                l2_subcategory TEXT,
                image_url TEXT,
                description TEXT,
                full_content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        conn.execute(text("CREATE TEMPORARY TABLE temp_news (LIKE news_articles INCLUDING ALL) ON COMMIT DROP"))
        df.to_sql("temp_news", con=conn, if_exists="append", index=False)

        upsert_query = text("""
            INSERT INTO news_articles (guid, title, link, author, published_at, l1_category, l2_subcategory, image_url, description, full_content)
            SELECT guid, title, link, author, published_at, l1_category, l2_subcategory, image_url, description, full_content 
            FROM temp_news
            ON CONFLICT (guid) DO NOTHING;
        """)
        
        result = conn.execute(upsert_query)
        print(f"Sync Successful: {result.rowcount} new articles added.")

def run_scraper():
    print(f"--- Scraper Started at {datetime.now()} ---")
    feed = feedparser.parse(RSS_URL)
    articles = []
    
    for entry in feed.entries:
        l1, l2 = extract_l1_l2v2(entry)
        articles.append({
            "guid": entry.id,
            "title": entry.title,
            "link": entry.link,
            "author": getattr(entry, 'author', 'Unknown'),
            "published_at": pd.to_datetime(entry.published).tz_localize(None),
            "l1_category": l1,
            "l2_subcategory": l2,
            "image_url": entry.media_content[0]['url'] if 'media_content' in entry else None,
            "description": entry.summary,
            "full_content": entry.content[0].value if 'content' in entry else ""
        })

    df_news = pd.DataFrame(articles)
    save_to_postgres(df_news)

if __name__ == "__main__":
    # Continuous Loop
    while True:
        try:
            run_scraper()
        except Exception as e:
            print(f"Error occurred: {e}")
        
        print(f"Waiting {FETCH_INTERVAL} seconds for next sync...")
        time.sleep(FETCH_INTERVAL)