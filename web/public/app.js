// The page: system, command, then every choice in named groups (specs 0023 and 0026). Every decision is in
// logic.js; this file draws it and keeps the state in the address bar and localStorage (the same link the
// command uses, spec 0014).
import {
  ARCHES, GPUS, MACHINES, OSES, RAMS, appStatus, change, command, customized, defaults, fromPreset, hasChoices, isWindows,
  optionStatus, presetTitle, presetsFor, restore, settingGroups, shareUrl, steps, summary, systemOf, toggleApp, toggleSetting,
  toolsetTitle, toQuery, windowsApps,
} from "./logic.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((k) => k !== null && k !== undefined && k !== false));
  return node;
};

const SAVED = "dot.v2";
let catalog;
let state;
let plan = false;
let cmd = "";
let group = "preset"; // the open one

const HOWTO = {
  linux: [
    ["Open a terminal", "and paste the command."],
    ["Answer a few questions", "and check the list of changes."],
    ["Say yes.", "It does the rest. You can run it again anytime."],
  ],
  windows: [
    ["Open PowerShell", "and paste the command. Say yes when Windows asks for permission."],
    ["Answer a few questions,", "check the list, then say yes."],
    ["Restart when it asks.", "It carries on by itself when you sign in again."],
  ],
};
// True to each script: on Linux the plan needs git, uv and dotsmith first.
const SAFE = {
  linux: "It installs git, uv and dotsmith, then lists every other change and waits for your yes.",
  windows: "It lists what it will set up first and waits for your yes.",
};
const SCRIPT = {
  linux: "https://github.com/devcrypted/dotsmith/blob/main/install.sh",
  windows: "https://github.com/devcrypted/dotsmith/blob/main/windows/install.ps1",
};

function say(text) {
  $("note").textContent = text;
}

/** Every change goes through here: earlier-step changes report what they unticked. */
function update(patch) {
  const { state: next, unticked } = change(catalog, state, patch);
  state = next;
  say(unticked.length ? `Unticked: ${unticked.join(", ")}. They don't fit your choices any more; Apps says why.` : "");
  render();
}

function set(next, note = "") {
  state = next;
  say(note);
  render();
}

const why = (reason) => (reason ? el("small", { className: "why", textContent: reason }) : null);

/** Native radios: arrow keys, one tab stop and screen-reader semantics come for free. */
function radios(name, options, value, onPick, status = () => ({})) {
  const group = el("div", { className: "seg" });
  group.setAttribute("role", "radiogroup");
  group.setAttribute("aria-label", name);
  group.append(
    ...options.map(([val, text]) => {
      const { disabled = false, reason = "" } = status(val);
      const input = el("input", { type: "radio", name, value: val, checked: val === value, disabled });
      input.dataset.key = `${name}:${val}`;
      input.onchange = () => onPick(val);
      return el("label", { title: reason }, input, el("span", { textContent: text }));
    }),
  );
  return group;
}

function check(key, title, sub, checked, onToggle, { disabled = false, reason = "" } = {}) {
  const input = el("input", { type: "checkbox", checked, disabled });
  input.dataset.key = key;
  input.setAttribute("role", "switch");
  input.onchange = () => onToggle(input.checked);
  return el(
    "label",
    { className: `switch${disabled ? " off" : ""}`, title: reason },
    el("span", { className: "switch-text" }, el("b", { textContent: title }), el("small", { textContent: sub }), why(reason)),
    input,
    el("span", { className: "track", ariaHidden: "true" }),
  );
}

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

const field = (label, hint, ...kids) =>
  el("div", { className: "field" }, el("span", { className: "label" }, label, hint ? el("small", { textContent: ` ${hint}` }) : null), ...kids);

/** "Node.js web development (pnpm, Wrangler)" -> "pnpm, Wrangler": the name is already the title. */
const contents = (about) => about.match(/\(([^)]*)\)/)?.[1] ?? about;

