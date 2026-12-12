"""
TMDB Harvester (v4)
-------------------
Fills your Category / Entities / Video tables with movie data from the TMDB API:
title, poster, description, runtime, rating, genre, trailer, and "where to watch"
links for legal streaming/rental services.

Usage (run from your project folder):
    python harvester.py popular --pages 5
    python harvester.py top_rated --pages 10
    python harvester.py now_playing
    python harvester.py genre 80 --pages 5          # 80 = Crime
    python harvester.py search "Scarface"
    python harvester.py search "Scarface" --year 1983
    python harvester.py search "Scarface" --all     # add every match, not just the top one
    python harvester.py genres                      # list genre ids

Setup: see README.md
"""
import os
import sys
import json
import time
import argparse
import requests
from dotenv import load_dotenv

# ---- adjust this import to match your project ------------------------------
from main import app, Entities, Category, Video, db
# -----------------------------------------------------------------------------

load_dotenv()
API_KEY = os.environ.get('TMDB_API_KEY')
REGION = os.environ.get('TMDB_REGION', 'US')      # country for "where to watch"
API = 'https://api.themoviedb.org/3'
IMG = 'https://image.tmdb.org/t/p/w500'

if not API_KEY:
    sys.exit('Missing TMDB_API_KEY. Copy .env.example to .env and add your key.')


# ------------------------------------------------------------------ API helpers
def tmdb(path, **params):
    params['api_key'] = API_KEY
    for attempt in range(3):
        r = requests.get(f'{API}{path}', params=params, timeout=15)
        if r.status_code == 429:                   # rate limited, wait and retry
            time.sleep(int(r.headers.get('Retry-After', 2)))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError('TMDB rate limit: gave up after 3 tries')


def trailer_url(details):
    for v in details.get('videos', {}).get('results', []):
        if v.get('site') == 'YouTube' and v.get('type') == 'Trailer':
            return f"https://www.youtube.com/embed/{v['key']}"
    return ''


def watch_info(movie_id):
    """Returns (link, json_string) for the configured region.
    link  -> TMDB's watch page for the movie (powered by JustWatch)
    json  -> {"flatrate": ["Netflix"], "rent": ["Apple TV"], "buy": [...]}"""
    data = tmdb(f'/movie/{movie_id}/watch/providers').get('results', {}).get(REGION)
    if not data:
        return '', ''
    out = {}
    for kind in ('flatrate', 'free', 'ads', 'rent', 'buy'):
        names = [p['provider_name'] for p in data.get(kind, [])]
        if names:
            out[kind] = names
    return data.get('link', ''), json.dumps(out)


# ------------------------------------------------------------------ DB helpers
def get_category_id(name):
    cat = Category.query.filter_by(name=name).first()
    if not cat:
        cat = Category(name=name)
        db.session.add(cat)
        db.session.commit()
    return cat.id


def get_entity_id(name, thumbnail, category_id):
    ent = Entities.query.filter_by(name=name).first()
    if not ent:
        ent = Entities(name=name, thumbnail=thumbnail, category_id=category_id)
        db.session.add(ent)
        db.session.commit()
    return ent.id


def set_watch_fields(video, link, providers):
    # Only written if you added these columns to your Video model (see README).
    if hasattr(Video, 'watch_link'):
        video.watch_link = link
    if hasattr(Video, 'watch_providers'):
        video.watch_providers = providers


# ------------------------------------------------------------------ core
def add_movie(movie_id):
    d = tmdb(f'/movie/{movie_id}', append_to_response='videos')
    title = d['title']
    year = (d.get('release_date') or '')[:4]
    # Same title can exist twice (Scarface 1932 / 1983), so include the year
    # when a different movie already uses the title.
    existing = Video.query.filter_by(title=title).first()
    if existing:
        if (existing.release_date or '')[:4] == year:
            link, providers = watch_info(movie_id)      # refresh watch info
            set_watch_fields(existing, link, providers)
            db.session.commit()
            print(f'[=] Already have {title} ({year}), refreshed watch links')
            return False
        title = f'{title} ({year})'
        if Video.query.filter_by(title=title).first():
            return False

    genre = d['genres'][0]['name'] if d.get('genres') else 'Uncategorized'
    thumb = IMG + d['poster_path'] if d.get('poster_path') else ''
    category_id = get_category_id(genre)
    entity_id = get_entity_id(title, thumb, category_id)
    link, providers = watch_info(movie_id)

    video = Video(
        title=title,
        description=d.get('overview', ''),
        video_src=trailer_url(d),
        isMovie=1,
        release_date=d.get('release_date', ''),
        views=0,
        duration=f"{d.get('runtime') or 0} min",
        season=0,
        episode=0,
        rating=str(round(d.get('vote_average', 0), 1)),
        quality='',
        video_id=entity_id,
    )
    set_watch_fields(video, link, providers)
    db.session.add(video)
    db.session.commit()
    print(f'[+] Added {title}')
    return True


def harvest_list(path, pages, **params):
    for page in range(1, pages + 1):
        results = tmdb(path, page=page, **params).get('results', [])
        if not results:
            break
        print(f'--- page {page} ---')
        for m in results:
            try:
                add_movie(m['id'])
            except Exception as e:
                db.session.rollback()
                print('[-] Skipped', m.get('title'), '|', e)
            time.sleep(0.1)


def add_by_title(query, year=None, add_all=False):
    params = {'query': query}
    if year:
        params['year'] = year
    results = tmdb('/search/movie', **params).get('results', [])
    if not results:
        print('No matches for', query)
        return
    for m in results[:5]:
        print(f"  {m['id']:>8}  {m['title']} ({(m.get('release_date') or '????')[:4]})")
    for m in (results[:5] if add_all else results[:1]):
        add_movie(m['id'])


def list_genres():
    for g in tmdb('/genre/movie/list')['genres']:
        print(f"{g['id']:>6}  {g['name']}")


# ------------------------------------------------------------------ CLI
if __name__ == '__main__':
    p = argparse.ArgumentParser(description='TMDB movie harvester')
    p.add_argument('mode', choices=['popular', 'top_rated', 'now_playing',
                                    'upcoming', 'genre', 'search', 'genres'])
    p.add_argument('value', nargs='?', help='genre id, or search text')
    p.add_argument('--pages', type=int, default=3, help='pages to pull (20 movies each)')
    p.add_argument('--year', type=int, help='narrow a search to a release year')
    p.add_argument('--all', action='store_true', help='search: add top 5 matches')
    args = p.parse_args()

    with app.app_context():
        if args.mode in ('popular', 'top_rated', 'now_playing', 'upcoming'):
            harvest_list(f'/movie/{args.mode}', args.pages)
        elif args.mode == 'genre':
            if not args.value:
                sys.exit('Give a genre id, e.g. python harvester.py genre 80')
            harvest_list('/discover/movie', args.pages,
                         with_genres=args.value, sort_by='popularity.desc')
        elif args.mode == 'search':
            if not args.value:
                sys.exit('Give a title, e.g. python harvester.py search "Scarface"')
            add_by_title(args.value, args.year, args.all)
        elif args.mode == 'genres':
            list_genres()
