// Pure functions behind the page (specs 0015, 0029): no DOM, so `node --test` runs them.
// The page's state is a setup link (spec 0014): only catalogue names and fixed values ever reach
// it, so there is nothing to inject; the Worker and the installer check it again anyway.
import { check, warnings } from "./rules.js";

export const BASE_URL = "https://dot.kamal.sh";
const NAME = /^[a-z0-9][a-z0-9_-]*$/;
const LINK_MAX = 2048;

export const OSES = [["mint", "Linux Mint"], ["ubuntu", "Ubuntu"], ["debian", "Debian"], ["fedora", "Fedora"], ["omarchy", "Omarchy"], ["windows", "Windows 11"]];
export const GPUS = [
  ["none", "No dedicated GPU"], ["nvidia", "NVIDIA RTX/GTX 16 or newer"],
  ["nvidia-legacy", "NVIDIA GTX 10 or older"], ["amd", "AMD"], ["intel", "Intel Arc"],
];
export const MACHINES = [["desktop", "Desktop"], ["laptop", "Laptop"], ["vm", "Virtual machine"]];
export const ARCHES = [["amd64", "x86-64 (Intel, AMD)"], ["arm64", "ARM64"]];
const DISTRO = { mint: "linuxmint", ubuntu: "ubuntu", debian: "debian", fedora: "fedora", omarchy: "omarchy" };
const SETTING_RULE = { "nvidia.flavor": "nvidia", "nvidia.cuda": "cuda", "nvidia.container_toolkit": "container_toolkit" };
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const USE_TITLE = { "fullstack-developer": "Web development", "ai-engineer": "AI", "devops-engineer": "DevOps", "minimal-server": "A server" };
const USE_ORDER = Object.keys(USE_TITLE);
// Presets that only a link opens: one person's own setup says nothing to a visitor.
const UNLISTED = ["kamal", "kamal-omarchy"];
export const presetTitle = (name) => capital(name).replaceAll("-", " ").replace(/^Ai\b/, "AI").replace(/^Devops/, "DevOps").replace(/^Fullstack/, "Full-stack");
const TOOLSETS = { node: "Node.js", python: "Python", k8s: "Kubernetes", ai: "AI agents", azure: "Azure", devops: "DevOps extras" };
export const toolsetTitle = (name) => TOOLSETS[name] ?? capital(name);

/** Each setting in plain words, for a link that holds one. */
const SETTINGS = {
  "shells.default": "Default shell",
  prompt: "Prompt",
  "snapshots.keep.hourly": "Hourly snapshots to keep",
  "snapshots.keep.daily": "Daily snapshots to keep",
  "snapshots.keep.weekly": "Weekly snapshots to keep",
  "snapshots.keep.monthly": "Monthly snapshots to keep",
  "snapshots.keep.boot": "Snapshots at startup to keep",
  "btrfs.balance": "Tidy btrfs disks regularly",
  "swap.enabled": "Swap",
  "swap.size": "Swap size",
  "nvidia.flavor": "NVIDIA driver type",
  "nvidia.container_toolkit": "Use the GPU in containers",
  "nvidia.cuda": "CUDA",
};

export const defaults = (catalog) => ({
  os: "ubuntu",
  preset: "",
  gpu: "",
  hybrid: false,
  machine: "",
  arch: "",
  ram: 0,
  role: "desktop",
  driver: true,
  docker: true,
  heavy: true,
  harden: "none",
  wm: "none",
  personas: [],
  bundles: [...(catalog.default_bundles ?? [])],
  add: [],
  skip: [],
  set: {},
  wpersonas: [],
});

const known = (names, table) => (names ?? []).filter((n) => NAME.test(n) && n in (table ?? {}));
const same = (a, b) => a.length === b.length && a.every((x) => b.includes(x));
export const family = (os) => (os === "fedora" || os === "omarchy" ? os : "debian");
export const isWindows = (s) => s.os === "windows";

/** Preset names that suit an installer ("linux" or "windows"), in the catalogue's order. */
export const presetsFor = (catalog, os) =>
  Object.entries(catalog.presets ?? {})
    .filter(([name, p]) => NAME.test(name) && p.os.includes(os))
    .map(([name]) => name);

