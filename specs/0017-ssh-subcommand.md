# 0017: `dotsmith ssh`: put the SSH key in place on a new machine

Status: done

## Why

The `ssh` task generates a passphrase-less key whenever `~/.ssh/id_ed25519` is missing, so
`ssh.generate_key: true` (the default) can push someone who owns a key into making a second one.
They need one command that installs their EXISTING key correctly (folder, permissions, passphrase,
agent) or makes a NEW one, and never guesses which.

## Decisions

- `apply` never generates unless `key_source: generate`; on `ask`/`existing` it only notes
  "run `dotsmith ssh`". (Asked.)
- Windows ships in this PR as `windows/ssh.ps1` with Pester tests. (Asked.) Linux only for the
  rest; no macOS. (Asked.) Core only: no `--upload-github`. (Asked.)
- WSL counts as the untrusted Windows machine: the master-key rules below apply there too.
- Bitwarden item shape, verified in Bitwarden's source (`libs/common` `cipher-type.ts`,
  `cipher.view.ts`, `ssh-key.view.ts`): an SSH-key item has `type: 5` and the key at
  `sshKey.privateKey` (with `sshKey.publicKey`, `sshKey.keyFingerprint`). `bw` isn't installed
  here, so tests use a fixture of that shape; the first real run is the owner's.

## Behaviour

- **Config** `ssh: {key_source: ask|existing|generate, key_name: id_ed25519, comment: ""}`;
  default `ask`; comment falls back to the git email, else `user@dotfiles`. Old `generate_key:
  true` loads as `ask` and `false` as `existing`; a one-time warning (kept in state) says the key
  is deprecated. Precedence: flag (`--existing`, `--generate`, or a source flag) > config >
  prompt "Use an existing key or generate a new one?" (existing first). `ask` with no terminal
  exits 2, doing nothing.
- **Commands**: `dotsmith ssh [setup]` and `dotsmith ssh status`. Flags: `--from-bitwarden ITEM`,
  `--from-file PATH`, `--from-stdin`, `--existing`, `--generate`, `--force`, `--dry-run`,
  `--allow-master`. `--dry-run` lists every step and reads, writes and starts nothing.
- **Existing key at the target**: never overwritten, never generated over; report it and exit 0.
  `--force` first copies the private and public files to `<name>.bak-YYYYmmddHHMMSS`.
- **Writing** (Linux): `install -d -m 700 ~/.ssh`; the key is piped to
  `install -m 600 /dev/stdin ~/.ssh/<name>` under `umask 077`, held in memory only (no temp
  file, never printed or logged). Then `ssh-keygen -y` validates it; an invalid key is removed
  again (exit 4). The `.pub` (644) comes from that output and is checked against a supplied public
  key. An unencrypted key gets an offer of `ssh-keygen -p -f` (terminal only; the `.pub` is unchanged).
- **Bitwarden**: needs `bw` and `BW_SESSION`; if missing it runs `bw unlock --raw` on a terminal,
  else exits 3. `bw get item ITEM` must be `type` 5; the key is `sshKey.privateKey`; anything else
  exits 4 without saying more than the item type.
- **Generate**: `ssh-keygen -t ed25519 -a 100 -C <comment>` asking for a passphrase (no terminal:
  exit 2). Prints the public key and where to add it to GitHub; uploads nothing.
- **Agent and config**: an idempotent `# >>> dotsmith ssh >>>`/`<<<` block in `~/.ssh/config`
  (600) with `AddKeysToAgent yes` and `IdentityFile`; nothing outside it is touched. An agent
  already reachable through `SSH_AUTH_SOCK` (system agent, gnome-keyring) is used and none is
  started; the key is `ssh-add`ed once, on a terminal, if not loaded.
- **`status`**: key present, encrypted, permissions (dir 700, key 600, `.pub` ≤ 644), config
  block, loaded in the agent. Exit 0 all good, 1 a problem found.
- **Exit codes**: 0 done or nothing to do, 1 `status` found problems, 2 usage / no terminal,
  3 Bitwarden unavailable or locked, 4 key invalid or wrong item type.
- **`apply`**: the `ssh` task acts only for `key_source: generate` (and never over an existing key);
  otherwise it notes the command. Switch off: `ssh: {key_source: existing}`.
- **Windows** (`windows/ssh.ps1`): default generates a separate GitHub-only key
  (`id_ed25519_github`); `-FromFile` (the master key) is refused unless `-AllowMaster`. Folder and
  key get owner-only ACLs via `icacls`; the OpenSSH Authentication Agent service is set to
  automatic and started; the same config block is written; `-DryRun`.

## Acceptance

- [x] Config: default `ask`; `generate_key: true` → `ask`, `false` → `existing`, one warning (state-gated); bad values rejected; no `generate_key` left in `config.yaml`.
- [x] Precedence flag > config > prompt: config `generate` plus `--from-file` installs the existing key and generates nothing; `ask` offers existing first; no terminal → exit 2, nothing written.
- [x] An existing private key at the target: untouched, exit 0 with a report; `--force` backs both files up with a timestamp first.
- [x] File, stdin and Bitwarden sources install with modes 700/600/644; no temp file is created and the key text never appears in output or logs.
- [x] Bitwarden: locked or no `bw` → exit 3 (unlock attempted only on a terminal); wrong item type → exit 4; the fixture's `sshKey.privateKey` is used.
- [x] Invalid key removed, exit 4; `.pub` derived and checked against a supplied public key; unencrypted key gets the passphrase offer.
- [x] Generate uses `-t ed25519 -a 100 -C`, needs a terminal, uploads nothing.
- [x] Config block idempotent, preserves other content, mode 600; existing agent used, none started.
- [x] `status` reports each item and exits 0/1; wrong permissions are found (and `setup` repairs them).
- [x] `--dry-run` changes nothing and runs no `bw`/`ssh-keygen` with output; a second run plans nothing.
- [x] `apply` generates only on `generate`; on WSL the master-key sources need `--allow-master`.
- [x] Windows (Pester): master key refused without `-AllowMaster`; default is the separate key; ACL command is owner-only; agent service steps; `-DryRun` changes nothing.
- [x] Docs: `FEATURES.md` (task row and command), `USAGE.md`, shell completion lists `ssh`.

## Out of scope

`--upload-github`, macOS, Bitwarden on Windows (use `-FromFile`), other key types, key rotation,
`known_hosts`, a hardware-key flow.

## Docs to update

`FEATURES.md`, `USAGE.md`, `config.yaml` comments, `MANAGING.md` if the command list is named.
