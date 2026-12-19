# The Cube Client

A Fluent Python client and launcher for **The Cube Beta**. It is built on the game source from
[`nuttyinc578/the-cube`](https://github.com/nuttyinc578/the-cube) and adapts the client core from
[`nuttyinc578/nuttymod-client-for-the-cube-beta`](https://github.com/nuttyinc578/nuttymod-client-for-the-cube-beta) (NuttyMod Client 1.0.2).

All new client, menu, HUD and launcher code is written in Python. The bundled upstream game keeps its original files, including its optional non-Python helpers.

![The Cube Client title screen](preview/title.png)

## Run it

Requirements: Python 3.11 or newer (tested on 3.12.3), Pygame, Pymunk. The bundled game source is in `game/`, so no download is needed.

```bash
python -m pip install -r requirements.txt
python cube_client_launcher.py
```

Or start the client directly and skip the launcher:

```bash
python the_cube_client.py
```

Use a different game folder with `--game-dir PATH`. Close other Cube Beta copies before you start.

On first launch, read the MIT Licence and continue once. The client remembers that choice. A short boot splash comes next, then the custom title screen. Press **F8** on the title screen or in a solo game to open the client menu.

## What is in the client

- **Custom title screen:** animated gradient, orbiting cube mark, status cards, keyboard shortcuts and a direct button for the mod menu.
- **F8 client menu:** seven pages — Display, Physics, CPE Basic, CPE Advanced, Optimizer, Mods and About.
- **Mod menu:** six built-in toggles in the Mods page — Precision crosshair, Keystrokes, Neon palette, Rainbow shapes, Low gravity and Half-speed physics.
- **Custom settings:** FPS counter, session statistics, crosshair, keystrokes, neon or rainbow shape colours, low gravity, half-speed physics, CPE presets and limits, client accent and game theme.
- **Cube Optimizer:** a solo-session switch that forces Fast CPE, caps the solver at 12 iterations, limits particles to 800 and keeps physics at 120 Hz. It lowers the manual limits when you choose smaller values. It does not need Root or Root Mode. Leaving solo play or turning it off restores the engine state that existed before.
- **NNPE mode:** a solo-session switch that turns off the optional Node CPE bridge. Physics runs fully in-process, with no bridge polling thread, cache publishing or command queue. It applies at once to the current solo world and to new worlds.
- **Fluent HUD:** a client-branded HUD with correct bullet glyphs, an F8 badge, live FPS and session statistics, plus a crosshair and keystroke display when enabled.
- **Fluent launcher:** a Pygame launcher with Home, Downloads, Settings and About pages. It can choose a game folder, launch the client, change the accent, and toggle the Optimizer and NNPE defaults that the F8 menu also uses.
- **Optional verified downloads:** the launcher can fetch official stable The Cube Beta builds from GitHub, check each file against its GitHub SHA-256 digest, install it separately and launch it on Windows. The bundled game stays the default and is never replaced.
- **Add-on Dock:** the original Python and Ruby add-on loader, restyled, with a working folder opener on Windows, macOS and Linux.

### Mod menu preview

![Mod menu](preview/menu-mods.png)

### Optimizer and NNPE preview

![Optimizer page](preview/menu-optimizer.png)

> **Note about “nnpe”:** neither reference repository defines that name. In this client, NNPE is implemented as a **native, no-process engine mode** that disables the optional Node CPE bridge. If you meant a different feature, only `cube_client/nnpe.py` and the NNPE labels need to change.

### Launcher preview

![Fluent launcher](preview/launcher-home.png)

More screenshots are in [`preview/`](preview): every menu page, gameplay with the HUD, the mod menu in game, and the launcher Home, Downloads, Settings and About pages.

## Controls

| Control | Action |
| --- | --- |
| F8 | Open or close the client menu |
| Esc | Close the open client menu, or leave a solo game from the game HUD |
| Tab / Shift+Tab | Next or previous client menu page |
| Mouse | Select a page, toggle a setting, cycle a value or run an action |
| Enter | Play Solo from the title screen |
| M / S / A | Open Mods, Settings or Add-ons from the title screen |
| Game controls | Left click spawns, drag grabs and throws, right click bursts, Space spawns a shower, E triggers an event, C clears shapes, P pauses |

While the client menu is open, it consumes mouse and keyboard input. Clicks cannot pass through to the title screen or the simulation. The game simulation continues while the menu is open, as in NuttyMod Client.

Physics, CPE and Optimizer changes apply to solo play only. Multiplayer keeps the game's existing host and guest physics rules. HUD mods still work in multiplayer.

## Settings files

- Client: `game/userdata/the-cube-client/settings.json` (schema 2). Saves are validated and written atomically.
- NuttyMod Client 1.0.2 settings: on first run, overlapping keys are imported from `userdata/nuttymod-client/settings.json` when no client settings file exists yet. Licence acceptance is never imported.
- Launcher: `launcher_data/settings.json`.
- Official downloads: `launcher_data/releases.json` (release list), `launcher_data/downloads/` (verified archives) and `launcher_data/builds/` (installed builds).
- Game settings such as theme, music, gravity and event interval stay in the game's own `settings.json`.

Changing the accent in the launcher also changes the client accent. Toggling Optimizer or NNPE in either app changes the same client setting.

## Bug fixes

1. HUD and menu text use proper glyphs. The old HUD and settings screens had double-encoded bullet characters.
2. The add-ons folder opener no longer fails on Linux or macOS. The original called `os.startfile`, which only exists on Windows.
3. Empty, whitespace, malformed-port and out-of-range multiplayer addresses are rejected before a connection attempt. The original accepted an empty host.
4. The client boot splash replaces the old Fall update download screen that the nightly still showed at startup.
5. The optimizer always restores the previous Fast CPE state and engine limits, including after an exception in a solo session.
6. F8 menu input is consumed on the title screen, so clicks cannot leak to title buttons. Esc in the menu no longer exits the game.
7. The MIT Licence is remembered after it is accepted once.

## Launcher options

```bash
python cube_client_launcher.py --game-dir "C:\Games\The Cube Beta"
python cube_client_launcher.py --data-dir "D:\CubeClientData"
python cube_client_launcher.py --self-test
```

The launcher starts `the_cube_client.py` as a separate Python process. It stores no passwords, tokens or game saves. The **Locate folder** button uses a native folder picker when Tkinter is available; if it is not, use `--game-dir` and **Use bundled game**.

### Optional official downloads

The **Downloads** page follows the original Cube Beta Launcher rules. It lists only published stable releases from `nuttyinc578/the-cube`, and only portable ZIP or standalone game EXE assets that have a GitHub SHA-256 digest. Installers, source-only releases, drafts and pre-release builds are left out.

Press **Refresh list** to load releases on demand. **Download & verify** checks the whole file size and SHA-256 digest before installing it. ZIP files are checked for unsafe paths, links, duplicates, encrypted entries and size limits before extraction. A failed download or install leaves existing files alone. **Launch official** starts the downloaded build as a separate program and needs Windows; the launcher refuses to run it on other systems.

Official builds are unmodified, so Cube Client mods, the F8 menu, the Optimizer and NNPE do not apply to them. They also stay separate from the bundled game source. **Play** always starts The Cube Client with the selected source folder, and the bundled `game/` folder remains the default. Close any running game before you download or launch another build.

## Checks and previews

```bash
python -m unittest discover -s tests -v
python tools/render_previews.py
```

The 17 tests run on a temporary copy of `game/` with SDL's dummy video and audio drivers. They cover settings migration and validation, input capture, real solo gameplay with the optimizer and NNPE active, engine restore, multiplayer guards, mod actions, launcher launch/reset behaviour, all client and launcher pages, release filtering, SHA-256 mismatch rejection, unsafe ZIP paths, and keeping the bundled game as the default. `tools/render_previews.py` generates the PNGs in `preview/`.

These checks ran headless on Linux. A real Windows display, audio playback, the native folder picker and the Windows executable packaging path were not tested here. The downloads tests use a local fake release response and a fake Windows launch; a live GitHub download and launching an official build on Windows were not tested here. The preview images use Pygame's fallback font because Segoe UI is not installed on the build machine; Windows uses Segoe UI when it is available.

## Project layout

```text
the_cube_client.py        client entry point
cube_client_launcher.py   launcher entry point
cube_client/              client, title screen, HUD, mod menu, optimizer, NNPE, launcher
game/                     bundled The Cube Beta 6.4.3-nightly.3 source (upstream)
cube_client/downloads.py  optional GitHub release downloads with SHA-256 verification
tools/render_previews.py  headless preview renderer
tests/test_client.py      integration tests
preview/                  generated screenshots
licenses/                 upstream MIT and CC0 licence texts
```

## Credits and licence

- **The Cube Beta** by nuttyinc578 — MIT licence. Source snapshot used for the bundled `game/` folder: upstream commit `2757e81`. Licence text: [`licenses/The-Cube-Beta-LICENSE.txt`](licenses/The-Cube-Beta-LICENSE.txt).
- **NuttyMod Client for The Cube Beta 1.0.2** by nuttyinc578 — CC0 1.0. Source reference commit `3d93040`. Licence text: [`licenses/NuttyMod-Client-LICENSE.txt`](licenses/NuttyMod-Client-LICENSE.txt).
- **The Cube Client** — the new Python client layer and launcher in this repository. It is an independent project, not an official Nuttyinc release.