function presets() {
  const names = presetsFor(catalog, isWindows(state) ? "windows" : "linux");
  const cards = [["", "Ask me during setup", "The installer asks a few questions. A good choice if you are unsure."],
    ...names.map((n) => [n, presetTitle(n), capital(catalog.presets[n].about.split(" - ").pop())])];
  const host = el("div", { className: "list" });
  host.setAttribute("role", "radiogroup");
  host.setAttribute("aria-label", "Starting point");
  host.append(...cards.map(([value, title, about]) => {
    const input = el("input", { type: "radio", name: "preset", value, checked: value === state.preset });
    input.dataset.key = `preset:${value}`;
    input.onchange = () => set(fromPreset(catalog, value, state));
    return row(input, title, about);
  }));
  return host;
}

/** One line to pick: a native input, a name and what it is. */
const row = (input, title, about, { off = false, extra = null, reason = "" } = {}) =>
  el("label", { className: `row${off ? " off" : ""}`, title: reason }, input,
    el("span", { className: "row-body" }, el("b", { textContent: title }), el("small", { textContent: about }), extra));

function tick(key, checked, onToggle, disabled = false) {
  const input = el("input", { type: "checkbox", checked, disabled });
  input.dataset.key = key;
  input.onchange = () => onToggle(input.checked);
  return input;
}

const toggled = (names, name, on) => (on ? [...names, name] : names.filter((n) => n !== name));

/** A choice that can't apply shows why in place of its control. */
const unless = (status, control) => (status.disabled ? why(status.reason) : control());

function settings(step) {
  return settingGroups(catalog, step).map(([title, rows]) => el("div", { className: "sect" }, el("h4", { textContent: title }),
    ...rows.map(([key, name]) => {
      const status = optionStatus(catalog, state, `set.${key}`);
      const spec = catalog.settings[key];
      const value = key in state.set ? state.set[key] : spec.default;
      const id = `set-${key.replaceAll(".", "-")}`;
      const control = () => {
        const apply = (v) => { const { state: next, note } = toggleSetting(catalog, state, key, v); set(next, note); };
        let input;
        if (spec.kind === "bool") {
          input = el("input", { type: "checkbox", checked: value });
          input.onchange = () => apply(input.checked);
        } else if (spec.kind === "int") {
          input = el("input", { type: "number", min: "0", max: "99", value: String(value), inputMode: "numeric" });
          input.onchange = () => apply(Math.max(0, Math.min(99, Number(input.value) || 0)));
        } else {
          const choices = spec.kind === "size" ? ["auto", "2G", "4G", "8G", "16G"] : spec.choices;
          input = el("select", {}, ...choices.map((c) => el("option", { value: c, textContent: c === "auto" ? "automatic" : c, selected: c === value })));
          input.onchange = () => apply(input.value);
        }
        input.dataset.key = `set:${key}`;
        input.id = id;
        return input;
      };
      return el("div", { className: "setting" }, status.disabled ? el("span", { textContent: name }) : el("label", { htmlFor: id, textContent: name }), unless(status, control));
    })));
}