/** The state a preset gives (hardware and OS kept by the caller); what it leaves open stays default. */
export function fromPreset(catalog, name, base = defaults(catalog)) {
  const p = NAME.test(name) ? catalog.presets?.[name] : undefined;
  const clean = { ...defaults(catalog), os: base.os, gpu: base.gpu, hybrid: base.hybrid, machine: base.machine, arch: base.arch, ram: base.ram };
  if (!p) return clean;
  const { role, personas, docker, gpu, heavy, harden, wm, skip_apps: skip, bundles, add_apps: add } = p.profile;
  const given = { role, personas, docker, driver: gpu, heavy, harden, wm, skip, bundles, add };
  const picked = Object.fromEntries(Object.entries(given).filter(([, v]) => v !== undefined).map(([k, v]) => [k, Array.isArray(v) ? [...v] : v]));
  return { ...clean, ...picked, preset: name, wpersonas: [...(p.windows ?? [])] };
}

const baseline = (catalog, s) => (s.preset ? fromPreset(catalog, s.preset, s) : defaults(catalog));
const bit = (v) => (v ? "1" : "0");
const list = (names) => (names.length ? names.join(",") : "none");

/** The setup link's query: the preset plus only what differs from it (or from the defaults). */
export function toQuery(catalog, s) {
  const from = baseline(catalog, s);
  const d = defaults(catalog);
  const q = [];
  const put = (key, value) => q.push(`${key}=${value}`);
  if (s.preset) put("preset", s.preset);
  if (s.os !== d.os) put("os", s.os);
  if (isWindows(s)) {
    if (!same(s.wpersonas, from.wpersonas)) put("personas", list(s.wpersonas));
    return q.join("&");
  }
  if (s.gpu) put("gpu", s.gpu);
  else if (s.driver !== from.driver) put("gpu", bit(s.driver));
  if (s.hybrid) put("hybrid", "1");
  if (s.machine) put("machine", s.machine);
  if (s.arch) put("arch", s.arch);
  if (s.ram) put("ram", s.ram);
  if (s.role !== from.role) put("role", s.role);
  for (const key of ["docker", "heavy"]) if (s[key] !== from[key]) put(key, bit(s[key]));
  if (s.harden !== from.harden) put("harden", s.harden);
  if (s.wm !== from.wm) put("wm", s.wm);
  if (!same(s.personas, from.personas)) put("personas", list(s.personas));
  if (!same(s.bundles, from.bundles)) put("bundles", list(s.bundles));
  // Both ways: what the preset adds or leaves out can be undone too (spec 0030).
  const beyond = (own, base, undone, other) => [...new Set([...own.filter((n) => !base.includes(n)), ...undone.filter((n) => !other.includes(n))])];
  const add = beyond(s.add, from.add, from.skip, s.skip);
  const skip = beyond(s.skip, from.skip, from.add, s.add);
  if (add.length || skip.length) put("apps", [...add.map((n) => `+${n}`), ...skip.map((n) => `-${n}`)].join(","));
  for (const key of Object.keys(catalog.settings ?? {})) {
    if (key in s.set) put(`set.${key}`, typeof s.set[key] === "boolean" ? bit(s.set[key]) : s.set[key]);
  }
  return q.join("&");
}

function settingValue(spec, raw) {
  if (spec.kind === "bool") return raw === "1" ? true : raw === "0" ? false : undefined;
  if (spec.kind === "int") return /^\d{1,3}$/.test(raw) ? Number(raw) : undefined;
  if (spec.kind === "size") return /^(auto|[1-9]\d?G)$/.test(raw) ? raw : undefined;
  return spec.choices.includes(raw) ? raw : undefined;
}

