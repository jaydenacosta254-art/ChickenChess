# Skipper's Cinema

A small Flask + SQLite movie browser. Movie data comes from the TMDB API
(titles, posters, descriptions, runtime, ratings, genres, trailers) along with
"where to watch" links to legal streaming and rental services.

## Run it locally

```bash
pip install -r requirements.txt
cp .env.example .env          # then paste your TMDB API key into .env
python harvester.py popular --pages 5
python main.py                # open http://127.0.0.1:5000
```

Get a free API key at https://www.themoviedb.org (Settings -> API).
Never commit `.env` or the `.db` file.

## Harvester commands

```
python harvester.py popular --pages 5
python harvester.py top_rated --pages 10
python harvester.py genres                      # list genre ids
python harvester.py genre 80 --pages 5          # 80 = Crime
python harvester.py search "Scarface" --year 1983
python harvester.py search "Scarface" --all
```

Re-running is safe: movies already in the database are skipped and only get
fresh watch links. Set `TMDB_REGION` in `.env` to change the country (default US).

## Project layout

```
main.py            Flask app + database models + routes
harvester.py       fills the database from TMDB
templates/         base.html, index.html, movie.html
static/style.css   styling
```

## Hosting

GitHub Pages can't run Python. To put the site online, use a Python host such as
Render, Railway or PythonAnywhere. Start command: `gunicorn main:app`.
Set `TMDB_API_KEY` as an environment variable on the host and run the harvester
there once to fill the database.

## Attribution (required by TMDB)

This product uses the TMDB API but is not endorsed or certified by TMDB.
Watch provider data is provided by JustWatch.
