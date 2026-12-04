# Make3D KlipperScreen

The Make3D touch-screen interface, built on [KlipperScreen](https://github.com/KlipperScreen/KlipperScreen)
v0.4.6. It lives on the `make3d` branch of this repository. Printers install it from here and
Moonraker's update manager keeps them up to date, so customers update with one button in
Mainsail or Fluidd.

KlipperScreen is licensed under the AGPL-3.0, and so is this modified version: keep this
repository public so every customer can get the source of the software on their printer.

---

## One-time setup (you, on your PC)

1. Create an **empty public** repository on GitHub named `KlipperScreen` (no README, no licence).
2. In `scripts/make3d-install.sh`, replace `YOUR_GITHUB` in the `REPO=` line with your GitHub
   user or organisation name. Commit that change.
3. Push this folder to it:

   ```
   git remote rename origin upstream
   git remote add origin https://github.com/YOUR_GITHUB/KlipperScreen.git
   git push -u origin make3d
   ```

   `upstream` stays pointed at the official KlipperScreen, in case you ever want their fixes.

---

## Install on a printer (new printer, or one flashed with a fresh image)

SSH into the printer as the normal user (for example `biqu`, not root) and run:

```
bash <(curl -fsSL https://raw.githubusercontent.com/YOUR_GITHUB/KlipperScreen/make3d/scripts/make3d-install.sh)
```

The script:

- moves any KlipperScreen already there to `~/KlipperScreen.bak-<date>`;
- downloads this version to `~/KlipperScreen`;
- installs its Python packages;
- adds the `[update_manager KlipperScreen]` block to `moonraker.conf`, pointing at this repository
  (the old file is kept as `moonraker.conf.bak-<date>`);
- restarts Moonraker and KlipperScreen, and prints the log if the screen does not start.

Running it again on a printer that already has it just updates it.

**Building many printers:** run the script on one printer, check everything, then save that
printer's eMMC / SD card as your master image and flash it onto the others. They boot ready
and already get updates from this repository.

---

## Releasing an update

1. Make and test the change on your own printer.
2. Commit it on the `make3d` branch and `git push`.
3. Customers' Mainsail / Fluidd show **KlipperScreen: update available** (Moonraker checks a
   few times a day; *Check for updates* checks now). One click installs it, installs any new
   Python packages and restarts the screen.

Things that keep updates working:

- **Only change files through git** (commit and push). If files in `~/KlipperScreen` are edited
  on a printer, Moonraker marks it *dirty* and will not update it. To repair one, run the install
  script again: it saves the edited copy and resets to the released version.
- **Never press "Recover" towards the official repository** and do not change `origin:` in
  `moonraker.conf`, or the printer would switch to stock KlipperScreen.
- Settings customers change on the screen are saved in `~/printer_data/config/KlipperScreen.conf`
  and `make3d_presets.json`, outside this folder, so updates never touch them.

---

## The `update_manager` block (added by the install script)

```ini
[update_manager KlipperScreen]
type: git_repo
path: ~/KlipperScreen
origin: https://github.com/YOUR_GITHUB/KlipperScreen.git
primary_branch: make3d
virtualenv: ~/.KlipperScreen-env
requirements: scripts/KlipperScreen-requirements.txt
system_dependencies: scripts/system-dependencies.json
managed_services: KlipperScreen
```

---

## Where the Make3D design lives

| What | Where |
| --- | --- |
| Colours, sizes, every Make3D style | `styles/_make3d/make3d.css` |
| Make3D line icons | `styles/_make3d/icons/` |
| Replacements for theme icons (dark / light) | `styles/_make3d/theme-icons/` |
| Home printer photo | `styles/_make3d/images/printer.png` |
| Shared building blocks (buttons, sheets, ring, presets) | `ks_includes/make3d_ui.py` |
| Header, tab bar, layout | `panels/base_panel.py` |
| Screens | `panels/main_menu.py`, `move.py`, `temperature.py`, `job_status.py`, `zoffset.py`, `exclude.py`, `fan.py`, `more.py`, `make3d_app.py`, ... |
