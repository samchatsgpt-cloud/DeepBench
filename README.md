# V5 — Pixel arcade redesign

Original pixel-art stadium and eight underground levels; compact single-column interface. Existing browser storage key is intentionally unchanged to preserve V4 daily progress. Artwork is embedded in `scripts/template.html` so rebuilding the database preserves the new visuals. The bundled data is still the 496-entry preview; if you have imported your own historical data, rebuild using your participation CSV rather than replacing the expanded index with the preview.

# Deep Bench v5 — The sports descent

A standalone team-only sports trivia preview, derived from V3. All 30 NBA and 32 NFL franchises are selectable. The initial name remains Deep Bench, pending a final brand decision.

## New in V5
- Original, self-contained vector artwork with a scout lift and eight continuous stadium levels: Game Day, The Concourse, Locker Room, Equipment Cage, Film Room, Roster Archives, Hall of Legends, The Deep Bench.
- Each point equals one foot, with a 700-foot maximum. Correct answers trigger a camera descent, depth counter, and changing level labels. Reduced-motion preferences are respected. Responsive desktop/mobile layout; no external image requests.
- The roster preview, rules and importer are unchanged. V5 uses its own local stats key. Live rarity and all-time participation data remain incomplete.

## Play or deploy
Open `index.html` directly in a browser. For GitHub + Cloudflare Pages, extract this ZIP into a repository (including `.github`), then connect it to Cloudflare Pages: no framework, no build command, output directory `.`. This is a static preview, not a production competitive game. Do not enable public competitive scoring until all-time coverage is independently verified and validation moves server-side.

- Daily mixed: seven teams, alternating leagues, fixed for the Eastern date.
- NBA and NFL practice: seven random teams, unlimited replay.
- 25-second timer; full names; accents and punctuation normalized. No answer autocomplete.
- Starter sample: 496 manually curated player-team entries (8 per franchise), not an exhaustive or independently audited roster. Unknown guesses are explicitly unverified, with no preview points, not marked definitively wrong. Scores are estimated tiers, not live frequency.
- Prior franchise names count; original Charlotte Hornets history belongs to Charlotte. ABA-only games do not count. NFL includes predecessor AFL history for current franchises. Regular season and playoffs count; preseason and practice squads do not.
- Local stats and spoiler-free sharing; no accounts, live popularity data, or global leaderboard. New storage key keeps old game results separate.

## Historical data import
Network access was unavailable when this package was built. The bulk all-time roster data has NOT been obtained. Unlike V2's modern-only downloads, V3 requires a normalized participation CSV so that roster membership alone is never mistaken for game participation. Obtain an appropriately licensed, reliable all-time game/season participation dataset for each league, covering playoffs as well as regular season. The original V2 download workflow is replaced; the new workflow does not automatically fetch third-party data.

Useful source research (verify terms and coverage before importing):
- NBA franchise players: https://github.com/swar/nba_api/blob/master/docs/nba_api/stats/endpoint_guide.md (`FranchisePlayers`, check regular/playoff splits and historical completeness). Modern AIDb source: https://aidb.si/d/nba-player-seasons-2000-present (regular season only; not sufficient alone).
- NFL historical participation: https://www.pro-football-reference.com/about/coverage.htm (coverage back to 1920; obtain permissible access/export; no scraper is supplied). nflverse snap counts: https://nflreadr.nflverse.com/reference/load_snap_counts.html (2012 onward; does not prove every appearance). nflverse licensing: https://github.com/nflverse.

Put vetted source records in `data/participation.csv`, with headers in `data/participation-template.csv`. One row per league/franchise/season/player ID/season type; use actual positive games played, not roster status. `season` is ending year for NBA and starting year for NFL. `season_type` is `REG` or `POST`. `source` is a provenance HTTPS URL. Exclude defunct franchises with no current successor, ABA-only games, preseason, and zero-game roster entries. Use explicit historical codes for ambiguous franchises (e.g. `BAL_COLTS`, `HOU_OILERS`, `STL_CARDS`, `DAL_TEXANS` for the historical Chiefs; the separate defunct 1952 Dallas Texans are not the Chiefs). Canonical team codes and supported aliases are in `scripts/build_database.py`; verify these against your source codebook and season history. Review ambiguous identities and name aliases before public use.

Run `python scripts/build_database.py --participation data/participation.csv` or GitHub Actions → Build team participation database → Run workflow after committing the vetted CSV. The importer rejects unknown team mappings, duplicate positive participation records, invalid data and fewer than 20 distinct names for any franchise. These checks are a minimum sanity check, NOT evidence of complete historical coverage. It replaces the sample with imported names, reports per-team season ranges in the embedded bank and retains the explicit incomplete-data warning. A separate historical audit of every franchise/season, game counts, identity and rights is required before any all-time claim. No network is needed to rebuild the sample: `python scripts/build_database.py`.

Run tests: `python -m unittest discover -s scripts -p 'test_*.py'`. The static answer bank is visible in browser source; server-side validation and a shared database are necessary for a fair public leaderboard.