/** A link back into state. Anything unknown or malformed is dropped: the page never fails on a link. */
export function fromQuery(catalog, query) {
  const text = String(query ?? "").replace(/^\?/, "");
  const pairs = text.length > LINK_MAX ? [] : text.split("&").filter(Boolean).map((p) => p.split("="));
  const get = Object.fromEntries(pairs.map(([k, ...v]) => [k, v.join("=")]));
  const os = OSES.some(([v]) => v === get.os) ? get.os : defaults(catalog).os;
  const wanted = presetsFor(catalog, os === "windows" ? "windows" : "linux").includes(get.preset) ? get.preset : "";
  const s = fromPreset(catalog, wanted, { ...defaults(catalog), os });
  const names = (v, table) => (v === "none" ? [] : known(String(v).split(","), table));
  if (os === "windows") {
    if ("personas" in get) s.wpersonas = names(get.personas, catalog.windows.personas);
    return s;
  }
  const gpu = get.gpu;
  if (GPUS.some(([v]) => v && v === gpu)) {
    s.gpu = gpu;
    s.driver = gpu.startsWith("nvidia");
  } else if (gpu === "0" || gpu === "1") s.driver = gpu === "1";
  if (get.hybrid === "1") s.hybrid = true;
  if (MACHINES.some(([v]) => v && v === get.machine)) s.machine = get.machine;
  if (ARCHES.some(([v]) => v && v === get.arch)) s.arch = get.arch;
  if (/^\d{1,3}$/.test(get.ram ?? "")) s.ram = Number(get.ram);
  if (get.role === "desktop" || get.role === "server") s.role = get.role;
  for (const key of ["docker", "heavy"]) if (get[key] === "0" || get[key] === "1") s[key] = get[key] === "1";
  if ((catalog.linux.harden ?? []).includes(get.harden)) s.harden = get.harden;
  if ((catalog.linux.wm ?? []).includes(get.wm)) s.wm = get.wm;
  if ("personas" in get) s.personas = names(get.personas, catalog.linux.personas);
  if ("bundles" in get) s.bundles = names(get.bundles, catalog.bundles);
  for (const item of String(get.apps ?? "").split(",").filter(Boolean)) {
    const [sign, name] = [item[0], item.slice(1)];
    if (!known([name], catalog.linux.apps).length) continue;
    if (sign === "+") {
      const undone = s.skip.includes(name); // the preset leaves it out
      s.skip = s.skip.filter((n) => n !== name);
      if (!s.add.includes(name) && !(undone && inBase(catalog, s, name))) s.add.push(name);
    }
    if (sign === "-") {
      s.add = s.add.filter((n) => n !== name);
      if (!s.skip.includes(name)) s.skip.push(name);
    }
  }
  for (const [key, spec] of Object.entries(catalog.settings ?? {})) {
    const value = get[`set.${key}`] === undefined ? undefined : settingValue(spec, get[`set.${key}`]);
    if (value !== undefined) s.set[key] = value;
  }
  return s;
}

/** True when the answers differ from the preset they started from (OS and hardware don't count). */
export function customized(catalog, s) {
  if (!s.preset) return false;
  const base = fromPreset(catalog, s.preset, s);
  const own = (x) => toQuery(catalog, { ...x, os: "ubuntu", gpu: "", hybrid: false, machine: "", arch: "", ram: 0 });
  return own({ ...s, preset: s.preset }) !== own(base);
}

/** True when more than the system was chosen. The installer finds out the system by itself, so that
 * alone keeps the plain command. */
export const hasChoices = (catalog, s) => !/^(os=[a-z]+)?$/.test(toQuery(catalog, s));

export function command(catalog, s, { plan = false, base = BASE_URL } = {}) {
  if (isWindows(s)) {
    const usable = presetsFor(catalog, "windows").includes(s.preset);
    const chosen = known(s.wpersonas, catalog.windows.personas);
    if (!usable && !chosen.length && !plan) return `irm ${base} | iex`;
    const wanted = usable ? catalog.presets[s.preset].windows : [];
    const args = usable
      ? ["-Preset", s.preset, ...(same(chosen, wanted) ? [] : ["-Persona", list(chosen)])]
      : chosen.length ? ["-Persona", list(chosen)] : [];
    return `& ([scriptblock]::Create((irm ${base}/windows))) ${[...args, ...(plan ? ["-Plan"] : [])].join(" ")}`;
  }
  const q = hasChoices(catalog, s) ? toQuery(catalog, s) : "";
  const url = q ? `"${base}/?${q}"` : base;
  return `curl -fsSL ${url} | bash${plan ? " -s -- plan" : ""}`;
}

