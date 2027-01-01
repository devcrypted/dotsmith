// The step-by-step page (spec 0015): state, the link it becomes (spec 0014), what each step offers.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import {
  OSES, alwaysThere, appStatus, change, command, customized, defaults, facts, fromPreset, fromQuery, hasChoices, board, extras, hang, info, optionStatus, pickUse, presetsFor, questions, restore, shareUrl, systemOf, toQuery, toggleApp, useOf, uses, windowsApps,
} from "../../web/public/logic.js";

const catalog = JSON.parse(readFileSync(new URL("../../web/public/catalog.json", import.meta.url)));
const tools = JSON.parse(readFileSync(new URL("../../web/public/tools.json", import.meta.url)));
const on = (s) => appStatus(catalog, s).filter((a) => a.on).map((a) => a.name);
const app = (s, name) => appStatus(catalog, s).find((a) => a.name === name);

test("the defaults are an empty link and today's plain command", () => {
  assert.equal(toQuery(catalog, defaults(catalog)), "");
  assert.equal(command(catalog, defaults(catalog)), "curl -fsSL https://dot.kamal.sh | bash");
  assert.equal(command(catalog, defaults(catalog), { plan: true }), "curl -fsSL https://dot.kamal.sh | bash -s -- plan");
});

test("every option round-trips through the link, and the link is the command's", () => {
  const s = {
    ...defaults(catalog),
    os: "fedora", gpu: "nvidia-legacy", hybrid: true, machine: "laptop", arch: "amd64", ram: 16,
    role: "server", docker: false, heavy: false, wm: "sway", personas: ["node", "python"], bundles: ["essentials", "gaming"],
    add: ["vlc"], skip: ["brave"], set: { "snapshots.keep.weekly": 3, prompt: "builtin", "swap.enabled": true },
  };
  const q = toQuery(catalog, s);
  assert.deepEqual(fromQuery(catalog, q), { ...s, driver: true });
  assert.equal(command(catalog, s), `curl -fsSL "https://dot.kamal.sh/?${q}" | bash`);
  assert.equal(shareUrl(catalog, s), `https://dot.kamal.sh/?${q}`);
  for (const key of ["os=fedora", "gpu=nvidia-legacy", "hybrid=1", "machine=laptop", "arch=amd64", "ram=16",
    "role=server", "docker=0", "heavy=0", "wm=sway", "personas=node,python", "bundles=essentials,gaming", "apps=+vlc,-brave",
    "set.snapshots.keep.weekly=3", "set.prompt=builtin", "set.swap.enabled=1"]) {
    assert.ok(q.split("&").includes(key), key);
  }
});

test("a preset link holds the preset and only what differs from it", () => {
  const s = fromPreset(catalog, "fullstack-developer");
  assert.equal(toQuery(catalog, s), "preset=fullstack-developer");
  assert.equal(customized(catalog, s), false);
  const changed = { ...s, heavy: !s.heavy };
  assert.equal(toQuery(catalog, changed), `preset=fullstack-developer&heavy=${changed.heavy ? 1 : 0}`);
  assert.equal(customized(catalog, changed), true);
  assert.equal(customized(catalog, { ...s, os: "fedora", gpu: "amd" }), false); // hardware isn't a change
  assert.deepEqual(fromQuery(catalog, toQuery(catalog, changed)), changed);
});

test("unknown or hostile names in a link are dropped, never reach a command", () => {
  const s = fromQuery(catalog, "preset=nope&personas=node,evil&apps=+vlc,+$(id)&set.sudo=1&os=beos&colour=red");
  assert.equal(s.preset, "");
  assert.deepEqual(s.personas, ["node"]);
  assert.deepEqual(s.add, ["vlc"]);
  assert.equal(s.os, defaults(catalog).os);
  assert.equal(toQuery(catalog, s), "personas=node&apps=+vlc");
  assert.equal(fromQuery(catalog, "a=" + "b".repeat(3000)).personas.length, 0);
});

test("apps: the default bundles and the toolsets' apps are on; other bundles are not", () => {
  const apps = on(defaults(catalog));
  assert.ok(apps.includes("brave") && apps.includes("vscode"));
  assert.ok(!apps.includes("steam") && !apps.includes("gimp"));
  assert.ok(on({ ...defaults(catalog), personas: ["node"] }).includes("doppler"));
  assert.ok(on({ ...defaults(catalog), bundles: ["gaming"] }).includes("steam"));
});

