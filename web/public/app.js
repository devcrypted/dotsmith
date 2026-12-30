// The page: your system, what it is for, the board, and the command in view (spec 0029). Every decision is in
// logic.js; this file draws it and keeps the state in the address bar and localStorage (the same link the
// command uses, spec 0014).
import {
  OSES, board, change, command, defaults, extras, hang, hasChoices, isWindows, pickUse, questions, restore, shareUrl, systemOf, toQuery, useOf, uses,
} from "./logic.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((k) => k !== null && k !== undefined && k !== false));
  return node;
};

const SAVED = "dot.v2";
let catalog;
let tools;
let state;
let plan = false;
let cmd = "";
let shown = new Set(); // on the board at the last drawing: only what is new swings in

const HOWTO = {
  linux: [
    ["Open a terminal", "and paste the command."],
    ["Answer a few questions", "and check the list of changes."],
    ["Say yes.", "Run it again anytime: it adds only what is missing."],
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

const FINDS = {
  linux: "Processor, memory, graphics card, laptop or virtual machine. You don't have to know any of it. A tool that can't run there is skipped, and the list of changes says so.",
  windows: "What is already installed and which changes it still needs. The list shows them before anything happens.",
};

/** A light round the command's border: a few seconds, so it is noticed and then out of the way. */
function light(rounds) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  $("bar").getAnimations({ subtree: true }).filter((a) => a.id === "light").forEach((a) => a.cancel());
  const turn = (deg) => `translate(-50%, -50%) rotate(${deg}deg)`;
  $("bar").animate(
    [{ opacity: 1, transform: turn(0) }, { opacity: 1, transform: turn(360) }],
    { pseudoElement: "::before", duration: 2200, iterations: rounds, easing: "linear", id: "light" },
  );
}

function set({ state: next, note = "" }) {
  state = next;
  $("note").textContent = note;
  render();
}

/** A change of system or use; what it takes off the board for good is said. */
function update(patch) {
  const { state: next, unticked } = change(catalog, state, patch);
  set({ state: next, note: unticked.length ? `Off the board now: ${unticked.join(", ")}.` : "" });
}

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

const SVG = "http://www.w3.org/2000/svg";

/** A white or ink glyph, whichever reads on the tool's own colour. */
function glyphOn(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.36 ? "#1c1608" : "#fff";
}

function peg({ icon, letter, image, full }) {
  const box = el("span", { className: `peg${image ? " logo" : ""}${full ? " full" : ""}`, ariaHidden: "true" });
  if (image) {
    box.append(el("img", { src: `icons/${image}.webp`, alt: "", width: 64, height: 64 }));
    return box;
  }
  if (!icon) {
    box.append(el("b", { textContent: letter }));
    return box;
  }
  const svg = document.createElementNS(SVG, "svg");
  const path = document.createElementNS(SVG, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  path.setAttribute("d", icon.path);
  svg.append(path);
  box.append(svg);
  box.style.setProperty("--c", icon.hex);
  box.style.setProperty("--g", glyphOn(icon.hex));
  return box;
}

function tool(t, order) {
  const input = el("input", { type: "checkbox", checked: t.on, disabled: t.disabled });
  input.dataset.key = t.key;
  input.onchange = () => set(hang(catalog, state, t.key, input.checked));
  const fresh = t.on && !shown.has(t.key);
  const node = el("label", { className: `tool${t.on ? " on" : ""}${t.disabled ? " fixed" : ""}${fresh ? " hung" : ""}`, title: t.about },
    input, peg(t), el("b", { className: "name", textContent: t.title }),
    (t.reason || t.warning) && el("small", { textContent: t.reason || t.warning }));
  if (fresh) node.style.setProperty("--i", order);
  return el("li", {}, node);
}

function renderBoard() {
  const zones = board(catalog, state, tools);
  let order = 0;
  $("board").classList.toggle("wide", isWindows(state)); // two zones, one of them long
  $("board").replaceChildren(...zones.map((z) => el("section", { className: "zone" },
    el("h3", { textContent: z.title }),
    el("ul", { className: "tools" }, ...z.tools.map((t) => tool(t, order++))))));
  const on = zones.flatMap((z) => z.tools).filter((t) => t.on);
  shown = new Set(on.map((t) => t.key));
  $("count").textContent = `installs ${on.length} tools`;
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
  const use = useOf(catalog, state);
  $("system").replaceChildren(radios("Your system", OSES, state.os, (os) => update({ os })));
  $("use").replaceChildren(radios("What is it for?", uses(catalog, state), use, (v) => { set({ state: pickUse(catalog, state, v) }); light(1); }));
  $("hint").textContent = use === "" && !hasChoices(catalog, state) ? "This is the usual setup. The installer asks a few questions before it decides." : "";
  $("always").textContent = win
    ? "Windows installs these with winget. Single apps can't be left out here yet."
    : `Always there too: ${catalog.linux.base.tools.join(", ")}, git, and fish, zsh and bash set up alike.`;
  renderBoard();
  const more = extras(catalog, state);
  $("extras").hidden = !more.length;
  $("extras-text").textContent = `Also in this command: ${more.join(", ")}.`;
  $("reset").hidden = !hasChoices(catalog, state);
  $("finds").textContent = FINDS[win ? "windows" : "linux"];
  $("questions").replaceChildren(...questions(catalog, state).map((q) => el("li", { textContent: q })));
  cmd = command(catalog, state, { plan });
  $("bar").classList.toggle("win", win);
  $("cmd").textContent = cmd;
  $("safe").textContent = SAFE[win ? "windows" : "linux"];
  $("script").href = SCRIPT[win ? "windows" : "linux"];
  $("howto").replaceChildren(...HOWTO[win ? "windows" : "linux"].map(([lead, rest]) => el("li", {}, el("b", { textContent: lead }), ` ${rest}`)));
  save();
  fit();
  if (keep) document.querySelector(`[data-key="${CSS.escape(keep)}"]`)?.focus({ preventScroll: true });
}

/** "Full command" is there only while the line is cut off, or to close it again. */
function fit() {
  const open = $("bar").classList.contains("open");
  const line = $("cmd");
  $("full").hidden = !open && line.clientWidth > 0 && line.scrollWidth <= line.clientWidth; // no width: hidden on a phone
}

function openCommand(open) {
  $("bar").classList.toggle("open", open);
  $("full").setAttribute("aria-expanded", String(open));
  $("full").textContent = open ? "Show less" : "Full command";
  fit();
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
  $("copy").onclick = () => copyText(cmd || $("cmd").textContent, $("copy"), "Copy command");
  try {
    [catalog, tools] = await Promise.all(["catalog.json", "tools.json"].map(async (f) => (await fetch(f)).json()));
  } catch {
    // The plain command still works.
    if (systemOf(navigator.userAgent) === "windows") $("cmd").textContent = "irm https://dot.kamal.sh | iex";
    return;
  }
  let saved = null;
  try {
    saved = localStorage.getItem(SAVED);
  } catch {
    saved = null;
  }
  state = restore(catalog, location.search, saved, systemOf(navigator.userAgent));
  $("ask").hidden = false;
  for (const id of ["actions", "how-board", "only", "rest"]) $(id).hidden = false;
  $("plan").onchange = (e) => { plan = e.target.checked; render(); };
  $("full").onclick = () => openCommand(!$("bar").classList.contains("open"));
  $("share").onclick = () => copyText(shareUrl(catalog, state), $("share"), "Copy a link to this setup");
  $("reset").onclick = () => {
    try {
      localStorage.removeItem(SAVED);
    } catch {
      // nothing saved to clear
    }
    plan = false;
    $("plan").checked = false;
    openCommand(false);
    set({ state: { ...defaults(catalog), os: state.os } });
    $("copy").focus(); // the button just used is gone
  };
  $("to-copy").onclick = (e) => { e.preventDefault(); light(1); $("copy").focus(); };
  addEventListener("resize", fit);
  render();
  light(2);
}

main();
