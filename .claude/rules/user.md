---
paths:
  - "user/**"
---

# user/: the owner's own layer

Gate **free**. Same shape as `config/`: `config.yaml`, `modules/`, `presets/`, `skills/`; merged over
`config/` and under the machine's profile.

## Rules

- Upstream ships nothing here (CI checks). This folder exists only in a fork or a clone that fills it.
- Personal values still go to `~/.config/dotsmith/`, not here: this layer is shared between the
  owner's machines and may be pushed to a private repo, not to the public one.
- Don't read or print `profile.yaml` or `config.local.yaml`.

## Done when

`dotsmith check` passes, commit `user: …`.
