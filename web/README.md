# Web page

A static page (no build step) that reads the pipeline's JSON.

- `#/` leaderboard: one column per investor (Buffett live, the others "coming soon"), plus the Buffett Indicator and Treasury yield.
- `#/buffett` module view: the Buffett matrix (click a cell to filter), a sortable, searchable table of every company that passed the knockouts, and the knocked-out list with reasons.
- `#/buffett/<TICKER>` detail view: knockouts, every metric rated Ideal / OK / Poor with its rule, the three valuation methods, 10-year history and the manual checklist.

Preview locally from the repository root:

```bash
python -m http.server 8000
# open http://localhost:8000/web/   (reads ../data/buffett.json)
```

To preview without running the pipeline, generate fictional demo data:

```bash
python pipeline/tests/make_demo.py /tmp/site/data && cp -r web/* /tmp/site/
cd /tmp/site && python -m http.server 8000
```