/** The page's own address: the same link, so sharing it shares the setup. */
export function shareUrl(catalog, s, base = BASE_URL) {
  const q = toQuery(catalog, s);
  return q ? `${base}/?${q}` : `${base}/`;
}

/** What the page knows about the machine; unknown facts never disable anything. */
export function facts(s) {
  const f = { distro: DISTRO[s.os], family: family(s.os), role: s.role };
  if (s.arch) f.arch = s.arch;
  if (s.gpu) f.gpu = s.gpu;
  if (s.machine) {
    f.virt = s.machine === "vm" ? "vm" : "none";
    f.laptop = s.machine === "laptop" ? "1" : "0";
  }
  if (s.hybrid) f.hybrid = "1";
  if (s.ram) f.ram_gb = s.ram;
  return f;
}

const onlyKnown = (rule, f) => ({ ...rule, requires: Object.fromEntries(Object.entries(rule.requires ?? {}).filter(([k]) => k in f)) });

/** "Needs X (this setup: Y)", one per unmet requirement; the decision is rules.js's. */
function reasons(catalog, rule, s) {
  const words = catalog.rules;
  const f = facts(s);
  const scoped = onlyKnown(rule, f);
  if (!check(words, scoped, f, new Set()).length) return [];
  const label = (key, value) => words.labels[key]?.[value] ?? value;
  return Object.entries(scoped.requires)
    .filter(([key, allowed]) => !allowed.includes(f[key]))
    .map(([key, allowed]) => `Needs ${allowed.map((a) => label(key, a)).join(" or ")} (this setup: ${label(key, f[key])})`);
}

function warning(catalog, rule, s) {
  const f = facts(s);
  if (!f.ram_gb || !warnings(catalog.rules, rule, f).length) return "";
  return `Works best with ${catalog.rules.warns.ram_gb.replace("{n}", rule.warns.ram_gb)} or more (this setup: ${s.ram} GB)`;
}

const personaApps = (catalog, s) => new Set(known(s.personas, catalog.linux.personas).flatMap((p) => catalog.linux.personas[p].apps));
const dockerOn = (catalog, s) => s.docker || known(s.personas, catalog.linux.personas).some((p) => catalog.linux.personas[p].docker);

/** What an app may need switched on, how, and the words for it. */
const SWITCH_ON = {
  heavy: [{ heavy: true }, "heavy apps (large downloads, best with 8 GB of RAM)"],
  docker: [{ docker: true }, "Docker"],
  gpu: [{ driver: true, gpu: "" }, "the NVIDIA driver"],
};

/** Every app with whether it is on, and why not when it can't be. */
export function appStatus(catalog, s) {
  const bundles = catalog.bundles ?? {};
  const listed = personaApps(catalog, s);
  const base = new Set([...known(s.bundles, bundles).flatMap((b) => bundles[b].apps), ...listed]);
  const holds = { desktop: s.role === "desktop", server: s.role === "server", heavy: s.heavy, docker: dockerOn(catalog, s), gpu: s.driver };
  const whenWhy = { desktop: "Needs a desktop (this setup: a server)", server: "Needs a server (this setup: a desktop)" };
  const fam = family(s.os);
  const osName = OSES.find(([v]) => v === s.os)?.[1] ?? s.os;
  return Object.entries(catalog.linux.apps).map(([name, a]) => {
    let reason = "";
    const needs = a.when.filter((w) => w in SWITCH_ON && !holds[w]); // picking the app switches these on
    if (a.when.includes("persona") && !listed.has(name)) {
      const by = Object.entries(catalog.linux.personas).filter(([, p]) => p.apps.includes(name)).map(([p]) => p);
      reason = `Comes with a toolset: ${by.map(toolsetTitle).join(", ")}`;
    } else if (a.families && !a.families.includes(fam)) {
      reason = `Not available for ${osName}`;
    } else {
      reason = reasons(catalog, a, s)[0] ?? whenWhy[a.when.find((w) => w in whenWhy && !holds[w])] ?? "";
    }
    const wanted = (base.has(name) || s.add.includes(name)) && !s.skip.includes(name);
    return { name, about: a.about, category: a.category, base: base.has(name), disabled: Boolean(reason), reason, needs, on: wanted && !reason && !needs.length, warning: warning(catalog, a, s) };
  });
}

