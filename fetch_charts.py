"""
Daily collector: how many electronic tracks are in each country's Apple Music top songs?

Data source: Apple's free, public chart feed (no account or API key needed):
  https://rss.applemarketingtools.com/api/v2/{country}/music/most-played/{size}/songs.json

Each run appends one row per country to two CSV files:
  data/electronic_share.csv  -> date, country, share of electronic tracks (drives the map)
  data/tracks.csv            -> every charting song with its genres (for your own analysis)

Run locally:  python fetch_charts.py
"""

import csv
import datetime as dt
import sys
import time
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# 1. YOUR RULE FOR WHAT COUNTS AS "ELECTRONIC"
# ---------------------------------------------------------------------------
# A song counts as electronic if ANY of its genre tags contains one of these
# words (case-insensitive). Apple has no "EDM" tag; its closest tags are
# "Dance" and "Electronic", so those stand in for EDM.
ELECTRONIC_KEYWORDS = [
    "dance",          # Apple's main EDM tag (stands in for "EDM")
    "electronic",     # Apple's other EDM tag, also matches "Electronica"
    "dubstep",
    "house",
    "techno",
    "trance",
    "synthwave",
    "ambient",
    "drum & bass",
    "drum and bass",
    "drum 'n' bass",
]

# Words that should NOT count even if a keyword above appears inside them.
# Example: "Dancehall" is Jamaican reggae-style music, not EDM.
EXCLUDE_KEYWORDS = [
    "dancehall",
]

# ---------------------------------------------------------------------------
# 2. COUNTRIES TO TRACK
# ---------------------------------------------------------------------------
# (Apple storefront code, country name, ISO numeric code used by the map file)
COUNTRIES = [
    ("us", "United States", "840"), ("ca", "Canada", "124"), ("mx", "Mexico", "484"),
    ("br", "Brazil", "076"), ("ar", "Argentina", "032"), ("cl", "Chile", "152"),
    ("co", "Colombia", "170"), ("pe", "Peru", "604"),
    ("gb", "United Kingdom", "826"), ("ie", "Ireland", "372"), ("fr", "France", "250"),
    ("de", "Germany", "276"), ("nl", "Netherlands", "528"), ("be", "Belgium", "056"),
    ("es", "Spain", "724"), ("pt", "Portugal", "620"), ("it", "Italy", "380"),
    ("ch", "Switzerland", "756"), ("at", "Austria", "040"), ("se", "Sweden", "752"),
    ("no", "Norway", "578"), ("dk", "Denmark", "208"), ("fi", "Finland", "246"),
    ("pl", "Poland", "616"), ("cz", "Czechia", "203"), ("hu", "Hungary", "348"),
    ("ro", "Romania", "642"), ("gr", "Greece", "300"), ("ua", "Ukraine", "804"),
    ("tr", "Turkey", "792"), ("il", "Israel", "376"), ("ae", "United Arab Emirates", "784"),
    ("sa", "Saudi Arabia", "682"), ("eg", "Egypt", "818"), ("za", "South Africa", "710"),
    ("ng", "Nigeria", "566"), ("ke", "Kenya", "404"), ("in", "India", "356"),
    ("cn", "China", "156"), ("jp", "Japan", "392"), ("kr", "South Korea", "410"),
    ("tw", "Taiwan", "158"), ("th", "Thailand", "764"), ("vn", "Vietnam", "704"),
    ("ph", "Philippines", "608"), ("id", "Indonesia", "360"), ("my", "Malaysia", "458"),
    ("au", "Australia", "036"), ("nz", "New Zealand", "554"),
]

CHART_SIZE = 100  # top 100 songs; drop to 50 if Apple ever rejects 100
FEED_URL = "https://rss.applemarketingtools.com/api/v2/{cc}/music/most-played/{size}/songs.json"

DATA_DIR = Path(__file__).parent / "data"
SHARE_CSV = DATA_DIR / "electronic_share.csv"
TRACKS_CSV = DATA_DIR / "tracks.csv"

SHARE_FIELDS = ["date", "country_code", "country", "iso_numeric",
                "total_tracks", "electronic_tracks", "electronic_share"]
TRACK_FIELDS = ["date", "country_code", "rank", "title", "artist", "genres", "is_electronic"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def genre_names(song: dict) -> list[str]:
    """Return a song's genre tags as plain strings, minus Apple's generic 'Music' tag."""
    names = []
    for g in song.get("genres", []) or []:
        name = g.get("name") if isinstance(g, dict) else str(g)
        if name and name.strip().lower() != "music":
            names.append(name.strip())
    return names


def is_electronic(genres: list[str]) -> bool:
    for g in genres:
        low = g.lower()
        if any(x in low for x in EXCLUDE_KEYWORDS):
            continue
        if any(k in low for k in ELECTRONIC_KEYWORDS):
            return True
    return False


def fetch_chart(cc: str) -> list[dict] | None:
    """Download one country's chart. Returns the list of songs, or None on failure."""
    url = FEED_URL.format(cc=cc, size=CHART_SIZE)
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=20)
            if r.status_code == 404:
                return None  # Apple doesn't publish a chart for this country
            r.raise_for_status()
            return r.json().get("feed", {}).get("results", [])
        except (requests.RequestException, ValueError) as e:
            print(f"  {cc}: attempt {attempt + 1} failed ({e})", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
    return None


def already_collected(date: str) -> set[str]:
    """Countries already saved for this date, so re-running the same day doesn't duplicate rows."""
    if not SHARE_CSV.exists():
        return set()
    with SHARE_CSV.open(newline="", encoding="utf-8") as f:
        return {row["country_code"] for row in csv.DictReader(f) if row["date"] == date}


def append_rows(path: Path, fields: list[str], rows: list[dict]) -> None:
    new_file = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def summarize(date: str, cc: str, name: str, iso: str, songs: list[dict]):
    """Turn one country's chart into a share row plus one row per track."""
    track_rows, n_elec = [], 0
    for rank, song in enumerate(songs, start=1):
        genres = genre_names(song)
        elec = is_electronic(genres)
        n_elec += elec
        track_rows.append({
            "date": date, "country_code": cc, "rank": rank,
            "title": song.get("name", ""), "artist": song.get("artistName", ""),
            "genres": "|".join(genres), "is_electronic": int(elec),
        })
    total = len(songs)
    share_row = {
        "date": date, "country_code": cc, "country": name, "iso_numeric": iso,
        "total_tracks": total, "electronic_tracks": n_elec,
        "electronic_share": round(n_elec / total, 4) if total else "",
    }
    return share_row, track_rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    DATA_DIR.mkdir(exist_ok=True)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    done = already_collected(today)

    share_rows, track_rows, missing = [], [], []
    for cc, name, iso in COUNTRIES:
        if cc in done:
            continue
        songs = fetch_chart(cc)
        if not songs:
            missing.append(cc)
            continue
        s, t = summarize(today, cc, name, iso, songs)
        share_rows.append(s)
        track_rows.extend(t)
        print(f"{cc}: {s['electronic_tracks']}/{s['total_tracks']} electronic")
        time.sleep(0.5)  # be polite to Apple's servers

    append_rows(SHARE_CSV, SHARE_FIELDS, share_rows)
    append_rows(TRACKS_CSV, TRACK_FIELDS, track_rows)

    print(f"\nSaved {len(share_rows)} countries for {today}.")
    if missing:
        print(f"No chart returned for: {', '.join(missing)}")
    # Fail the run only if nothing at all came back, so GitHub emails you.
    return 0 if share_rows or done else 1


if __name__ == "__main__":
    sys.exit(main())
