# 0023: A website that shows one command

Status: done

## Why

The page shows six presets, six setup steps, a command box, three buttons and instructions at once. It
looks like a lot of work and puts people off. Most visitors need one command and to know it is safe. A
first visit also starts from a preset nobody picked, so even the untouched command is long.

## Decisions

- The page is too scattered and scares people from using it: make it calm and simple. (owner)
- One centred column: the command first, every choice behind one closed "Customize" section. (plan)
- A first visit gives the plain command, with no preset. The installer asks what it needs. (plan)
- No option is removed, and every existing setup link still works. (plan)

## Behaviour

- **First view:** what it does in one line, a Linux / Windows 11 switch, the command with one *Copy*
  button, one line saying what happens before the question (on Linux: git, uv and dotsmith), and three short steps.
- **The switch** starts on the visitor's own system. A link or saved choices win over that.
- **Plain commands:** `curl -fsSL https://dot.kamal.sh | bash` and `irm https://dot.kamal.sh | iex`.
- **Customize (optional)** holds the presets, the steps of spec 0015, *Preview only* and *Copy link*. It
  starts closed, with every step in it closed, and opens by itself only for a link that carries choices.
  While it is open the command stays in view.
- **With choices made**, a line under the command says so and offers *Start over*.
- Choices saved by the older page are not read: they may hold the preset it picked by itself.

## Acceptance

- [x] A first visit shows the plain command for the visitor's system.
- [x] Nothing in the first view asks for a decision except the system.
- [x] A link with choices opens with them filled in and gives the same command as before.
- [x] Works on a phone, by keyboard, without JavaScript, and in light and dark.

## Out of scope

New options, a new domain, any change to the installers.

## Docs to update

- `web/README.md`
- `CHANGELOG.md`
