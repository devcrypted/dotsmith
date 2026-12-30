# Windows

Windows 11 only. In PowerShell:

```powershell
irm https://dot.kamal.sh | iex
```

1. It asks for Administrator rights itself and goes on in a new window. Give them with the account you want
   to set up; it stops if another account answers.
2. It asks a few questions (not the toolsets, when a preset or the command already picked them), lists what it will set up and waits for your yes.
3. It installs the apps, links the config files, debloats and hardens Windows, and turns on WSL.
4. When Windows has to restart, it asks. After you sign in again, a window opens by itself.
5. You make your Ubuntu user (a name and a password), type `exit`, and the [Linux setup](get-started.md)
   starts inside Ubuntu.

Only look, change nothing (no Administrator rights needed):

```powershell
& ([scriptblock]::Create((irm https://dot.kamal.sh/windows))) -Plan
```

`-Yes` skips the questions. It never restarts Windows by itself.

## Afterwards

In a new PowerShell window, `dots plan`, `dots apply`, `dots setup` and `dots upgrade` look after Windows.
Everything else runs inside Ubuntu: `wsl dots …`. `-NoDotsAlias` leaves the command out.

## What it does

`windows/install.ps1` installs the apps in [`config/windows/packages.json`](../config/windows/packages.json),
sets up WSL with Ubuntu 24.04, and debloats and hardens Windows with
[`windows/harden.ps1`](../windows/harden.ps1). SSH keys: [`windows/ssh.ps1`](../windows/ssh.ps1) (see [SSH keys](usage.md#ssh-keys)).

The first run asks how hard to debloat and harden (`none`, `standard` or `aggressive`),
whether to keep OneDrive, keep Xbox and move the taskbar left, and on `aggressive` which
device services to keep (printing, Bluetooth, Windows Hello, Remote Desktop/sharing).
The answers are saved in `%ProgramData%\dotsmith\profile.json`, so reruns don't ask
(`-Setup` asks again; `-ListHarden` shows what hardening would be run with).

- `standard` covers preinstalled apps and ads, telemetry, Copilot and Recall, Start menu,
  taskbar, Explorer, Edge settings, OneDrive, Xbox, and Defender and network security.
  Power: never sleep or hibernate, the lid does nothing, the screen never turns off.
- On battery, `aggressive` also saves power hard (plugged in stays full speed): screen
  off after 15 minutes, no turbo, CPU capped at 80% with maximum efficiency, battery saver
  always on, power saving for Wi-Fi, PCIe and USB, adaptive brightness. The values are
  in `harden.json` `power`.
- `aggressive` also removes every store and inbox app outside the allowlist in
  [`config/windows/harden.json`](../config/windows/harden.json) (the Store too; this can't be undone with
  `-Restore`), uninstalls Edge (WebView2 stays), sets unused services to manual or
  disabled, turns off startup apps and background store apps, pins Explorer, Terminal,
  Brave and VS Code, applies Brave's debloat policies and makes Brave the default browser.

Hardening runs once, then again only when `harden.ps1`, `harden.json` or your answers
change (`-RerunHarden` forces it). Run it as the user whose desktop you want changed:
per-user settings go to the account that runs it.

The installer also links the same configs as on Linux (nvim, starship, lazygit, git) and
the Windows ones in `config/windows/home/` (a PowerShell profile with the shell aliases and
starship/zoxide, the Nerd Font in Windows Terminal); files it replaces are kept as `.bak`.
`-SkipApps`, `-SkipConfigs`, `-SkipWsl` and `-SkipHarden` leave a part out.

Pick what the machine is for with personas (the same names as on Linux, plus the
Windows-only `devops`: Go, Ruby, Vagrant, Pulumi, Podman). `packages.json` is the base
every machine gets; each persona in [`personas.json`](../config/windows/personas.json) adds its own
packages. The answer is asked once and saved in `profile.json`:

```powershell
.\windows\install.ps1 -Persona node,k8s    # or -Persona none for the base only
.\windows\install.ps1 -ListPackages        # preview the apps; changes nothing, needs no admin
```

Nothing is ever uninstalled: dropping a persona only stops new installs. The Supabase CLI
and Wrangler have no confirmed winget package, so the Windows `node` persona leaves them
out (inside WSL the Linux `node` persona installs them). Store apps are never installed.

Per-machine overrides go in `%ProgramData%\dotsmith\config.json` (optional, never
committed), the Windows counterpart of `config.local.yaml`:

```json
{
  "skipApps": ["Docker.DockerDesktop", "VideoLAN.VLC"],
  "extraApps": ["Spotify.Spotify"],
  "hardenSkip": ["security", "edge"],
  "skipConfigs": true
}
```

`skipApps` leaves out IDs from `packages.json` or a persona, `extraApps` adds winget IDs
for this machine only, `hardenSkip` leaves `harden.ps1` sections alone (see
`Get-Help .\windows\harden.ps1` for the names), and `skipConfigs` stops the config links.
Changing `hardenSkip` makes the next run apply hardening again.

`harden.ps1` also works on its own from a clone:

```powershell
.\windows\harden.ps1 -DryRun                    # list every change; changes nothing
.\windows\harden.ps1 -Level aggressive -Keep bluetooth,hello -DryRun
.\windows\harden.ps1 -Restore <undo file>       # put back the settings it changed
```

`Get-Help .\windows\harden.ps1 -Full` lists every section.
