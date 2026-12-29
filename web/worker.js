// Cloudflare Worker behind https://dot.kamal.sh: one short URL for both installers.
//
//   curl -fsSL https://dot.kamal.sh | bash        Linux / WSL  -> install.sh
//   irm https://dot.kamal.sh | iex                Windows      -> windows/install.ps1
//
// The same URL serves the right script by User-Agent (PowerShell's contains
// "PowerShell/"); a browser gets the configurator page from public/ (static assets).
// /linux and /windows pick a script explicitly. Anything else is looked up in public/,
// then sent to the GitHub repo. /version says which release is live. Deployed by
// .github/workflows/deploy.yaml with every release (see web/README.md).

const REPO = "https://github.com/devcrypted/dotsmith";
// One release for everything (spec 0022): deploy.yaml passes the version, and both scripts come from
// its tag. Without one (a local preview) they come from `main`.
const version = (env) => (/^\d+\.\d+\.\d+$/.test(env.VERSION ?? "") ? env.VERSION : "");
const raw = (env) => `https://raw.githubusercontent.com/devcrypted/dotsmith/${version(env) ? `v${version(env)}` : "main"}`;
const SCRIPTS = {
  linux: "/install.sh",
  windows: "/windows/install.ps1",
};

// A setup link (spec 0014): the same checks as dotsmith/core/link.py, so nothing else reaches a shell.
const LINK_MAX = 2048;
const LINK_SAFE = /^[A-Za-z0-9.,=&+\-_]*$/;
const SCRIPT_HEADERS = {
  "content-type": "text/plain; charset=utf-8",
  "cache-control": "public, max-age=300",
  "x-content-type-options": "nosniff",
};

function refuse(powershell) {
  const say = "dot.kamal.sh: this link has characters a setup link never has; nothing was run";
  const body = powershell ? `Write-Error '${say}'; exit 1\n` : `echo '${say}' >&2; exit 1\n`;
  return new Response(body, { status: 400, headers: SCRIPT_HEADERS });
}

const PAGE_HEADERS = {
  "content-security-policy":
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
};

async function page(request, env) {
  const asset = env.ASSETS ? await env.ASSETS.fetch(request) : null;
  if (!asset || asset.status === 404) return Response.redirect(REPO, 302);
  const response = new Response(asset.body, asset);
  for (const [name, value] of Object.entries(PAGE_HEADERS)) response.headers.set(name, value);
  return response;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    const ua = request.headers.get("user-agent") || "";
    const path = url.pathname.replace(/\/+$/, "").toLowerCase();

    if (path === "/version") {
      return new Response(`${version(env) || "preview"}\n`, { headers: { ...SCRIPT_HEADERS, "cache-control": "no-store" } });
    }

    let script;
    if (path === "/linux" || path === "/sh") script = SCRIPTS.linux;
    else if (path === "/windows" || path === "/win" || path === "/ps1") script = SCRIPTS.windows;
    else if (path === "") {
      if (/PowerShell\//i.test(ua)) script = SCRIPTS.windows;
      else if (/^(curl|wget|fetch)\b/i.test(ua) || /\bWget\//.test(ua)) script = SCRIPTS.linux;
      else return page(request, env);
    } else {
      return page(request, env);
    }

    // The raw query: decoding it would let %-escapes smuggle characters past the check.
    const query = url.search.slice(1);
    const powershell = script === SCRIPTS.windows;
    if (query && (query.length > LINK_MAX || !LINK_SAFE.test(query))) return refuse(powershell);
    if (query && powershell) {
      // install.ps1 must start with param(); hand the link to it as -Link instead of a line.
      const wrapper = `& ([scriptblock]::Create((irm '${url.origin}/windows'))) -Link '${query}'\n`;
      return new Response(wrapper, { headers: SCRIPT_HEADERS });
    }
    const upstream = await fetch(raw(env) + script, { cf: { cacheTtl: 300, cacheEverything: true } });
    if (!upstream.ok) {
      return new Response(`echo "dot.kamal.sh: could not fetch ${script} (${upstream.status})" >&2; exit 1\n`, {
        status: 502,
        headers: { "content-type": "text/plain; charset=utf-8" },
      });
    }
    if (!query) return new Response(upstream.body, { headers: SCRIPT_HEADERS });
    // One line after the shebang: install.sh passes it on as --link (spec 0014).
    const text = await upstream.text();
    const newline = text.indexOf("\n") + 1;
    const body = `${text.slice(0, newline)}DOT_LINK='${query}'\n${text.slice(newline)}`;
    return new Response(body, { headers: { ...SCRIPT_HEADERS, "cache-control": "no-store" } });
  },
};