const BODIES = {
  preset: () => [presets()],

  toolsets: () => {
    const win = isWindows(state);
    const table = win ? catalog.windows.personas : catalog.linux.personas;
    const key = win ? "wpersonas" : "personas";
    return [el("div", { className: "list two" }, ...Object.entries(table).map(([name, p]) =>
      row(tick(`${key}:${name}`, state[key].includes(name), (on) => update({ [key]: toggled(state[key], name, on) })), toolsetTitle(name), contents(p.about))))];
  },

  apps: () => {
    if (isWindows(state)) {
      return [el("p", { className: "hint", textContent: "Installed with winget. Toolsets add theirs to the list." }),
        el("ul", { className: "ids" }, ...windowsApps(catalog, state).map((id) => el("li", { textContent: id })))];
    }
    const apps = appStatus(catalog, state);
    const bundles = el("div", { className: "list two" }, ...Object.entries(catalog.bundles).map(([name, b]) =>
      row(tick(`bundle:${name}`, state.bundles.includes(name), (on) => update({ bundles: toggled(state.bundles, name, on) })), capital(name), b.about)));
    const sections = Object.entries(catalog.categories).map(([id, title]) => {
      const mine = apps.filter((a) => a.category === id).sort((a, b) => a.disabled - b.disabled); // what doesn't fit comes last
      if (!mine.length) return null;
      return el("div", { className: "sect" },
        el("h4", {}, title, el("small", { textContent: ` ${mine.filter((a) => a.on).length} of ${mine.length}` })),
        el("div", { className: "list two" }, ...mine.map((a) =>
          row(tick(`app:${a.name}`, a.on, (on) => set(toggleApp(catalog, state, a.name, on)), a.disabled), a.name, a.reason || a.about,
            { off: a.disabled, reason: a.reason, extra: a.warning ? el("small", { className: "warn", textContent: a.warning }) : null }))));
    });
    return [el("h4", { textContent: "Collections" }), bundles, ...sections];
  },

  use: () => {
    const forced = !state.docker && state.personas.some((p) => catalog.linux.personas[p]?.docker);
    const harden = optionStatus(catalog, state, "harden");
    const wm = optionStatus(catalog, state, "wm");
    return [
      field("This computer is a", "", radios("role", [["desktop", "Desktop"], ["server", "Server"]], state.role, (role) => update({ role, ...(role === "server" ? { heavy: false } : {}) }))),
      el("div", { className: "switches" },
        check("docker", "Docker", forced ? "Needed by a toolset you picked" : "Engine and Compose", state.docker || forced, (docker) => update({ docker }),
          { disabled: forced, ...optionStatus(catalog, state, "docker") }),
        check("heavy", "Heavy apps", "Large downloads; best with 8 GB of RAM or more", state.heavy, (heavy) => update({ heavy }))),
      field("Hardening", "removes some preinstalled apps, stricter firewall and kernel settings", unless(harden, () =>
        radios("harden", [["none", "Off"], ["standard", "Standard"], ["aggressive", "Aggressive"]], state.harden, (v) => update({ harden: v })))),
      field("Window manager", "added to your desktop; pick it at the login screen", unless(wm, () =>
        radios("wm", [["none", "None"], ["sway", "Sway (tiling)"]], state.wm, (v) => update({ wm: v })))),
      ...settings("use"),
    ];
  },

  hardware: () => [
    el("p", { className: "hint" }, "The installer checks the real hardware by itself. Fill this in only to see here what fits. On a computer that has dotsmith, ",
      el("code", { textContent: "dotsmith hardware" }), " prints a link with this filled in."),
    field("Graphics card", "", radios("gpu", GPUS, state.gpu, (gpu) => update({ gpu, driver: gpu ? gpu.startsWith("nvidia") : true }))),
    field("Computer", "", radios("machine", MACHINES, state.machine, (machine) => update({ machine }))),
    field("Processor", "", radios("arch", ARCHES, state.arch, (arch) => update({ arch }))),
    field("Memory", "", radios("ram", RAMS.map((n) => [n, n ? `${n} GB` : "Let the installer check"]), state.ram, (ram) => update({ ram }))),
    el("div", { className: "switches" },
      check("hybrid", "Laptop with two graphics cards", "The display runs on the built-in one (PRIME)", state.hybrid, (hybrid) => update({ hybrid }))),
  ],

  advanced: () => settings("advanced"),
};

function openGroup(id, focus = false) {
  group = id;
  render();
  if (focus) $(`group-${id}`).focus();
}

function renderGroups() {
  const shown = steps(state);
  if (!shown.some((g) => g.id === group)) group = shown[0].id;
  $("groups").replaceChildren(...shown.map(({ id, title }) => {
    const tab = el("button", { type: "button", role: "tab", id: `group-${id}`, tabIndex: id === group ? 0 : -1 },
      el("b", { textContent: title }), el("small", { textContent: capital(summary(catalog, state, id)) }));
    tab.setAttribute("aria-selected", String(id === group));
    tab.setAttribute("aria-controls", "pane");
    tab.dataset.key = `group:${id}`;
    tab.onclick = () => openGroup(id);
    return tab;
  }));
  $("groups").onkeydown = (e) => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const at = shown.findIndex((g) => g.id === group);
    openGroup(shown[(at + step + shown.length) % shown.length].id, true);
  };
  $("pane").setAttribute("aria-labelledby", `group-${group}`);
  $("pane").replaceChildren(el("h3", { textContent: shown.find((g) => g.id === group).title }), ...BODIES[group]().filter(Boolean));
}

