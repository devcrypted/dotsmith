// The step-by-step page (spec 0015). Every decision is in logic.js; this file draws it and keeps
// the state in the address bar and localStorage (the same link the command uses, spec 0014).
import {
  ARCHES, GPUS, MACHINES, OSES, RAMS, appStatus, change, command, customized, defaults, fromPreset,
  isWindows, optionStatus, presetsFor, restore, shareUrl, steps, summary, toggleApp, toggleSetting, toQuery,
} from "./logic.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((k) => k !== null && k !== undefined && k !== false));
  return node;
};

const SAVED = "dot.v1";
let catalog;
let state;
let plan = false;
let cmd = "";
let category = "";
const open = new Set(["os"]);

const HOWTO = {
  linux: [
    ["Run it", "in a terminal as your normal user, not with sudo. It installs what it needs, then asks which repo is yours."],
    ["Check the plan.", "It lists every change and waits for your yes."],
    ["Rerun anytime.", "Only what differs is changed. Later, use dots plan and dots apply."],
  ],
  windows: [
    ["Open PowerShell", "and paste the command. It asks for Administrator rights itself."],
    ["Check the plan.", "It lists what it will set up and waits for your yes."],
    ["Restart when it asks.", "The Linux setup in Ubuntu starts by itself when you sign in again."],
  ],
};

function say(text) {
  $("note").textContent = text;
}

