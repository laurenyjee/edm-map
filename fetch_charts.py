"""
Daily collector: how many electronic tracks are in each country's Apple Music top songs?

Data source: Apple's free, public chart feed (no account or API key needed):
  https://rss.applemarketingtools.com/api/v2/{country}/music/most-played/{size}/songs.json

Each run saves:
  data/tracks/YYYY-MM-DD.csv -> every charting song that day, with its genre tags
  data/electronic_share.csv  -> share of electronic songs per country per day (drives the map)

The share file is rebuilt from ALL the daily track files on every run, using the
rule below. So if you change the rule, every past day is recalculated too.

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
# (case-insensitive). Apple has no "EDM" tag; its closest tags are "Dance" and
# "Electronic", so those stand in for EDM.
#
# Apple writes genre tags in each country's own language (Japan: ダンス,
# Korea: 댄스, Germany: Elektronisch...), so each genre is listed in several
# languages. Short stems like "elektr" catch Elektronisch, Elektronik, etc.
ELECTRONIC_KEYWORDS = [
    # English, plus stems for European spellings of "electronic"
    "dance", "electr", "elektr", "électr", "elettr", "eletr",
    "dubstep", "house", "techno", "trance", "synthwave", "ambient",
    "drum & bass", "drum and bass", "drum 'n' bass",
    # Japanese
    "ダンス", "エレクトロ", "ハウス", "テクノ", "トランス", "ダブステップ",
    "アンビエント", "ドラムンベース",
    # Korean
    "댄스", "일렉트로", "하우스", "테크노", "트랜스", "덥스텝", "앰비언트",
    "드럼 앤 베이스",
    # Chinese (simplified and traditional)
    "舞曲", "电子", "電子", "浩室", "科技舞曲", "迷幻舞曲", "回响贝斯", "迴響貝斯",
    "氛围", "氛圍", "鼓打贝斯", "鼓打貝斯",
]

# Tags that should NOT count even if a keyword above appears inside them.
# "Dancehall" is Jamaican reggae-style music, not EDM.
EXCLUDE_KEYWORDS = [
    "dancehall", "ダンスホール", "댄스홀",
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
# Apple's feed lives here (rss.applemarketingtools.com redirects to it).
FEED_URL = "https://rss.marketingtools.apple.com/api/v2/{cc}/music/most-played/{size}/songs.json"

DATA_DIR = Path(__file__).parent / "data"
TRACKS_DIR = DATA_DIR / "tracks"              # one file per day keeps files small
SHARE_CSV = DATA_DIR / "electronic_share.csv"
LEGACY_TRACKS_CSV = DATA_DIR / "tracks.csv"   # older single-file format, converted automatically

SHARE_FIELDS = ["date", "country_code", "country", "iso_numeric",
                "total_tracks", "electronic_tracks", "electronic_share"]
TRACK_FIELDS = ["date", "country_code", "rank", "title", "artist", "genres", "is_electronic"]

COUNTRY_INFO = {cc: (name, iso) for cc, name, iso in COUNTRIES}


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
            r = requests.get(url, timeout=30)
            if r.status_code == 404:
                return None  # Apple doesn't publish a chart for this country
            r.raise_for_status()
            return r.json().get("feed", {}).get("results", [])
        except (requests.RequestException, ValueError) as e:
            print(f"  {cc}: attempt {attempt + 1} failed ({type(e).__name__}), retrying")
            time.sleep(3 * (attempt + 1))
    return None


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def convert_legacy_tracks() -> None:
    """Split the old single tracks.csv into one file per day (runs once, then deletes it)."""
    rows = read_csv(LEGACY_TRACKS_CSV)
    if not rows:
        return
    by_date: dict[str, list[dict]] = {}
    for row in rows:
        by_date.setdefault(row["date"], []).append(row)
    for date, day_rows in by_date.items():
        path = TRACKS_DIR / f"{date}.csv"
        if not path.exists():
            write_csv(path, TRACK_FIELDS, day_rows)
    LEGACY_TRACKS_CSV.unlink()
    print(f"Converted tracks.csv into {len(by_date)} daily file(s).")


def rebuild_shares() -> int:
    """Recompute every country's share for every day from the saved songs, using today's rule."""
    out = []
    for path in sorted(TRACKS_DIR.glob("*.csv")):
        rows = read_csv(path)
        counts: dict[str, list[int]] = {}
        for row in rows:
            genres = [g for g in row["genres"].split("|") if g]
            elec = is_electronic(genres)
            row["is_electronic"] = int(elec)  # keep the per-song flag in sync with the rule
            c = counts.setdefault(row["country_code"], [0, 0])
            c[0] += 1
            c[1] += elec
        write_csv(path, TRACK_FIELDS, rows)
        date = path.stem
        for cc, (total, n_elec) in counts.items():
            name, iso = COUNTRY_INFO.get(cc, (cc.upper(), ""))
            out.append({
                "date": date, "country_code": cc, "country": name, "iso_numeric": iso,
                "total_tracks": total, "electronic_tracks": n_elec,
                "electronic_share": round(n_elec / total, 4) if total else "",
            })
    write_csv(SHARE_CSV, SHARE_FIELDS, out)
    return len(out)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> int:
    TRACKS_DIR.mkdir(parents=True, exist_ok=True)
    convert_legacy_tracks()

    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    today_path = TRACKS_DIR / f"{today}.csv"
    today_rows = read_csv(today_path)
    done = {row["country_code"] for row in today_rows}  # re-running the same day skips these

    missing, added = [], 0
    for cc, name, _iso in COUNTRIES:
        if cc in done:
            continue
        songs = fetch_chart(cc)
        if not songs:
            missing.append(cc)
            continue
        n_elec = 0
        for rank, song in enumerate(songs, start=1):
            genres = genre_names(song)
            elec = is_electronic(genres)
            n_elec += elec
            today_rows.append({
                "date": today, "country_code": cc, "rank": rank,
                "title": song.get("name", ""), "artist": song.get("artistName", ""),
                "genres": "|".join(genres), "is_electronic": int(elec),
            })
        added += 1
        print(f"{cc}: {n_elec}/{len(songs)} electronic")
        time.sleep(0.5)  # be polite to Apple's servers

    if today_rows:
        write_csv(today_path, TRACK_FIELDS, today_rows)
    n_rows = rebuild_shares()

    print(f"\nAdded {added} countries for {today}; map file now has {n_rows} rows.")
    if missing:
        print(f"No chart returned for: {', '.join(missing)}")
    # Fail the run only if nothing at all came back, so GitHub emails you.
    return 0 if added or done else 1


if __name__ == "__main__":
    sys.exit(main())