test("ticking and unticking an app becomes +name or -name", () => {
  let s = toggleApp(catalog, defaults(catalog), "vlc", true);
  s = toggleApp(catalog, s, "brave", false);
  assert.equal(toQuery(catalog, s), "apps=+vlc,-brave");
  s = toggleApp(catalog, toggleApp(catalog, s, "vlc", false), "brave", true);
  assert.equal(toQuery(catalog, s), "");
});

test("a server disables desktop apps with the reason, in plain words", () => {
  const brave = app({ ...defaults(catalog), role: "server" }, "brave");
  assert.equal(brave.disabled, true);
  assert.equal(brave.reason, "Needs a desktop (this setup: a server)");
});

test("Fedora disables Debian-only apps; an ARM CPU disables x86-only apps; RAM only warns", () => {
  assert.equal(app({ ...defaults(catalog), os: "fedora" }, "timeshift").reason, "Not available for Fedora");
  const arm = app({ ...defaults(catalog), arch: "arm64", bundles: ["gaming"] }, "steam");
  assert.equal(arm.reason, "Needs a 64-bit Intel/AMD CPU (x86-64) (this setup: an ARM64 CPU)");
  assert.equal(app({ ...defaults(catalog), bundles: ["gaming"] }, "steam").disabled, false); // CPU not said: allowed
  const small = app({ ...defaults(catalog), ram: 8, add: ["ollama"] }, "ollama");
  assert.equal(small.disabled, false);
  assert.equal(small.warning, "Works best with 16 GB of RAM or more (this setup: 8 GB)");
});

test("Omarchy is a system of its own: bash, its packages, and what it does itself is off", () => {
  const s = { ...defaults(catalog), os: "omarchy" };
  assert.equal(facts(s).family, "omarchy");
  assert.equal(app(s, "brave").disabled, false);
  assert.equal(app(s, "claude-desktop").disabled, false);
  assert.equal(app(s, "timeshift").reason, "Not available for Omarchy");
  for (const option of ["wm", "nvidia", "set.nvidia.cuda", "set.swap.enabled", "set.snapshots.keep.weekly"]) {
    assert.equal(optionStatus(catalog, s, option).reason, "Omarchy does this itself", option);
  }
  assert.equal(optionStatus(catalog, s, "docker").disabled, false);
  assert.equal(optionStatus(catalog, { ...s, os: "fedora" }, "nvidia").disabled, false);
  assert.equal(change(catalog, { ...defaults(catalog), wm: "sway" }, { os: "omarchy" }).state.wm, "none");
  assert.equal(fromQuery(catalog, "os=omarchy&docker=0").os, "omarchy");
  const ask = questions(catalog, s).join(" | ");
  assert.match(ask, /email/);
  assert.doesNotMatch(ask, /GNOME|Sway|NVIDIA|Mint/);
  assert.match(alwaysThere(catalog, s), /bash/);
  assert.doesNotMatch(alwaysThere(catalog, s), /fish/);
  assert.match(alwaysThere(catalog, defaults(catalog)), /fish, zsh and bash/);
});

test("the owner's own presets are listed for nobody", () => {
  assert.deepEqual(uses(catalog, defaults(catalog)).filter(([n]) => n.startsWith("kamal")), []);
});

test("a toolset's app says which toolset brings it", () => {
  assert.equal(app(defaults(catalog), "doppler").reason, "Comes with a toolset: Node.js");
});

test("hardening is Mint only; NVIDIA settings need an NVIDIA GPU", () => {
  assert.equal(optionStatus(catalog, { ...defaults(catalog), os: "fedora" }, "harden").reason, "Needs Linux Mint (this setup: Fedora)");
  assert.equal(optionStatus(catalog, { ...defaults(catalog), os: "mint" }, "harden").disabled, false);
  const amd = optionStatus(catalog, { ...defaults(catalog), gpu: "amd" }, "set.nvidia.cuda");
  assert.match(amd.reason, /^Needs an NVIDIA GPU .*\(this setup: an AMD GPU\)$/);
  assert.equal(optionStatus(catalog, defaults(catalog), "set.nvidia.cuda").disabled, false);
});

