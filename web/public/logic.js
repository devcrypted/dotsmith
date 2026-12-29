// Pure functions behind the page (specs 0015, 0026): no DOM, so `node --test` runs them.
// The page's state is a setup link (spec 0014): only catalogue names and fixed values ever reach
// it, so there is nothing to inject; the Worker and the installer check it again anyway.
import { check, warnings } from "./rules.js";

export const BASE_URL = "https://dot.kamal.sh";
const NAME = /^[a-z0-9][a-z0-9_-]*$/;
const LINK_MAX = 2048;

export const OSES = [["mint", "Linux Mint"], ["ubuntu", "Ubuntu"], ["debian", "Debian"], ["fedora", "Fedora"], ["windows", "Windows 11"]];
export const GPUS = [
  ["", "Let the installer check"], ["none", "No dedicated GPU"], ["nvidia", "NVIDIA RTX/GTX 16 or newer"],
  ["nvidia-legacy", "NVIDIA GTX 10 or older"], ["amd", "AMD"], ["intel", "Intel Arc"],
];
export const MACHINES = [["", "Let the installer check"], ["desktop", "Desktop"], ["laptop", "Laptop"], ["vm", "Virtual machine"]];
export const ARCHES = [["", "Let the installer check"], ["amd64", "x86-64 (Intel, AMD)"], ["arm64", "ARM64"]];
export const RAMS = [0, 4, 8, 16, 32, 64];
const DISTRO = { mint: "linuxmint", ubuntu: "ubuntu", debian: "debian", fedora: "fedora" };
// Where a fact is chosen, for the reasons; the system is always in view.
const WHERE = { arch: " under Hardware", gpu: " under Hardware", virt: " under Hardware", hybrid: " under Hardware", laptop: " under Hardware", role: " under Options" };
const SETTING_RULE = { "nvidia.flavor": "nvidia", "nvidia.cuda": "cuda", "nvidia.container_toolkit": "container_toolkit" };
const OPTION_LABEL = { docker: "Docker", nvidia: "the NVIDIA driver" };
const SETTING_LABEL = { "nvidia.container_toolkit": "NVIDIA Container Toolkit", "nvidia.cuda": "CUDA", "nvidia.flavor": "NVIDIA driver flavour" };

const STEPS = [
  ["preset", "Starting point"], ["toolsets", "Toolsets"], ["apps", "Apps"],
  ["use", "Options"], ["hardware", "Hardware"], ["advanced", "Advanced"],
];
const WINDOWS_STEPS = ["preset", "toolsets", "apps"];

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
export const presetTitle = (name) => capital(name).replaceAll("-", " ").replace(/^Ai\b/, "AI").replace(/^Devops/, "DevOps").replace(/^Fullstack/, "Full-stack");
const TOOLSETS = { node: "Node.js", python: "Python", k8s: "Kubernetes", ai: "AI agents", azure: "Azure", devops: "DevOps extras" };
export const toolsetTitle = (name) => TOOLSETS[name] ?? capital(name);

/** Each setting's group and name in plain words; the first group is shown under Options. */
export const SETTINGS = {
  "shells.default": ["Shell", "Default shell"],
  prompt: ["Shell", "Prompt"],
  "snapshots.keep.hourly": ["Snapshots", "Hourly snapshots to keep"],
  "snapshots.keep.daily": ["Snapshots", "Daily snapshots to keep"],
  "snapshots.keep.weekly": ["Snapshots", "Weekly snapshots to keep"],
  "snapshots.keep.monthly": ["Snapshots", "Monthly snapshots to keep"],
  "snapshots.keep.boot": ["Snapshots", "Snapshots at startup to keep"],
  "btrfs.balance": ["Disk and memory", "Tidy btrfs disks regularly"],
  "swap.enabled": ["Disk and memory", "Swap"],
  "swap.size": ["Disk and memory", "Swap size"],
  "nvidia.flavor": ["NVIDIA", "Driver type"],
  "nvidia.container_toolkit": ["NVIDIA", "Use the GPU in containers"],
  "nvidia.cuda": ["NVIDIA", "CUDA"],
};
const settingGroup = (key) => SETTINGS[key]?.[0] ?? "Other";

