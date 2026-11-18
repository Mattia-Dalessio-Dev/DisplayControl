# DisplayControl v0.003 — display memory, read-only restoration

**NO DISPLAY CHANGES.** This release can read Mutter state, save named profiles and plan exact restoration. It never calls `ApplyMonitorsConfig`.

## Install (separate from v0.002)

```bash
cd ~/Downloads/displaycontrol_v0003
python -m venv --system-site-packages .venv
.venv/bin/python -m pip install --no-build-isolation -e .
ln -sfn "$HOME/Downloads/displaycontrol_v0003/.venv/bin/displaycontrolctl" "$HOME/.local/bin/displaycontrolctl"
```

## Commands

```bash
displaycontrolctl profile save desktop-streaming
displaycontrolctl profile list
displaycontrolctl plan restore desktop-streaming
displaycontrolctl plan restore desktop-streaming --state-file ~/Downloads/displaycontrol_simulated_disabled.json --json
displaycontrolctl plan ensure HDMI-1 --state-file ~/Downloads/displaycontrol_simulated_disabled.json
```

Profiles stored at `${XDG_CONFIG_HOME:-~/.config}/displaycontrol/profiles/<name>.json`. `profile save` refuses overwriting existing profiles unless `--overwrite` is supplied. `--state-file` works for `status`, `ensure`, `profile save`, `plan ensure` and `plan restore`. Profile restore resolves displays by vendor/product/serial (not port), matches mode by width/height/refresh and validates supported scale. It **refuses** missing/ambiguous identities, unsupported saved modes, missing primary, or extra active monitors not in profile. It does not automatically solve hotplug, primary failover, or portal session recovery. It intentionally preserves exact saved layout coordinates rather than guessing a placement.

For best tests, save a profile from your **original working snapshot**, not from the simulated-disabled one:

```bash
displaycontrolctl profile save desktop-streaming --state-file ~/Downloads/displaycontrol_state.json
```

If GNOME changes a display's EDID identity, restoration refuses to guess. No compositor write operations or rollback exist in this release.