test("changing an earlier step unticks what no longer fits and lists it once", () => {
  const s = { ...defaults(catalog), bundles: ["gaming"], add: ["slack"] };
  const { state, unticked } = change(catalog, s, { arch: "arm64" });
  assert.deepEqual(unticked.sort(), ["discord", "lutris", "slack", "steam"]);
  assert.ok(!state.add.includes("slack")); // gone for good, not back when the CPU changes again
  assert.deepEqual(change(catalog, state, { heavy: true }).unticked, []);
});

test("Windows: its own toolsets and presets, the -Preset command", () => {
  assert.ok(presetsFor(catalog, "windows").length > 0);
  const w = { ...fromPreset(catalog, "ai-engineer"), os: "windows" };
  assert.match(command(catalog, w), /-Preset ai-engineer$/);
  assert.equal(toQuery(catalog, w), "preset=ai-engineer&os=windows");
  assert.match(command(catalog, { ...w, wpersonas: ["python"] }), /-Preset ai-engineer -Persona python$/);
  assert.match(command(catalog, w, { plan: true }), /-Plan$/);
});

test("reloading restores: a link wins over the saved state, the saved state over the defaults", () => {
  assert.equal(restore(catalog, "?os=fedora", "os=debian").os, "fedora");
  assert.equal(restore(catalog, "", "os=debian").os, "debian");
  assert.equal(restore(catalog, "", null).preset, ""); // first visit: no preset nobody picked
  assert.equal(restore(catalog, "", "").preset, ""); // saved as the defaults (Start over)
});

test("a first visit gives the plain command for the visitor's own system (spec 0023)", () => {
  assert.equal(command(catalog, restore(catalog, "", null)), "curl -fsSL https://dot.kamal.sh | bash");
  const w = restore(catalog, "", null, "windows");
  assert.equal(command(catalog, w), "irm https://dot.kamal.sh | iex");
  assert.match(command(catalog, w, { plan: true }), /\/windows\)\)\) -Plan$/);
  assert.equal(restore(catalog, "?os=fedora", null, "windows").os, "fedora"); // a link wins
  assert.equal(restore(catalog, "", "os=debian", "windows").os, "debian"); // so do saved choices
});

test("picking only the system is not a choice; anything in the command is (spec 0023)", () => {
  assert.equal(hasChoices(catalog, defaults(catalog)), false);
  assert.equal(hasChoices(catalog, { ...defaults(catalog), os: "windows" }), false);
  for (const [os] of OSES.filter(([v]) => v !== "windows")) {
    const s = { ...defaults(catalog), os };
    assert.equal(hasChoices(catalog, s), false);
    assert.equal(command(catalog, s), "curl -fsSL https://dot.kamal.sh | bash");
  }
  assert.match(command(catalog, { ...defaults(catalog), os: "fedora", docker: false }), /os=fedora&docker=0/);
  assert.equal(hasChoices(catalog, { ...defaults(catalog), os: "windows", wpersonas: ["python"] }), true);
  assert.equal(hasChoices(catalog, fromPreset(catalog, "ai-engineer")), true);
});

test("the browser's own system is picked when it says so (spec 0026)", () => {
  assert.equal(systemOf("Mozilla/5.0 (Windows NT 10.0; Win64; x64)"), "windows");
  assert.equal(systemOf("Mozilla/5.0 (X11; Fedora; Linux x86_64; rv:140.0)"), "fedora");
  assert.equal(systemOf("Mozilla/5.0 (X11; Linux x86_64)"), "ubuntu");
});
const read = (f) => readFileSync(new URL(f, import.meta.url), "utf8");