/** Colour the command by role; the text itself (what is copied) is untouched. */
function paint(host, text) {
  let value = false;
  const parts = text.split(" ").map((token, i) => {
    const cls = i === 0 ? "c" : /^--?[A-Za-z]/.test(token) ? "f" : value || /^["h]/.test(token) ? "v" : "p";
    value = /^-(Preset|Persona)$/.test(token);
    return [cls, token];
  });
  host.replaceChildren(...parts.flatMap(([cls, token], i) => [i ? " " : "", el("span", { className: cls, textContent: token })]));
}

function save() {
  const q = toQuery(catalog, state);
  history.replaceState(null, "", q ? `?${q}` : location.pathname);
  try {
    localStorage.setItem(SAVED, q);
  } catch {
    // Private windows may refuse storage; the address bar still holds the choices.
  }
}

function render() {
  const keep = document.activeElement?.dataset?.key;
  const win = isWindows(state);
  $("system").replaceChildren(radios("os", OSES, state.os, (os) => update({ os })));
  renderGroups();
  cmd = command(catalog, state, { plan });
  paint($("cmd"), cmd);
  const chosen = hasChoices(catalog, state);
  $("chosen").hidden = !chosen;
  const from = state.preset ? `${presetTitle(state.preset)}${customized(catalog, state) ? ", changed" : ""}` : "your choices";
  $("chosen-text").textContent = `This command includes: ${from}.`;
  $("safe").textContent = SAFE[win ? "windows" : "linux"];
  $("script").href = SCRIPT[win ? "windows" : "linux"];
  $("howto").replaceChildren(...HOWTO[win ? "windows" : "linux"].map(([lead, rest]) => el("li", {}, el("b", { textContent: lead }), ` ${rest}`)));
  save();
  if (keep) document.querySelector(`[data-key="${CSS.escape(keep)}"]`)?.focus({ preventScroll: true });
}

async function copyText(text, btn, label) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = el("textarea", { value: text });
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  btn.textContent = "Copied ✓";
  btn.classList.add("done");
  setTimeout(() => { btn.textContent = label; btn.classList.remove("done"); }, 1800);
}

/** The release this page came from; without an answer (a local preview) nothing is shown. */
async function showVersion() {
  try {
    const version = (await (await fetch("/version")).text()).trim();
    if (!/^\d+\.\d+\.\d+$/.test(version)) return;
    $("version").textContent = `v${version}`;
    $("version").hidden = false;
  } catch {
    // the page works without it
  }
}

async function main() {
  showVersion();
  try {
    catalog = await (await fetch("catalog.json")).json();
  } catch {
    const windows = systemOf(navigator.userAgent) === "windows"; // the plain commands still work
    $("cmd").textContent = windows ? "irm https://dot.kamal.sh | iex" : "curl -fsSL https://dot.kamal.sh | bash";
    $("copy").onclick = () => copyText($("cmd").textContent, $("copy"), "Copy");
    return;
  }
  let saved = null;
  try {
    saved = localStorage.getItem(SAVED);
  } catch {
    saved = null;
  }
  state = restore(catalog, location.search, saved, systemOf(navigator.userAgent));
  $("setup").hidden = false;
  $("plan").onchange = (e) => { plan = e.target.checked; render(); };
  $("copy").onclick = () => copyText(cmd, $("copy"), "Copy");
  $("share").onclick = () => copyText(shareUrl(catalog, state), $("share"), "Copy a link to this setup");
  $("reset").onclick = () => {
    try {
      localStorage.removeItem(SAVED);
    } catch {
      // nothing saved to clear
    }
    state = { ...defaults(catalog), os: state.os };
    plan = false;
    $("plan").checked = false;
    group = "preset";
    say("");
    render();
    $("copy").focus(); // the button just used is gone
  };
  render();
}

main();