/** Every change goes through here: earlier-step changes report what they unticked. */
function update(patch) {
  const { state: next, unticked } = change(catalog, state, patch);
  state = next;
  say(unticked.length ? `Unticked: ${unticked.join(", ")}. They don't fit your choices any more; see step 5 for why.` : "");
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

const field = (label, hint, ...kids) =>
  el("div", { className: "field" }, el("span", { className: "label" }, label, hint ? el("small", { textContent: ` ${hint}` }) : null), ...kids);

function presetCards() {
  const os = isWindows(state) ? "windows" : "linux";
  const cards = [["", "start empty", "Answer every step yourself.", []], ...presetsFor(catalog, os).map((n) => {
    const p = catalog.presets[n];
    return [n, n, p.about, os === "windows" ? p.windows : (p.profile.personas ?? [])];
  })];
  const host = $("presets");
  host.setAttribute("role", "radiogroup");
  host.setAttribute("aria-label", "Preset");
  host.replaceChildren(
    ...cards.map(([value, title, about, tags]) => {
      const input = el("input", { type: "radio", name: "preset", value, checked: value === state.preset });
      input.dataset.key = `preset:${value}`;
      input.onchange = () => set(fromPreset(catalog, value, state));
      return el(
        "label",
        { className: "preset" },
        input,
        el("span", { className: "preset-body" }, el("b", { textContent: title }), el("span", { textContent: about }),
          el("span", { className: "tags" }, ...tags.map((t) => el("span", { className: "tag", textContent: t })))),
      );
    }),
  );
}

const BODIES = {
  os: () => [radios("os", OSES, state.os, (os) => update({ os }))],

  hardware: () => [
    field("GPU", "", radios("gpu", GPUS, state.gpu, (gpu) => update({ gpu, driver: gpu ? gpu.startsWith("nvidia") : true }))),
    el("div", { className: "switches" },
      check("hybrid", "Laptop with two GPUs", "The display runs on the built-in GPU (PRIME)", state.hybrid, (hybrid) => update({ hybrid }))),
    field("Machine", "", radios("machine", MACHINES, state.machine, (machine) => update({ machine }))),
    field("CPU", "", radios("arch", ARCHES, state.arch, (arch) => update({ arch }))),
    field("RAM", "", (() => {
      const select = el("select", { id: "ram" }, ...RAMS.map((n) => el("option", { value: String(n), textContent: n ? `${n} GB` : "Not said", selected: n === state.ram })));
      select.dataset.key = "ram";
      select.setAttribute("aria-label", "RAM");
      select.onchange = () => update({ ram: Number(select.value) });
      return select;
    })()),
    el("p", { className: "hint" }, "The installer checks the real hardware either way. On the machine, ", el("code", { textContent: "./install.sh hardware" }), " prints a link that fills this step in."),
  ],

  use: () => {
    const forced = !state.docker && catalog.linux.personas && state.personas.some((p) => catalog.linux.personas[p]?.docker);
    const harden = optionStatus(catalog, state, "harden");
    const wm = optionStatus(catalog, state, "wm");
    return [
      radios("role", [["desktop", "Desktop"], ["server", "Server"]], state.role, (role) => update({ role, ...(role === "server" ? { heavy: false } : {}) })),
      el("div", { className: "switches" },
        check("docker", "Docker", forced ? "Needed by a toolset you picked in step 4" : "Engine and Compose", state.docker || forced, (docker) => update({ docker }),
          { disabled: forced, ...optionStatus(catalog, state, "docker") }),
        check("heavy", "Heavy apps", "Large downloads; best with 8 GB+ RAM", state.heavy, (heavy) => update({ heavy }))),
      field("Hardening", "Linux Mint only",
        radios("harden", [["none", "Off"], ["standard", "Standard"], ["aggressive", "Aggressive"]], harden.disabled ? "none" : state.harden,
          (v) => update({ harden: v }), (v) => (v === "none" ? {} : harden)),
        why(harden.reason)),
      field("Window manager", "Linux desktop; pick its session at the login screen",
        radios("wm", [["none", "None"], ["sway", "Sway (tiling)"]], wm.disabled ? "none" : state.wm,
          (v) => update({ wm: v }), (v) => (v === "none" ? {} : wm)),
        why(wm.reason)),
    ];
  },

  toolsets: () => {
    const win = isWindows(state);
    const table = win ? catalog.windows.personas : catalog.linux.personas;
    const chosen = win ? state.wpersonas : state.personas;
    const key = win ? "wpersonas" : "personas";
    return [
      el("div", { className: "chips" }, ...Object.entries(table).map(([name, p]) => {
        const input = el("input", { type: "checkbox", checked: chosen.includes(name) });
        input.dataset.key = `${key}:${name}`;
        input.onchange = () => update({ [key]: input.checked ? [...chosen, name] : chosen.filter((n) => n !== name) });
        const tag = !win && p.docker ? el("span", { className: "tag", textContent: "docker" }) : null;
        return el("label", { className: "chip" }, input, el("span", { className: "chip-body" }, el("b", { textContent: name }), el("small", { textContent: p.about }), tag));
      })),
      win ? el("p", { className: "hint", textContent: "Each toolset adds its winget packages. Hardening and WSL are asked on the machine." }) : null,
    ];
  },

  apps: () => {
    if (isWindows(state)) return [el("p", { className: "hint", textContent: "A base set of apps through winget (terminal, browser, editor, git), plus each toolset's. Preview only lists them." })];
    const apps = appStatus(catalog, state);
    const cats = Object.entries(catalog.categories).filter(([c]) => apps.some((a) => a.category === c));
    if (!cats.some(([c]) => c === category)) category = cats[0]?.[0] ?? "";
    const bundles = el("div", { className: "bundles" }, ...Object.entries(catalog.bundles).map(([name, b]) => {
      const input = el("input", { type: "checkbox", checked: state.bundles.includes(name) });
      input.dataset.key = `bundle:${name}`;
      input.onchange = () => update({ bundles: input.checked ? [...state.bundles, name] : state.bundles.filter((n) => n !== name) });
      return el("label", { className: "chip" }, input, el("span", { className: "chip-body" }, el("b", { textContent: name }), el("small", { textContent: b.about })));
    }));
    const tabs = el("div", { className: "cats", role: "tablist" });
    tabs.setAttribute("aria-label", "App categories");
    tabs.append(...cats.map(([c, title]) => {
      const n = apps.filter((a) => a.category === c && a.on).length;
      const tab = el("button", { type: "button", role: "tab", id: `cat-${c}`, tabIndex: c === category ? 0 : -1 }, title, el("span", { className: "count", textContent: n ? ` ${n}` : "" }));
      tab.setAttribute("aria-selected", String(c === category));
      tab.setAttribute("aria-label", `${title}, ${n} selected`);
      tab.dataset.key = `cat:${c}`;
      tab.onclick = () => { category = c; render(); };
      return tab;
    }));
    tabs.onkeydown = (e) => {
      const i = cats.findIndex(([c]) => c === category);
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!step) return;
      category = cats[(i + step + cats.length) % cats.length][0];
      render();
      $(`cat-${category}`)?.focus();
    };
    const list = el("ul", { className: "apps", role: "tabpanel" }, ...apps.filter((a) => a.category === category).map((a) => {
      const input = el("input", { type: "checkbox", checked: a.on, disabled: a.disabled });
      input.dataset.key = `app:${a.name}`;
      input.onchange = () => set(toggleApp(catalog, state, a.name, input.checked));
      return el("li", {}, el("label", { className: `app${a.disabled ? " off" : ""}`, title: a.reason },
        input, el("span", { className: "box", ariaHidden: "true" }),
        el("span", { className: "app-body" }, el("b", { textContent: a.name }), el("small", { className: a.disabled ? "why" : "", textContent: a.reason || a.about }),
          a.warning ? el("small", { className: "warn", textContent: a.warning }) : null)));
    }));
    return [el("p", { className: "hint", textContent: "Tick bundles, then add or remove single apps." }), bundles, tabs, list];
  },

  advanced: () => {
    const rows = Object.entries(catalog.settings).map(([key, spec]) => {
      const value = key in state.set ? state.set[key] : spec.default;
      const status = optionStatus(catalog, state, `set.${key}`);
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
        input = el("select", {}, ...choices.map((c) => el("option", { value: c, textContent: c, selected: c === value })));
        input.onchange = () => apply(input.value);
      }
      input.disabled = status.disabled;
      input.dataset.key = `set:${key}`;
      input.id = `set-${key.replaceAll(".", "-")}`;
      return el("div", { className: `setting${status.disabled ? " off" : ""}`, title: status.reason },
        el("label", { htmlFor: input.id }, el("code", { textContent: key }), why(status.reason)), input);
    });
    return [el("p", { className: "hint", textContent: "Shown with config.yaml's values. Only what you change goes into the link." }), el("div", { className: "settings" }, ...rows)];
  },
};