const inBase = (catalog, s, name) => appStatus(catalog, s).find((a) => a.name === name)?.base;

export function toggleApp(catalog, s, name, on) {
  const without = (xs) => xs.filter((n) => n !== name);
  if (inBase(catalog, s, name)) return { ...s, skip: on ? without(s.skip) : [...without(s.skip), name] };
  return { ...s, add: on ? [...without(s.add), name] : without(s.add) };
}

/** The task behind an option or a `set.` key: what a family leaves to the system itself (spec 0034). */
const taskOf = (option) => (option === "wm" ? "sway" : option === "set.nvidia.cuda" ? "cuda" : option.replace(/^set\./, "").split(".")[0]);

/** What comes with every setup, in one line. */
export function alwaysThere(catalog, s) {
  if (s.os === "omarchy") return "Always there too: git, the GitHub CLI and bash set up your way. Omarchy keeps its theme, drivers and updates.";
  return `Always there too: ${catalog.linux.base.tools.join(", ")}, git, and fish, zsh and bash set up alike.`;
}

/** An option ("harden", "docker", or "set.<key>") and whether the earlier steps allow it. */
export function optionStatus(catalog, s, option) {
  if (!isWindows(s) && catalog.linux.off?.[family(s.os)]?.includes(taskOf(option))) {
    return { disabled: true, reason: `${label(OSES, s.os)} does this itself` };
  }
  if (option === "wm") {
    const reason = isWindows(s) ? `Sway is for Linux (this setup: ${label(OSES, s.os)})` : s.role === "server" ? "Needs a desktop (this setup: a server)" : "";
    return { disabled: Boolean(reason), reason };
  }
  const ruleName = option.startsWith("set.") ? SETTING_RULE[option.slice(4)] : option;
  const rule = catalog.rules.options[ruleName];
  if (!rule) return { disabled: false, reason: "" };
  let reason = reasons(catalog, rule, s)[0] ?? "";
  for (const needed of rule.needs ?? []) {
    if (!reason && catalog.rules.options[needed]) reason = reasons(catalog, catalog.rules.options[needed], s)[0] ?? "";
  }
  return { disabled: Boolean(reason), reason };
}

/** Apply a change of system, use or option; apps it rules out are taken off for good and listed. */
export function change(catalog, s, patch) {
  const before = new Set(appStatus(catalog, s).filter((a) => a.on).map((a) => a.name));
  let state = { ...s, ...patch };
  if (state.preset && !presetsFor(catalog, isWindows(state) ? "windows" : "linux").includes(state.preset)) state = { ...defaults(catalog), os: state.os };
  if (optionStatus(catalog, state, "wm").disabled) state = { ...state, wm: "none" };
  const after = appStatus(catalog, state);
  const unticked = after.filter((a) => before.has(a.name) && !a.on).map((a) => a.name);
  state = { ...state, add: state.add.filter((n) => !unticked.includes(n)) };
  return { state, unticked };
}

/** The visitor's system, as far as a browser says it. Many Linux browsers name no distribution. */
export const systemOf = (agent) => (/Windows/.test(agent) ? "windows" : /Fedora/.test(agent) ? "fedora" : "ubuntu");

/** The page's start: the link it was opened with, else the last saved link, else no choices, on the
 * visitor's own system. `saved` is null when nothing was ever saved. */
export function restore(catalog, search, saved, os = "ubuntu") {
  if (search && search !== "?") return fromQuery(catalog, search);
  if (saved !== null && saved !== undefined) return fromQuery(catalog, saved);
  return { ...defaults(catalog), os };
}

