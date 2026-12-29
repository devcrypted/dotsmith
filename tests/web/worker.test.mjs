import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import worker from "../../web/worker.js";

const asset = new Response("<html>page</html>", { headers: { "content-type": "text/html" } });
const env = { ASSETS: { fetch: async (req) => (new URL(req.url).pathname === "/nope.txt" ? new Response("", { status: 404 }) : asset.clone()) } };
globalThis.fetch = async (url) => new Response(`SCRIPT ${url}`);
const get = (path, ua) => worker.fetch(new Request(`https://dot.kamal.sh${path}`, { headers: ua ? { "user-agent": ua } : {} }), env);

test("curl and wget get install.sh from /", async () => {
  for (const ua of ["curl/8.5.0", "Wget/1.21"]) assert.match(await (await get("/", ua)).text(), /SCRIPT .*\/install\.sh$/);
});

test("PowerShell gets install.ps1 from / and /windows", async () => {
  assert.match(await (await get("/", "Mozilla/5.0 WindowsPowerShell/5.1")).text(), /install\.ps1$/);
  assert.match(await (await get("/windows", "curl/8")).text(), /install\.ps1$/);
});

test("a browser gets the page with a strict CSP", async () => {
  const res = await get("/", "Mozilla/5.0 Firefox/130.0");
  assert.equal(await res.text(), "<html>page</html>");
  assert.match(res.headers.get("content-security-policy"), /default-src 'none'/);
  assert.equal(res.headers.get("x-content-type-options"), "nosniff");
});

test("unknown paths go to the repo", async () => {
  const res = await get("/nope.txt", "Mozilla/5.0");
  assert.equal(res.status, 302);
  assert.match(res.headers.get("location"), /github\.com/);
});

// The link is the config (spec 0014). These serve a realistic script, only for their own run.
const script = async (url) => new Response(`#!/usr/bin/env bash\necho script from ${url}\n`);
const withScript = (fn) => async () => {
  const saved = globalThis.fetch;
  globalThis.fetch = script;
  try {
    await fn();
  } finally {
    globalThis.fetch = saved;
  }
};

test("without a query the script is served byte for byte", withScript(async () => {
  const body = await (await get("/", "curl/8.5.0")).text();
  assert.equal(body, "#!/usr/bin/env bash\necho script from https://raw.githubusercontent.com/devcrypted/dotsmith/main/install.sh\n");
}));

test("a link adds exactly one line, after the shebang", withScript(async () => {
  const body = await (await get("/?preset=fullstack-developer&apps=+vlc,-zed&set.prompt=builtin", "curl/8.5.0")).text();
  const lines = body.split("\n");
  assert.equal(lines[0], "#!/usr/bin/env bash");
  assert.equal(lines[1], "DOT_LINK='preset=fullstack-developer&apps=+vlc,-zed&set.prompt=builtin'");
  assert.equal(lines.length, 4); // shebang, the link, the script line, the final newline
}));

test("a hostile link gets a script that only explains and stops", withScript(async () => {
  for (const q of ["preset=$(id)", "preset='x'", "preset=a%20b", "preset=x;rm", "a=" + "b".repeat(2100)]) {
    const res = await get(`/?${q}`, "curl/8.5.0");
    const body = await res.text();
    assert.match(body, /^echo .*never has.* >&2; exit 1\n$/);
    assert.ok(!body.includes("$(id)") && !body.includes("script from"));
  }
}));

test("PowerShell with a link gets a one-line wrapper that passes it to install.ps1", withScript(async () => {
  const body = await (await get("/?preset=fullstack-developer", "Mozilla/5.0 WindowsPowerShell/5.1")).text();
  assert.equal(body, "& ([scriptblock]::Create((irm 'https://dot.kamal.sh/windows'))) -Link 'preset=fullstack-developer'\n");
}));

// One release for everything (spec 0022): the Worker serves its own version, not whatever is on main.
const released = { ...env, VERSION: "1.2.3" };
const ask = (path, ua, e = released) => worker.fetch(new Request(`https://dot.kamal.sh${path}`, { headers: { "user-agent": ua } }), e);

test("both scripts come from the released tag, and from main only in a local preview", async () => {
  assert.match(await (await ask("/", "curl/8")).text(), /dotsmith\/v1\.2\.3\/install\.sh$/);
  assert.match(await (await ask("/windows", "curl/8")).text(), /dotsmith\/v1\.2\.3\/windows\/install\.ps1$/);
  assert.match(await (await ask("/", "curl/8", env)).text(), /dotsmith\/main\/install\.sh$/);
});

test("/version says which release is live, to anyone, uncached", async () => {
  for (const ua of ["curl/8", "Mozilla/5.0 Firefox/140.0"]) {
    const res = await ask("/version", ua);
    assert.equal(await res.text(), "1.2.3\n");
    assert.equal(res.headers.get("cache-control"), "no-store");
  }
});

test("a Worker without a valid version never builds a strange URL", async () => {
  assert.match(await (await ask("/", "curl/8", { ...env, VERSION: "../../evil" })).text(), /\/main\/install\.sh$/);
});

const page = readFileSync(new URL("../../web/public/index.html", import.meta.url), "utf8");

test("every repo link on the page names something that exists", () => {
  const links = [...page.matchAll(/github\.com\/devcrypted\/dotsmith\/(?:tree|blob)\/main\/([^"#]+)/g)].map((m) => m[1]);
  assert.ok(links.length > 0);
  for (const path of links) assert.ok(existsSync(new URL(`../../${path}`, import.meta.url)), path);
});

test("the page is called dotsmith and has a place for the version", () => {
  assert.match(page, /<title>dotsmith/);
  assert.match(page, /id="version"/);
  assert.doesNotMatch(page, /devcrypted\/dotfiles/);
});
