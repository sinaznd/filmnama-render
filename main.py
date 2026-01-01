from fastapi import FastAPI
import cloudscraper
from bs4 import BeautifulSoup
import re
from cachetools import TTLCache

app = FastAPI()

# کش کردن نتایج برای افزایش سرعت (ظرفیت 1000 آیتم تا 24 ساعت)
cache = TTLCache(maxsize=1000, ttl=86400)

scraper = cloudscraper.create_scraper(
    browser={
        'browser': 'chrome',
        'platform': 'linux',
        'desktop': False
    }
)

def clean_score(score_str):
    if not score_str: return ""
    return score_str.replace("%", "").strip() + "%"

def get_rt_type(score_str, is_audience):
    try:
        score = int(score_str.replace("%", "").strip())
        if is_audience:
            return "VERIFIED_HOT" if score >= 90 else "HOT" if score >= 60 else "STALE"
        else:
            return "CERTIFIED_FRESH" if score >= 75 else "FRESH" if score >= 60 else "ROTTEN"
    except:
        return "UNKNOWN"

@app.get("/")
def home():
    return {"status": "FilmNama Scraper Running on Render!"}

@app.get("/api/rt")
def get_rotten_tomatoes(title: str, year: str = "", type: str = "movie"):
    cache_key = f"{title}_{year}_{type}"
    
    # 1. بررسی کش
    if cache_key in cache:
        return cache[cache_key]

    # 2. آماده‌سازی Slug
    clean_title = title.lower().replace("&", "and").replace(":", " ").strip()
    clean_title = re.sub(r'[^a-z0-9\s]', '', clean_title)
    slug = re.sub(r'\s+', '_', clean_title)
    
    section = "m" if type == "movie" else "tv"
    
    urls_to_try = []
    if type == "movie" and year:
        urls_to_try.append(f"https://www.rottentomatoes.com/{section}/{slug}_{year}")
    urls_to_try.append(f"https://www.rottentomatoes.com/{section}/{slug}")
    if type == "tv":
        urls_to_try.append(f"https://www.rottentomatoes.com/{section}/{slug}/s01")

    data = {
        "critic_score": "", "critic_type": "UNKNOWN",
        "audience_score": "", "audience_type": "UNKNOWN", "url": ""
    }

    found = False
    for url in urls_to_try:
        try:
            print(f"Trying: {url}")
            response = scraper.get(url, timeout=6)
            
            if response.status_code == 404 or "404 - Not Found" in response.text:
                continue

            # استخراج از Score Board (روش جدید)
            soup = BeautifulSoup(response.text, 'html.parser')
            score_board = soup.find("score-board")
            
            if score_board:
                data["critic_score"] = clean_score(score_board.get("tomatometerscore", ""))
                state = score_board.get("tomatometerstate", "")
                data["critic_type"] = state.upper().replace("-", "_") if state else get_rt_type(data["critic_score"], False)

                data["audience_score"] = clean_score(score_board.get("audiencescore", ""))
                a_state = score_board.get("audiencestate", "")
                data["audience_type"] = "HOT" if a_state == "upright" else "STALE" if a_state == "spilled" else get_rt_type(data["audience_score"], True)
                
                data["url"] = url
                found = True
                break
            
            # استخراج با Regex (اگر Score Board نبود)
            content = response.text
            tm_match = re.search(r'"tomatometerScore":\s*"?(\d+)"?', content)
            am_match = re.search(r'"audienceScore":\s*"?(\d+)"?', content)
            
            if tm_match or am_match:
                if tm_match:
                    data["critic_score"] = tm_match.group(1) + "%"
                    data["critic_type"] = get_rt_type(data["critic_score"], False)
                if am_match:
                    data["audience_score"] = am_match.group(1) + "%"
                    data["audience_type"] = get_rt_type(data["audience_score"], True)
                data["url"] = url
                found = True
                break

        except Exception as e:
            print(f"Error: {e}")
            continue

    cache[cache_key] = data
    return data