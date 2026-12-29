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
`public/fonts/`; CSP is set in `worker.js`). A visitor picks a role, toolsets and apps
and gets a command such as
`curl -fsSL https://dot.kamal.sh | bash -s -- --preset fullstack-developer --role server`.
Nothing is stored or sent; names come only from `public/catalog.json`.

- The page is a step-by-step wizard (spec 0015): quick-start presets, then OS, hardware, use, toolsets, apps and advanced steps. Options the rules forbid stay visible but disabled, with the reason; the Use step also offers the sway window manager (`wm=sway`, Linux desktops only); choices live in the URL and in `localStorage` (`dot.v1`), and *Start over* clears both.
- The quick-start row is the preset picker (`config/presets/` in the repo); the command is `--preset NAME` plus only the
  flags that differ, so a preset keeps improving after someone copied the command. Look: terminal-native,
  dark with a light theme for `prefers-color-scheme: light`; keyboard-only works, reduced motion is respected.
- Step 4 has a distro picker (Debian family or Fedora) that filters the app list by each app's
  `families`; it never changes the command, because the installer detects the distro itself. Next to
  the command, three OS-specific steps say how to run it (on Windows: any PowerShell window).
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