/** [group, [[key, name], ...]] for the settings of one step ("use" has the shell, "advanced" the rest). */
export function settingGroups(catalog, step) {
  const groups = new Map();
  for (const key of Object.keys(catalog.settings ?? {})) {
    const group = settingGroup(key);
    if ((group === "Shell") !== (step === "use")) continue;
    groups.set(group, [...(groups.get(group) ?? []), [key, SETTINGS[key]?.[1] ?? key]]);
  }
  return [...groups];
}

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
export const family = (os) => (os === "fedora" ? "fedora" : "debian");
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
  const picked = Object.fromEntries(Object.entries(given).filter(([, v]) => v !== undefined));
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
  const add = s.add.filter((n) => !from.add.includes(n));
  const skip = s.skip.filter((n) => !from.skip.includes(n));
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
    if (sign === "+" && !s.add.includes(name)) s.add.push(name);
    if (sign === "-" && !s.skip.includes(name)) s.skip.push(name);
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

export const steps = (s) =>
  STEPS.filter(([id]) => !isWindows(s) || WINDOWS_STEPS.includes(id)).map(([id, title]) => ({ id, title }));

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

/** "Needs X: you chose Y under Hardware", one per unmet requirement; the decision is rules.js's. */
function reasons(catalog, rule, s) {
  const words = catalog.rules;
  const f = facts(s);
  const scoped = onlyKnown(rule, f);
  if (!check(words, scoped, f, new Set()).length) return [];
  const label = (key, value) => words.labels[key]?.[value] ?? value;
  return Object.entries(scoped.requires)
    .filter(([key, allowed]) => !allowed.includes(f[key]))
    .map(([key, allowed]) => `Needs ${allowed.map((a) => label(key, a)).join(" or ")}: you chose ${label(key, f[key])}${WHERE[key] ?? ""}`);
}

function warning(catalog, rule, s) {
  const f = facts(s);
  if (!f.ram_gb || !warnings(catalog.rules, rule, f).length) return "";
  return `Works best with ${catalog.rules.warns.ram_gb.replace("{n}", rule.warns.ram_gb)} or more: you chose ${s.ram} GB under Hardware`;
}

const personaApps = (catalog, s) => new Set(known(s.personas, catalog.linux.personas).flatMap((p) => catalog.linux.personas[p].apps));
const dockerOn = (catalog, s) => s.docker || known(s.personas, catalog.linux.personas).some((p) => catalog.linux.personas[p].docker);

/** Every app with whether it is on, and why not when it can't be. */
export function appStatus(catalog, s) {
  const bundles = catalog.bundles ?? {};
  const listed = personaApps(catalog, s);
  const base = new Set([...known(s.bundles, bundles).flatMap((b) => bundles[b].apps), ...listed]);
  const holds = { desktop: s.role === "desktop", server: s.role === "server", heavy: s.heavy, docker: dockerOn(catalog, s), gpu: s.driver };
  const whenWhy = {
    desktop: "Needs a desktop: you chose a server under Options",
    server: "Needs a server: you chose a desktop under Options",
    heavy: "Needs heavy apps: switched off under Options",
    docker: "Needs Docker: switched off under Options",
    gpu: "Needs an NVIDIA GPU: you chose none under Hardware",
  };
  const fam = family(s.os);
  const osName = OSES.find(([v]) => v === s.os)?.[1] ?? s.os;
  return Object.entries(catalog.linux.apps).map(([name, a]) => {
    let reason = "";
    if (a.when.includes("persona") && !listed.has(name)) {
      const by = Object.entries(catalog.linux.personas).filter(([, p]) => p.apps.includes(name)).map(([p]) => p);
      reason = `Comes with a toolset: ${by.map(toolsetTitle).join(", ")}`;
    } else if (a.families && !a.families.includes(fam)) {
      reason = `Not available for ${osName}`;
    } else {
      reason = reasons(catalog, a, s)[0] ?? whenWhy[a.when.find((w) => w !== "persona" && !holds[w])] ?? "";
    }
    const wanted = (base.has(name) || s.add.includes(name)) && !s.skip.includes(name);
    return { name, about: a.about, category: a.category, base: base.has(name), disabled: Boolean(reason), reason, on: wanted && !reason, warning: warning(catalog, a, s) };
  });
}