const label = (pairs, v) => pairs.find(([k]) => k === v)?.[1] ?? v;

/** What Windows installs with these toolsets: every winget ID once, the base first. */
export const windowsApps = (catalog, s) =>
  [...new Set([...catalog.windows.apps, ...known(s.wpersonas, catalog.windows.personas).flatMap((p) => catalog.windows.personas[p].apps)])];

// --- what the computer is for -----------------------------------------------------------------------

const BASICS = ["essentials"];

/** The use the state stands for: a preset, "basics", or "" (the installer asks). */
export function useOf(catalog, s) {
  if (s.preset) return s.preset;
  return !isWindows(s) && same(s.bundles, BASICS) ? "basics" : "";
}

/** [value, title] of each use for this system. An unlisted one shows only when a link chose it. */
export function uses(catalog, s) {
  const names = presetsFor(catalog, isWindows(s) ? "windows" : "linux").filter((n) => !UNLISTED.includes(n) || n === s.preset);
  const place = (n) => (USE_ORDER.includes(n) ? USE_ORDER.indexOf(n) : USE_ORDER.length);
  names.sort((a, b) => place(a) - place(b));
  return [["", "Not sure yet"], ...(isWindows(s) ? [] : [["basics", "The basics"]]), ...names.map((n) => [n, USE_TITLE[n] ?? presetTitle(n)])];
}

export function pickUse(catalog, s, use) {
  const state = fromPreset(catalog, use === "basics" ? "" : use, s);
  return use === "basics" ? { ...state, bundles: [...BASICS] } : state;
}

// --- the board (spec 0029) --------------------------------------------------------------------------

const idOf = (key) => (/^(app|winget|option):/.test(key) ? key.slice(key.indexOf(":") + 1) : key);

/** A tool's title and icon from tools.json; one that isn't there gets its own name and a letter. */
export function info(tools, key) {
  const id = idOf(key);
  const found = Object.hasOwn(tools.names, id) ? tools.names[id] : null;
  const own = key.startsWith("winget:") ? id.split(".").pop() : id.replace(/^toolset:/, "").replaceAll("-", " ");
  const title = found?.title ?? capital(own);
  return { title, letter: title.charAt(0).toUpperCase(), icon: tools.icons[found?.icon] ?? null, ...(found?.image ? { image: found.image, full: Boolean(found.full) } : {}) };
}

/** Zones of tools. Each tool keeps its place whatever is chosen, so taking one off leaves its outline. */
export function board(catalog, s, tools) {
  const make = (key, on, about, more = {}) => ({ key, ...info(tools, key), on, about, disabled: false, reason: "", warning: "", ...more });
  if (isWindows(s)) {
    return [
      { id: "toolsets", title: "Toolsets", tools: Object.entries(catalog.windows.personas).map(([n, p]) => make(`toolset:${n}`, s.wpersonas.includes(n), p.about)) },
      { id: "apps", title: "Apps", tools: windowsApps(catalog, s).map((id) => make(`winget:${id}`, true, id, { disabled: true })) },
    ];
  }
  const personas = Object.entries(catalog.linux.personas);
  const by = personas.filter(([n, p]) => p.docker && s.personas.includes(n)).map(([n]) => toolsetTitle(n));
  const option = (key, rule, on, about) => {
    const { disabled, reason } = optionStatus(catalog, s, rule);
    return make(key, on && !disabled, about, { disabled, reason });
  };
  const docker = option("option:docker", "docker", dockerOn(catalog, s), "Docker Engine and Compose");
  const apps = appStatus(catalog, s);
  return [
    {
      id: "toolsets", title: "Toolsets", tools: [
        ...personas.map(([n, p]) => make(`toolset:${n}`, s.personas.includes(n), p.about)),
        by.length && !docker.disabled ? { ...docker, disabled: true, reason: `Needed by ${by.join(", ")}` } : docker,
      ],
    },
    ...Object.entries(catalog.categories).map(([id, title]) => ({
      id, title, tools: apps.filter((a) => a.category === id).map((a) => make(`app:${a.name}`, a.on, a.about, { disabled: a.disabled, reason: a.reason, warning: a.warning })),
    })).filter((z) => z.tools.length),
    {
      id: "desktop", title: "Desktop and drivers", tools: [
        option("option:sway", "wm", s.wm === "sway", "Tiling windows, added beside your desktop"),
        option("option:nvidia", "nvidia", s.driver, "Installed only when the computer has an NVIDIA card"),
      ],
    },
  ];
}

