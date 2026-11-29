# Electronic Charts Map

A world map of how many electronic tracks appear in each country's Apple Music top 100, updated automatically every day.

## What's in here

| File | What it does |
| --- | --- |
| `fetch_charts.py` | Downloads each country's chart from Apple's free public feed and counts electronic songs |
| `.github/workflows/collect.yml` | Runs the script every day on GitHub's servers and saves the results |
| `index.html` | The map page, with a date slider and a Play button |
| `data/electronic_share.csv` | One row per country per day (created on the first run) |
| `data/tracks.csv` | Every charting song with its genres, for your own analysis (created on the first run) |

## Setup (about 10 minutes)

1. **Create a repository.** On github.com, click New repository, name it (for example `edm-map`), make it Public, and create it.
2. **Upload the files.** Click "uploading an existing file" and drag in everything from this folder, including the hidden `.github` folder. On a Mac, press Cmd+Shift+. in Finder to show hidden folders.
3. **Turn on the map page.** Go to Settings > Pages. Under "Build and deployment," choose "Deploy from a branch," pick `main` and `/ (root)`, and save. Your map will be at `https://<your-username>.github.io/<repo-name>/`.
4. **Run the collector once by hand.** Go to the Actions tab, click "Collect daily charts," then "Run workflow." After about a minute, `data/` will have today's numbers, and the map shows them after the Pages site updates (another minute or two).
5. **Done.** It now runs every day at about 6am Pacific. Each new day adds a stop on the slider.

If a run fails, GitHub emails you. The script only fails when no country returns data at all.

## Changing the rules

- **What counts as electronic:** edit `ELECTRONIC_KEYWORDS` at the top of `fetch_charts.py`. A song counts if any of its genre tags contains one of those words. Apple has no "EDM" tag, so its "Dance" and "Electronic" tags stand in for it. "Dancehall" is excluded on purpose.
- **Which countries:** edit `COUNTRIES`. Each entry needs Apple's two-letter code, a name, and the three-digit ISO numeric code the map uses.

## Notes for the paper

- The chart reflects Apple Music listeners only, and Apple's market share varies a lot by country.
- Genre tags are assigned by labels and distributors, not by listening. A pop song with a house beat may be tagged Pop.
- "Dance" is broad and can include dance-pop. Use `data/tracks.csv` to check what the rule actually catches and adjust it if needed.

## Using it in Figma Sites

The map lives at your GitHub Pages address. In Figma Sites you can link to that address, or embed it if your plan supports embedding external pages. Either way, the data keeps updating on GitHub, so you never re-export anything.