export function toggleApp(catalog, s, name, on) {
  const inBase = appStatus(catalog, s).find((a) => a.name === name)?.base;
  const without = (xs) => xs.filter((n) => n !== name);
  if (inBase) return { ...s, skip: on ? without(s.skip) : [...without(s.skip), name] };
  return { ...s, add: on ? [...without(s.add), name] : without(s.add) };
}

/** An option ("harden", "docker", or "set.<key>") and whether the earlier steps allow it. */
export function optionStatus(catalog, s, option) {
  if (option === "wm") {
    const reason = isWindows(s) ? `Sway is for Linux: you chose ${label(OSES, s.os)}` : s.role === "server" ? "Needs a desktop: you chose a server under Options" : "";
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

/** Change one advanced setting; one that `needs` another option switches it on and says so. */
export function toggleSetting(catalog, s, key, value) {
  const set = { ...s.set };
  if (value === catalog.settings[key].default) delete set[key];
  else set[key] = value;
  let state = { ...s, set };
  let note = "";
  const rule = catalog.rules.options[SETTING_RULE[key]] ?? {};
  if (value === true && (rule.needs ?? []).includes("docker") && !dockerOn(catalog, s)) {
    state = { ...state, docker: true };
    note = `Switched on ${OPTION_LABEL.docker}: ${SETTING_LABEL[key] ?? key} needs it`;
  }
  return { state, note };
}

/** Apply a change from an earlier step; apps it rules out are unticked for good and listed. */
export function change(catalog, s, patch) {
  const before = new Set(appStatus(catalog, s).filter((a) => a.on).map((a) => a.name));
  let state = { ...s, ...patch };
  if (optionStatus(catalog, state, "wm").disabled) state = { ...state, wm: "none" };
  const after = appStatus(catalog, state);
  const unticked = after.filter((a) => before.has(a.name) && a.disabled).map((a) => a.name);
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

/** The current value under a group's name. */
export function summary(catalog, s, step) {
  if (step === "preset") return s.preset ? `${presetTitle(s.preset)}${customized(catalog, s) ? ", changed" : ""}` : "the installer asks";
  if (step === "hardware") {
    const parts = [s.gpu && label(GPUS, s.gpu), s.hybrid && "two GPUs", s.machine && label(MACHINES, s.machine).toLowerCase(), s.arch, s.ram && `${s.ram} GB`].filter(Boolean);
    return parts.length ? parts.join(" · ") : "the installer checks";
  }
  if (step === "use") return [s.role, s.docker && "Docker", s.heavy && "heavy apps", s.harden !== "none" && `hardening ${s.harden}`, s.wm !== "none" && s.wm, s.set["shells.default"]].filter(Boolean).join(" · ");
  if (step === "toolsets") {
    const chosen = isWindows(s) ? s.wpersonas : s.personas;
    return chosen.length ? chosen.map(toolsetTitle).join(", ") : "none";
  }
  if (step === "apps") {
    const n = isWindows(s) ? windowsApps(catalog, s).length : appStatus(catalog, s).filter((a) => a.on).length;
    return `${n} apps`;
  }
  const changed = Object.keys(s.set).filter((key) => settingGroup(key) !== "Shell").length;
  return changed ? `${changed} changed` : "defaults";
}
