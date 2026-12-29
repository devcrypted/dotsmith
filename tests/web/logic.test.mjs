// The step-by-step page (spec 0015): state, the link it becomes (spec 0014), what each step offers.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import {
  OSES, appStatus, change, command, customized, defaults, fromPreset, fromQuery, hasChoices, optionStatus, presetsFor, restore, settingGroups, shareUrl, steps, summary, systemOf, toQuery, toggleApp, toggleSetting, windowsApps,
} from "../../web/public/logic.js";

const catalog = JSON.parse(readFileSync(new URL("../../web/public/catalog.json", import.meta.url)));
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

test("a server disables desktop apps with the reason, naming the group", () => {
  const brave = app({ ...defaults(catalog), role: "server" }, "brave");
  assert.equal(brave.disabled, true);
  assert.equal(brave.reason, "Needs a desktop: you chose a server under Options");
});

test("Fedora disables Debian-only apps; an ARM CPU disables x86-only apps; RAM only warns", () => {
  assert.equal(app({ ...defaults(catalog), os: "fedora" }, "timeshift").reason, "Not available for Fedora");
  const arm = app({ ...defaults(catalog), arch: "arm64", bundles: ["gaming"] }, "steam");
  assert.equal(arm.reason, "Needs a 64-bit Intel/AMD CPU (x86-64): you chose an ARM64 CPU under Hardware");
  assert.equal(app({ ...defaults(catalog), bundles: ["gaming"] }, "steam").disabled, false); // CPU not said: allowed
  const small = app({ ...defaults(catalog), ram: 8, add: ["ollama"] }, "ollama");
  assert.equal(small.disabled, false);
  assert.equal(small.warning, "Works best with 16 GB of RAM or more: you chose 8 GB under Hardware");
});

test("a toolset's app says which toolset brings it", () => {
  assert.equal(app(defaults(catalog), "doppler").reason, "Comes with a toolset: Node.js");
});

test("hardening is Mint only; NVIDIA settings need an NVIDIA GPU", () => {
  assert.equal(optionStatus(catalog, { ...defaults(catalog), os: "fedora" }, "harden").reason, "Needs Linux Mint: you chose Fedora");
  assert.equal(optionStatus(catalog, { ...defaults(catalog), os: "mint" }, "harden").disabled, false);
  const amd = optionStatus(catalog, { ...defaults(catalog), gpu: "amd" }, "set.nvidia.cuda");
  assert.match(amd.reason, /^Needs an NVIDIA GPU .*: you chose an AMD GPU under Hardware$/);
  assert.equal(optionStatus(catalog, defaults(catalog), "set.nvidia.cuda").disabled, false);
});

test("ticking the container toolkit switches Docker on and says so; a default leaves the link", () => {
  const off = { ...defaults(catalog), docker: false, set: { "nvidia.container_toolkit": false } };
  assert.equal(toQuery(catalog, off), "docker=0&set.nvidia.container_toolkit=0");
  const { state, note } = toggleSetting(catalog, off, "nvidia.container_toolkit", true);
  assert.equal(state.docker, true);
  assert.equal(note, "Switched on Docker: NVIDIA Container Toolkit needs it");
  assert.equal(toQuery(catalog, state), ""); // back to config.yaml's default: nothing in the link
});

test("changing an earlier step unticks what no longer fits and lists it once", () => {
  const s = { ...defaults(catalog), bundles: ["gaming"], add: ["slack"] };
  const { state, unticked } = change(catalog, s, { arch: "arm64" });
  assert.deepEqual(unticked.sort(), ["discord", "lutris", "slack", "steam"]);
  assert.ok(!state.add.includes("slack")); // gone for good, not back when the CPU changes again
  assert.deepEqual(change(catalog, state, { heavy: true }).unticked, []);
});