function buildShells() {
  $("steps").replaceChildren(
    ...Object.keys(BODIES).map((id) => {
      const head = el("button", { type: "button", className: "step-head", id: `head-${id}` },
        el("span", { className: "n" }), el("span", { className: "step-title" }), el("span", { className: "sum" }));
      head.setAttribute("aria-controls", `body-${id}`);
      head.onclick = () => { open.has(id) ? open.delete(id) : open.add(id); render(); };
      const body = el("div", { className: "step-body", id: `body-${id}`, role: "region" }, el("div", { className: "inner" }));
      body.setAttribute("aria-labelledby", `head-${id}`);
      return el("section", { className: "step", id: `step-${id}` }, el("h2", {}, head), body);
    }),
  );
}

function renderSteps() {
  const shown = steps(state);
  for (const id of Object.keys(BODIES)) {
    const at = shown.findIndex((s) => s.id === id);
    const section = $(`step-${id}`);
    section.hidden = at < 0;
    if (at < 0) continue;
    const isOpen = open.has(id);
    section.classList.toggle("open", isOpen);
    $(`head-${id}`).setAttribute("aria-expanded", String(isOpen));
    section.querySelector(".n").textContent = String(at + 1);
    section.querySelector(".step-title").textContent = shown[at].title;
    section.querySelector(".sum").textContent = summary(catalog, state, id);
    const body = $(`body-${id}`);
    body.inert = !isOpen;
    if (!isOpen) continue; // a closed step isn't drawn until it opens
    const next = shown[at + 1];
    const nextBtn = next ? el("button", { type: "button", className: "next", textContent: `Next: ${next.title}` }) : null;
    if (nextBtn) {
      nextBtn.dataset.key = `next:${id}`;
      nextBtn.onclick = () => {
        open.delete(id);
        open.add(next.id);
        render();
        $(`head-${next.id}`).focus();
      };
    }
    body.firstChild.replaceChildren(...BODIES[id]().filter(Boolean), nextBtn ?? "");
  }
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
  presetCards();
  renderSteps();
  const win = isWindows(state);
  cmd = command(catalog, state, { plan });
  paint($("cmd"), cmd);
  $("shell-name").textContent = win ? "powershell" : "bash";
  const changed = customized(catalog, state);
  $("badge").hidden = !changed;
  $("preset-state").textContent = changed ? "customized" : "";
  $("summary").textContent = steps(state).map((s) => summary(catalog, state, s.id)).slice(0, 5).join(" · ");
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
    $("cmd").textContent = "Could not load the catalogue. Reload, or use: curl -fsSL https://dot.kamal.sh | bash";
    return;
  }
  let saved = null;
  try {
    saved = localStorage.getItem(SAVED);
  } catch {
    saved = null;
  }
  state = restore(catalog, location.search, saved);
  buildShells();
  $("plan").onchange = (e) => { plan = e.target.checked; render(); };
  $("copy").onclick = () => copyText(cmd, $("copy"), "Copy command");
  $("share").onclick = () => copyText(shareUrl(catalog, state), $("share"), "Share link");
  $("reset").onclick = () => {
    try {
      localStorage.removeItem(SAVED);
    } catch {
      // nothing saved to clear
    }
    state = defaults(catalog);
    open.clear();
    open.add("os");
    say("Started over: every step is back to its default.");
    render();
  };
  render();
}

main();
