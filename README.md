# Hunt Scout Engine AI

AI-assisted Amazon US private-label research platform.

**Status: milestone 4 is built (ranked opportunities, a report, a check against product rules, a count of published recalls and a reading of public interest). Next is milestone 5: suppliers and quotes.** Accounts, workspaces, roles, invitations and tenant isolation work locally. So does the Profit Lab: unit economics, three cases, sensitivity, cash timeline, risk simulation, saved scenarios and versioned Amazon fee tables. Product checks look up the US duty rate, recall history, public interest over time and exchange rates from four free public sources, each shown as working only after a real call succeeds. The Product Explorer holds the products you load from your own CSV files or add by ASIN, keeps every load as a dated reading so each product builds a history, and offers watchlists and side-by-side comparison. An adapter for the Amazon Selling Partner API is built for your own seller account (refresh a product's price, rank and offers; search the catalog), but it has never made a real call: it waits for your credentials under Data sources and is shown as working only after a real check succeeds. Research missions run in the background and survive a restart: a mission plans, screens your catalog against the categories and price band you set, reads figures again through your Amazon account when one is connected, stops to ask before it changes a constraint, and reports live what fits and what it could not do. It then works out, for each product that fits, the most one unit may cost you to land and still leave your margin; scores the product in eight parts, showing the range the score could fall in and how far its evidence can be trusted; matches its name and category against eleven rules written from US regulators' own pages, holding back the regulated kinds your mission does not allow; counts the recalls published for that kind of product and reads three years of public interest in it, once you have checked those two free sources under Data sources; argues against its own result; and writes a report you can print or open in a spreadsheet. Every sentence links to the evidence it rests on. It follows fixed rules and uses no language model, so nothing in it is charged for.

What a result is not: the scores are judgement that has not been checked against real outcomes; sales figures are the estimates in the files you import; no supplier has been asked for a price; and the rule check is words in a product's name and category matched against eleven rules, not a compliance review. No match is not a clearance, and the check knows nothing of batteries, mains power, radio, the flammability of clothing, California Proposition 65, Amazon's own restrictions, patents or trade marks. The count of recalls is a search of the Consumer Product Safety Commission's public record by words worked out from the product's name: none found is not a safety record. Each result and the report say so.

The shipped Amazon fee tables are drafts copied from Amazon's published pages. Confirm each one against its source under Reference data before relying on a looked-up fee.

## Local setup (Windows)

Prerequisites: Python 3.13, Node 24 or newer, Git.

`dev.cmd` runs `scripts\dev.ps1` without changing your PowerShell execution policy, which blocks `.ps1` files by default.

1. Get portable PostgreSQL 17 (no system install). Download the Windows x64 "binaries" zip from EDB, for example `https://get.enterprisedb.com/postgresql/postgresql-17.10-1-windows-x64-binaries.zip`, and extract its `pgsql` folder to `.tools\pgsql`.
2. Run once, from the repository root:

   ```powershell
   .\dev.cmd setup
   ```

3. Run `.\start.cmd` (or double-click it) to open both, or start each in its own terminal:

   ```powershell
   .\dev.cmd api
   .\dev.cmd web
   ```

4. Open http://127.0.0.1:3100 and create an account.

Setup writes `apps\api\.env`, including `HS_SECRET_KEY`, the key that encrypts stored data-source credentials. Keep that file: with a new key, stored credentials have to be entered again.

Missions are worked on by a background worker that starts with the API. To run it as its own process, set `HS_WORKER=off` in `apps\api\.env` and start `python -m huntscout.modules.research.worker` from `apps\api`.

`.\dev.cmd check` runs lint, type checks, tests and the web build. No test reaches the network; the real calls to the public data sources are opt-in (`HS_LIVE_TESTS=1`, see `apps\api\tests\test_live_providers.py`). Browser test: `npm run e2e` in `apps\web` after a build, with the API and web terminals stopped (it starts its own). `.\dev.cmd db-stop` stops the database.

The local database accepts any connection from this machine without a password, and sign-in is a development stand-in. Use neither for real data. The API refuses to start with development sign-in when `HS_ENV=production`.

## Documentation

- [Overview, decisions and risks](docs/00-overview-assumptions-risks.md)
- [Roadmap and milestone status](docs/17-roadmap.md)
- [Rules for Claude Code](CLAUDE.md); development subagents in `.claude/agents/`
