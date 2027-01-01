# dot.kamal.sh

A Cloudflare Worker that gives the installers a short URL:

```bash
curl -fsSL https://dot.kamal.sh | bash      # Linux / WSL: install.sh
```

```powershell
irm https://dot.kamal.sh | iex              # Windows: windows/install.ps1
```

The same URL serves `install.sh` to curl/wget and `windows/install.ps1` to PowerShell
(by User-Agent), and shows browsers the configurator page. `/linux` and `/windows` pick
a script explicitly. Both scripts come from the release tag of the deployed version, so the page, the
installers and the package always match. `/version` says which release is live.

## The page (`public/`): a tool board

A static page, no build step and no outside requests (fonts, icons and screenshots are self-hosted; CSP is set in
`worker.js`). It shows what a computer gets, and people edit that (spec 0029). Nothing is sent.

- **Order:** your system, *What is it for?*, the board, the bar with the command, then the proof.
- **The board** has every tool in a fixed place. One you get is on the board, one you don't is a painted outline, and
  one that can't run is an outline with the reason. A new app in `config.yaml` appears by itself.
- **Names and icons** are in `public/tools.json`, by app name, winget ID or `toolset:<name>`: `image` is the project's
  own logo in `public/icons/` (128 px webp; `full` when it fills the tile), `icon` a one-colour logo from
  [Simple Icons](https://simpleicons.org) or a symbol from [Material Design Icons](https://pictogrammers.com/library/mdi/)
  (`mdi-…`) for a tool without a readable logo. An app that isn't there gets its own name and a letter; a test asks for
  an icon. Logos only name the app; credit each in `public/credits.txt`.
- **What is left:** `questions` in `logic.js` lists what the installer detects and still asks. Change it with the
  questions in `dotsmith/commands/onboard.py` or `windows/install.ps1`.
- **Everything in the command is visible.** What the board can't show (hardware, settings, hardening from a link)
  is listed under it by `extras` in `logic.js`.
- Without choices, or with only a system picked, the command is the plain one. With them it carries the preset plus only what differs, so
  a preset keeps improving after someone copied the command. Choices live in the URL and in `localStorage`
  (`dot.v2`); *Start over* clears both.
- One light look on purpose. Keyboard-only works, reduced motion is respected.
- **Screenshots** in `public/shots/` are of the real setups in an empty account: no names, networks or drives.
- The system filters the tools by each app's `families` (`debian`, `fedora`, `omarchy`); the installer detects the real one
  itself. What an option can't do on a system comes from `rules` in `config.yaml`.
- A setup link's query (spec 0014) is checked here (2 KB, `A-Za-z0-9.,=&+-_`), then added to the
  served `install.sh` as one `DOT_LINK='…'` line; PowerShell gets a one-line wrapper calling
  `install.ps1 -Link`. Without a query the script is served unchanged.
- `catalog.json` is generated: `dotsmith catalog > web/public/catalog.json`
  (a test fails when it is stale). Add an app or persona in `config.yaml` (with `about:`),
  regenerate, and release.
- `logic.js` builds the commands; `app.js` draws the page. Tests: `node --test tests/web/*.test.mjs`.
- Preview locally: `cd web && wrangler dev --local-protocol https`.
- Fonts: Barlow, Barlow Condensed and JetBrains Mono, SIL Open Font License 1.1, via Fontsource.

## Deploy

Every release deploys the site: [how a release works](../docs/managing.md#releasing). By hand, only to repair
it, from a checkout of the release's tag (`kamal.sh` is on Cloudflare, so the Worker owns the subdomain):

```bash
cd web && CLOUDFLARE_ACCOUNT_ID=… wrangler deploy --var VERSION:X.Y.Z
python3 -m tools.live_check X.Y.Z    # from the repo root
```

To use another hostname, change `routes` in `wrangler.toml` and the URLs in `README.md`, `docs/`,
`install.sh`, `windows/install.ps1`, `web/` and `tools/live_check.py`.
