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

## Configurator page (`public/`)

A static page, no build step and no outside requests (fonts are self-hosted, see
`public/fonts/`; CSP is set in `worker.js`). The order is: your system, the command with a *Copy*
button, then every choice in named groups (specs 0023 and 0026). Nothing is sent; names come only from
`public/catalog.json`.

- *Choose what you get* works like a settings app: a list of groups, each with its current value, and one open
  beside it. The groups come from `steps` in `logic.js`; Windows has fewer. Options the rules forbid show the
  reason. A new choice goes into the group it belongs to; nothing goes behind a "more" button.
- Without choices, or with only a system picked, the command is the plain one. With them it carries the preset plus only what differs, so
  a preset keeps improving after someone copied the command. Choices live in the URL and in `localStorage`
  (`dot.v2`); *Start over* clears both.
- Dark, with a light theme for `prefers-color-scheme: light`; keyboard-only works, reduced motion is
  respected. Keep the top calm: something new goes into a group.
- The system step filters the app list by each app's `families`; the installer detects the real one itself.
- A setup link's query (spec 0014) is checked here (2 KB, `A-Za-z0-9.,=&+-_`), then added to the
  served `install.sh` as one `DOT_LINK='…'` line; PowerShell gets a one-line wrapper calling
  `install.ps1 -Link`. Without a query the script is served unchanged.
- `catalog.json` is generated: `dotsmith catalog > web/public/catalog.json`
  (a test fails when it is stale). Add an app or persona in `config.yaml` (with `about:`),
  regenerate, and release.
- `logic.js` builds the commands; `app.js` draws the page. Tests: `node --test tests/web/*.test.mjs`.
- Preview locally: `cd web && wrangler dev --local-protocol https`.
- Font: JetBrains Mono, SIL Open Font License 1.1, via Fontsource (body text uses the system font).

## Deploy

Every release deploys the site: [how a release works](../docs/managing.md#releasing). By hand, only to repair
it, from a checkout of the release's tag (`kamal.sh` is on Cloudflare, so the Worker owns the subdomain):

```bash
cd web && CLOUDFLARE_ACCOUNT_ID=… wrangler deploy --var VERSION:X.Y.Z
python3 -m tools.live_check X.Y.Z    # from the repo root
```

To use another hostname, change `routes` in `wrangler.toml` and the URLs in `README.md`, `docs/`,
`install.sh`, `windows/install.ps1`, `web/` and `tools/live_check.py`.
