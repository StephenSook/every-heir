# Porting Every Heir

This page lists the work to use another state's law.

### Port it to another state

The web page, the command line and both phone apps (iPhone 1.6 and Android 1.6.0) cover land in eight states, each under its own statute. Georgia's law lives in one file, `rules/georgia.json`, which `load_rules` in `src/everyheir/rules.py` reads, and the court families in `families/` and the full sealed court check are Georgia's. The other seven states each have a rules file in `rules/`, read by `src/everyheir/states/rules.py`, and a smaller sealed court check covers four New York opinions in `state-courts/`. Each Georgia rule era has its dates, the values the engine settles with (whether a spouse takes, the spouse's floor, whether a widow elects), and the statute lines behind them, each quoted word for word from a file under `sources/` with its SHA-256 in `sources/manifest.json`. A port along Georgia's path would go like this:

1. Fetch the other state's statute text into `sources/` with `scripts/fetch_sources.py`, so each file is pinned by its hash.
2. Write that state's eras in a rules file shaped like `rules/georgia.json`, and point `load_rules` at it. An era whose quotes don't match their source file isn't verified, and the engine refuses every death in it.
3. Keep the quote ids the engine keys on, like `spouse-and-descendants`, `children-first-degree` and `nearest-degree`. A rule Georgia's eras never had, such as community property, needs new engine code.
4. Have a person read each era's quotes and record it with `scripts/record_person_check.py`. Without a recorded check, an era is refused on the release path.
5. Encode a few of that state's court cases as families and run `uv run everyheir check-opinions` against the court's own figures.