test("the page makes no outside requests and has no inline script or style (CSP: 'self' only)", () => {
  const html = read("../../web/public/index.html");
  const css = read("../../web/public/style.css");
  const js = read("../../web/public/app.js");
  assert.ok(!/<(script|link|img|iframe)[^>]+(src|href)=["']https?:/i.test(html), "no outside src/href on a loaded tag");
  assert.ok(!/url\(\s*["']?https?:/i.test(css) && !/@import/.test(css));
  assert.ok(!/<script(?![^>]*\bsrc=)[^>]*>/i.test(html) && !/<style/i.test(html) && !/\sstyle=/.test(html));
  assert.ok(!/\bon[a-z]+=/i.test(html.replace(/<noscript>[\s\S]*?<\/noscript>/, "")), "no inline handlers");
  assert.ok(!/fetch\(\s*["']https?:/.test(js) && !/XMLHttpRequest|sendBeacon|WebSocket/.test(js));
});

test("app.js parses: a slip there would leave the page without its choices", () => {
  execFileSync(process.execPath, ["--check", fileURLToPath(new URL("../../web/public/app.js", import.meta.url))]);
});

test("no click-only elements: every control is a native input or button", () => {
  assert.ok(!/el\("(div|span|li)"[^)]*onclick/.test(read("../../web/public/app.js")));
});

test("the sway window manager (spec 0016): off by default, in the link, unknown names dropped", () => {
  assert.equal(defaults(catalog).wm, "none");
  const s = { ...defaults(catalog), wm: "sway" };
  assert.ok(toQuery(catalog, s).split("&").includes("wm=sway"));
  assert.equal(fromQuery(catalog, "wm=sway").wm, "sway");
  assert.equal(fromQuery(catalog, "wm=i3").wm, "none");
  assert.equal(command(catalog, s), 'curl -fsSL "https://dot.kamal.sh/?wm=sway" | bash');
});

test("a server or Windows never gets a window manager", () => {
  assert.equal(change(catalog, { ...defaults(catalog), wm: "sway" }, { role: "server" }).state.wm, "none");
  assert.equal(optionStatus(catalog, { ...defaults(catalog), os: "windows" }, "wm").disabled, true);
});

// --- the tool board (spec 0029) ---------------------------------------------------------------------
const tile = (s, key) => board(catalog, s, tools).flatMap((z) => z.tools).find((t) => t.key === key);
const tiles = (s) => board(catalog, s, tools).flatMap((z) => z.tools);

test("each use gives its own link; not sure yet keeps the plain command", () => {
  const linux = uses(catalog, defaults(catalog)).map(([v]) => v);
  assert.deepEqual(linux, ["", "basics", "fullstack-developer", "ai-engineer", "devops-engineer", "minimal-server"]);
  const link = (use) => toQuery(catalog, pickUse(catalog, defaults(catalog), use));
  assert.equal(link(""), "");
  assert.equal(link("basics"), "bundles=essentials");
  assert.equal(link("ai-engineer"), "preset=ai-engineer");
  for (const use of linux) assert.equal(useOf(catalog, fromQuery(catalog, link(use))), use);
  const w = { ...defaults(catalog), os: "windows" };
  assert.deepEqual(uses(catalog, w).map(([v]) => v), ["", "fullstack-developer", "ai-engineer", "devops-engineer"]);
});

test("a use the list leaves out still shows when a link holds it", () => {
  const s = fromQuery(catalog, "preset=kamal&os=fedora&ram=16");
  assert.equal(useOf(catalog, s), "kamal");
  assert.ok(uses(catalog, s).some(([v]) => v === "kamal"));
  assert.equal(toQuery(catalog, s), "preset=kamal&os=fedora&ram=16");
});

test("picking a use keeps the system; a use the new system lacks is let go", () => {
  assert.equal(pickUse(catalog, { ...defaults(catalog), os: "fedora" }, "ai-engineer").os, "fedora");
  const { state } = change(catalog, fromPreset(catalog, "minimal-server"), { os: "windows" });
  assert.equal(state.preset, "");
  assert.equal(command(catalog, state), "irm https://dot.kamal.sh | iex");
});

test("the board has every app once, in the same place whatever is chosen", () => {
  const keys = (s) => tiles(s).map((t) => t.key);
  const all = keys(defaults(catalog));
  assert.equal(new Set(all).size, all.length);
  for (const name of Object.keys(catalog.linux.apps)) assert.ok(all.includes(`app:${name}`), name);
  assert.deepEqual(keys({ ...fromPreset(catalog, "minimal-server"), os: "fedora" }), all);
});

test("a click takes a tool off and puts it back", () => {
  const off = hang(catalog, defaults(catalog), "app:brave", false).state;
  assert.equal(toQuery(catalog, off), "apps=-brave");
  assert.equal(tile(off, "app:brave").on, false);
  assert.equal(toQuery(catalog, hang(catalog, off, "app:brave", true).state), "");
  const node = hang(catalog, defaults(catalog), "toolset:node", true).state;
  assert.equal(toQuery(catalog, node), "personas=node");
  assert.equal(toQuery(catalog, hang(catalog, defaults(catalog), "option:sway", true).state), "wm=sway");
  assert.equal(toQuery(catalog, hang(catalog, defaults(catalog), "option:docker", false).state), "docker=0");
  assert.equal(toQuery(catalog, hang(catalog, defaults(catalog), "option:nvidia", false).state), "gpu=0");
});

test("a tool that needs something switched on switches it on, says so, and brings nothing else", () => {
  const start = fromPreset(catalog, "fullstack-developer"); // heavy apps off
  const [name] = Object.entries(catalog.linux.apps).find(([, a]) => a.when.includes("heavy") && a.when.includes("desktop") && !a.when.includes("persona"));
  const before = on(start);
  assert.ok(!before.includes(name));
  assert.equal(tile(start, `app:${name}`).disabled, false);
  const { state, note } = hang(catalog, start, `app:${name}`, true);
  assert.equal(state.heavy, true);
  assert.match(note, /heavy apps/i);
  assert.deepEqual(on(state).sort(), [...before, name].sort());
  const gpu = hang(catalog, fromQuery(catalog, "gpu=amd"), "app:nvtop", true).state;
  assert.ok(on(gpu).includes("nvtop") && gpu.gpu === "" && gpu.driver);
});

test("a tool that can't run is an outline with a reason, and names no group that is gone", () => {
  const t = tile({ ...defaults(catalog), os: "fedora" }, "app:timeshift");
  assert.deepEqual([t.on, t.disabled, t.reason], [false, true, "Not available for Fedora"]);
  for (const q of ["role=server", "gpu=amd&arch=arm64&machine=vm", "docker=0&heavy=0&os=fedora", "preset=kamal&ram=4"]) {
    for (const x of tiles(fromQuery(catalog, q))) assert.doesNotMatch(`${x.reason} ${x.warning}`, /under (Options|Hardware|Apps)/);
  }
});

test("Docker that a toolset needs can't be taken off, and says which one", () => {
  const t = tile({ ...defaults(catalog), docker: false, personas: ["node"] }, "option:docker");
  assert.deepEqual([t.on, t.disabled, t.reason], [true, true, "Needed by Node.js"]);
});

test("Windows: toolsets can be picked, its apps are shown but stay", () => {
  const w = { ...defaults(catalog), os: "windows" };
  const apps = tiles(w).filter((t) => t.key.startsWith("winget:"));
  assert.equal(apps.length, windowsApps(catalog, w).length);
  assert.ok(apps.every((t) => t.on && t.disabled));
  const { state } = hang(catalog, w, "toolset:python", true);
  assert.deepEqual(state.wpersonas, ["python"]);
  assert.equal(windowsApps(catalog, state).length, catalog.windows.apps.length + 2);
});

test("whatever the board can't show is listed, so nothing in the command is hidden", () => {
  assert.deepEqual(extras(catalog, defaults(catalog)), []);
  assert.deepEqual(extras(catalog, fromPreset(catalog, "ai-engineer")), []);
  const q = "os=fedora&gpu=nvidia&hybrid=1&machine=laptop&arch=amd64&ram=16&role=server&heavy=0&harden=standard&set.snapshots.keep.weekly=3&set.swap.enabled=0";
  const text = extras(catalog, fromQuery(catalog, q)).join("; ");
  for (const part of ["NVIDIA RTX", "two GPUs", "laptop", "x86-64", "16 GB", "server", "heavy apps off", "hardening: standard", "Weekly snapshots to keep: 3", "Swap: off"]) {
    assert.ok(text.includes(part), part);
  }
});

test("a tool without a title or icon still has a name and a letter", () => {
  assert.deepEqual(info({ names: {}, icons: {} }, "app:new-tool"), { title: "New tool", letter: "N", icon: null });
  assert.equal(info(tools, "app:obs-studio").title, "OBS Studio");
  assert.ok(info(tools, "app:brave").icon.path && info(tools, "toolset:python").icon.hex);
  for (const { icon } of Object.values(tools.names)) assert.ok(!icon || tools.icons[icon], icon);
});

test("the page has the board, the command in view, a no-JS fallback and reduced motion", () => {
  const html = read("../../web/public/index.html");
  const at = (id) => html.indexOf(`id="${id}"`);
  assert.ok(0 < at("system") && at("system") < at("use") && at("use") < at("board") && at("board") < at("cmd"));
  assert.match(html, /id="cmd"[^>]*>curl -fsSL https:\/\/dot\.kamal\.sh \| bash</); // there before the script runs
  assert.match(html, /<noscript>[\s\S]*curl -fsSL https:\/\/dot\.kamal\.sh \| bash/);
  assert.match(read("../../web/public/style.css"), /prefers-reduced-motion: reduce/);
  for (const [, alt] of html.matchAll(/<img[^>]*alt="([^"]*)"/g)) assert.ok(alt.length > 10);
});

test("icons whose licence asks for credit are credited", () => {
  const credits = read("../../web/public/credits.txt");
  for (const name of ["GIMP", "Inkscape", "Git", "Neovim", "Ruby", "Deno", "Simple Icons", "Barlow", "JetBrains Mono"]) assert.ok(credits.includes(name), name);
});

// --- the board keeps its word (spec 0030) ---------------------------------------------------------

test("an app the preset leaves out can be put on the board, and the link says so and reopens the same", () => {
  const web = fromQuery(catalog, "preset=fullstack-developer&os=fedora");
  assert.equal(app(web, "todoist").on, false);
  const added = hang(catalog, web, "app:todoist", true).state;
  assert.equal(toQuery(catalog, added), "preset=fullstack-developer&os=fedora&apps=+todoist");
  const again = fromQuery(catalog, toQuery(catalog, added));
  assert.deepEqual(on(again), on(added));
  assert.ok(app(again, "todoist").on);
  assert.equal(app(again, "openrgb").on, false, "the preset's others stay off");
  assert.equal(toQuery(catalog, hang(catalog, again, "app:todoist", false).state), "preset=fullstack-developer&os=fedora");
});

test("the page says what the installer finds out and still asks, for each system", () => {
  const ask = (q) => questions(catalog, fromQuery(catalog, q)).join(" | ");
  assert.match(ask("os=mint"), /Mint/);
  assert.doesNotMatch(ask("os=fedora"), /Mint/);
  assert.match(ask("os=fedora"), /GNOME/);
  assert.doesNotMatch(ask("preset=minimal-server&os=fedora"), /GNOME/);
  assert.match(ask("os=windows"), /toolsets.*OneDrive/);
  assert.doesNotMatch(ask("os=windows&personas=node"), /toolsets/);
  assert.doesNotMatch(ask("os=windows&preset=fullstack-developer"), /toolsets/);
  for (const os of ["mint", "ubuntu", "debian", "fedora"]) assert.match(ask(`os=${os}`), /email/);
});

test("every tool has an icon, and every image exists, is used and is credited", () => {
  const keys = [...OSES.map(([os]) => os), "windows"].flatMap((os) => {
    const s = { ...defaults(catalog), os, wpersonas: Object.keys(catalog.windows.personas) };
    return board(catalog, s, tools).flatMap((z) => z.tools);
  });
  assert.deepEqual([...new Set(keys.filter((t) => !t.icon && !t.image).map((t) => t.key))], []);
  const used = new Set(Object.values(tools.names).map((n) => n.image).filter(Boolean));
  const folder = new URL("../../web/public/icons/", import.meta.url);
  assert.deepEqual(readdirSync(folder).sort(), [...used].map((n) => `${n}.webp`).sort());
  assert.ok(existsSync(folder));
  const credits = readFileSync(new URL("../../web/public/credits.txt", import.meta.url), "utf8");
  for (const n of Object.values(tools.names)) if (n.image) assert.ok(credits.includes(n.title), n.title);
});

test("opening a link never changes the preset itself", () => {
  const clean = toQuery(catalog, pickUse(catalog, defaults(catalog), "fullstack-developer"));
  fromQuery(catalog, "preset=fullstack-developer&apps=-brave");
  const again = pickUse(catalog, defaults(catalog), "fullstack-developer");
  assert.ok(app(again, "brave").on);
  assert.equal(toQuery(catalog, again), clean);
});