test("Windows: three groups, its own toolsets and presets, the -Preset command", () => {
  assert.deepEqual(steps({ ...defaults(catalog), os: "windows" }).map((s) => s.id), ["preset", "toolsets", "apps"]);
  assert.equal(steps(defaults(catalog)).length, 6);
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

test("each group's value is one short line", () => {
  const s = { ...defaults(catalog), os: "fedora", gpu: "nvidia", machine: "laptop" };
  assert.equal(summary(catalog, s, "preset"), "the installer asks");
  assert.equal(summary(catalog, fromPreset(catalog, "ai-engineer"), "preset"), "AI engineer");
  assert.equal(summary(catalog, s, "hardware"), "NVIDIA RTX/GTX 16 or newer · laptop");
  assert.equal(summary(catalog, defaults(catalog), "hardware"), "the installer checks");
  assert.match(summary(catalog, defaults(catalog), "apps"), /^\d+ apps$/);
  const w = { ...defaults(catalog), os: "windows" };
  assert.equal(summary(catalog, w, "apps"), `${catalog.windows.apps.length} apps`);
  assert.equal(windowsApps(catalog, { ...w, wpersonas: ["python"] }).length, catalog.windows.apps.length + 2);
});

test("every setting has a plain name, and is in exactly one group (spec 0026)", () => {
  const shown = ["use", "advanced"].flatMap((step) => settingGroups(catalog, step).flatMap(([, rows]) => rows));
  assert.deepEqual(shown.map(([key]) => key).sort(), Object.keys(catalog.settings).sort());
  for (const [key, name] of shown) assert.notEqual(name, key, `${key} needs a name in SETTINGS`);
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

test("the page has a no-JS fallback, both themes and reduced motion", () => {
  assert.match(read("../../web/public/index.html"), /<noscript>[\s\S]*curl -fsSL https:\/\/dot\.kamal\.sh \| bash/);
  const css = read("../../web/public/style.css");
  assert.match(css, /prefers-color-scheme: light/);
  assert.match(css, /prefers-reduced-motion: reduce/);
});

test("system, command, then the choices, none of them behind a closed section (spec 0026)", () => {
  const html = read("../../web/public/index.html");
  const at = (id) => html.indexOf(`id="${id}"`);
  assert.ok(0 < at("system") && at("system") < at("cmd") && at("cmd") < at("groups") && at("groups") < at("pane"));
  assert.ok(!/<details|<summary/.test(html));
  assert.match(html, /id="cmd"[^>]*>curl -fsSL https:\/\/dot\.kamal\.sh \| bash</); // there before the script runs
});

test("app.js parses: a slip there would leave the page without its choices", () => {
  execFileSync(process.execPath, ["--check", fileURLToPath(new URL("../../web/public/app.js", import.meta.url))]);
});

test("no click-only elements: every control is a native input or button", () => {
  assert.ok(!/el\("(div|span|li)"[^)]*onclick/.test(read("../../web/public/app.js")));
});

test("the sway window manager (spec 0016): off by default, in the link and summary, unknown names dropped", () => {
  assert.equal(defaults(catalog).wm, "none");
  const s = { ...defaults(catalog), wm: "sway" };
  assert.ok(toQuery(catalog, s).split("&").includes("wm=sway"));
  assert.equal(fromQuery(catalog, "wm=sway").wm, "sway");
  assert.equal(fromQuery(catalog, "wm=i3").wm, "none");
  assert.match(summary(catalog, s, "use"), /sway/);
  assert.equal(summary(catalog, defaults(catalog), "use").includes("sway"), false);
  assert.equal(command(catalog, s), 'curl -fsSL "https://dot.kamal.sh/?wm=sway" | bash');
});

test("a server or Windows never gets a window manager", () => {
  assert.equal(change(catalog, { ...defaults(catalog), wm: "sway" }, { role: "server" }).state.wm, "none");
  assert.equal(optionStatus(catalog, { ...defaults(catalog), os: "windows" }, "wm").disabled, true);
});