/** Put a tool on the board or take it off. What it needs is switched on, and brings no other app. */
export function hang(catalog, s, key, on) {
  const id = idOf(key);
  const flip = (names, name) => (on ? [...names.filter((n) => n !== name), name] : names.filter((n) => n !== name));
  const patch = (p) => {
    const { state, unticked } = change(catalog, s, p);
    return { state, note: unticked.length ? `Also off the board: ${unticked.join(", ")}.` : "" };
  };
  if (key.startsWith("toolset:")) {
    const list = isWindows(s) ? "wpersonas" : "personas";
    return patch({ [list]: flip(s[list], id.slice("toolset:".length)) });
  }
  if (key === "option:docker") return patch({ docker: on });
  if (key === "option:sway") return patch({ wm: on ? "sway" : "none" });
  if (key === "option:nvidia") return patch({ driver: on, gpu: "" });
  const needs = on ? (appStatus(catalog, s).find((a) => a.name === id)?.needs ?? []) : [];
  if (!needs.length) return { state: toggleApp(catalog, s, id, on), note: "" };
  const before = new Set(appStatus(catalog, s).filter((a) => a.on).map((a) => a.name));
  let state = toggleApp(catalog, Object.assign({ ...s }, ...needs.map((n) => SWITCH_ON[n][0])), id, true);
  for (const a of appStatus(catalog, state)) {
    if (a.on && a.name !== id && !before.has(a.name)) state = toggleApp(catalog, state, a.name, false);
  }
  return { state, note: `Also switched on: ${needs.map((n) => SWITCH_ON[n][1]).join(" and ")}.` };
}

/** What the installer still asks after this command, in plain words (dotsmith/commands/onboard.py, windows/install.ps1). */
export function questions(catalog, s) {
  if (isWindows(s)) {
    return [
      !s.preset && !s.wpersonas.length && "Which toolsets you want",
      "How far to clean up and harden Windows",
      "What to keep, such as OneDrive and Xbox",
    ].filter(Boolean);
  }
  const desktop = s.role === "desktop";
  const given = catalog.presets?.[s.preset]?.profile ?? {};
  return [
    "Your name and email, for Git",
    "Where to keep your own settings: a private repo, or only this computer",
    s.os === "mint" && s.harden === "none" && "Whether to clean up and harden Linux Mint",
    desktop && s.os === "mint" && !("cinnamon" in given) && "Whether to use the ready-made Cinnamon look",
    desktop && s.os !== "mint" && s.os !== "omarchy" && "On GNOME: whether to add the dock, shortcuts and themes",
    "Whether your AI assistants may use dotsmith, if you have any",
  ].filter(Boolean);
}

/** What the command holds that the board can't show, in plain words. */
export function extras(catalog, s) {
  if (isWindows(s)) return [];
  const from = baseline(catalog, s);
  const value = (v) => (v === true ? "on" : v === false ? "off" : v);
  return [
    s.gpu && label(GPUS, s.gpu),
    s.hybrid && "two GPUs",
    s.machine && label(MACHINES, s.machine).toLowerCase(),
    s.arch && label(ARCHES, s.arch),
    s.ram && `${s.ram} GB of RAM`,
    s.role !== from.role && `set up as a ${s.role}`,
    s.heavy !== from.heavy && `heavy apps ${value(s.heavy)}`,
    s.harden !== from.harden && `hardening: ${s.harden}`,
    ...Object.entries(s.set).map(([key, v]) => `${SETTINGS[key] ?? key}: ${value(v)}`),
  ].filter(Boolean);
}
