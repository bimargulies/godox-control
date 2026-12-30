# godox-control

Control a Godox LE300Bi (and other Godox Bluetooth Mesh lights) from macOS —
the Godox-light analogue of the [adaptalux-control](https://github.com/bimargulies/adaptalux-control)
app for the Adaptalux pods.

The LE300Bi is a Bluetooth Mesh light. The library is
[`godox-mesh-bt`](https://github.com/binary-person/ha-godox-mesh) (MIT), a
reverse-engineered Bluetooth Mesh driver with a documented wire format. This
app adds a small window and a local socket on top of it.

## What it does

- Set brightness (0–100 %) and color temperature (2800–6500 K).
- Pick a lighting effect (1–11) or back to colour-temperature mode.
- Set the fan speed (0–4).
- **Focus**: boost the light to 100 % for a brighter view while focusing;
  ending it restores the level before Focus.
- Standby: switch the light off.

## The window

```sh
uv sync --extra gui
uv run godox-gui
```

### The app bundle

To open the window from Finder or the Dock, build a small app from a clone of
the repository:

```sh
scripts/make-app.sh            # creates ~/Applications/Godox.app
```

Double-click it (or drag it to the Dock). The first time, macOS asks whether
Godox may use Bluetooth: allow it.

The bundle is **self-contained**: it carries its own copy of the venv, installed
non-editable and without dev packages, so it does not depend on this clone at
all — it keeps working after the clone is moved or deleted. `scripts/make-app.sh`
re-syncs the venv, builds the bundle into `~/Applications`, and ad-hoc-signs it;
rebuild it after pulling changes. Errors go to `~/Library/Logs/godox.log`.

`scripts/restart-app.sh` quits the app cleanly and opens it again.

`godox-control state` prints what the light is doing; `godox-control scan`
finds it; `godox-control provision` sets up a factory-reset light.

## The socket protocol

The window listens on `~/.config/godox-control/control.sock`, so another app
(the macro capture app) can ask for Focus:

```
request  {"focus": true}   or  {"focus": false}
         {"state": true}
reply    {"ok": true, "focus": true, "brightness": 100, "cct": 5600, "message": "..."}
```

One JSON object per line, each way. A client that disconnects while Focus is
on ends it, so a quit or crash of the other app cannot leave the light
boosted.

## Provisioning

The light must be provisioned once (factory reset → provision → rebind):

```sh
uv run godox-control provision
```

That writes the mesh keys to `~/.config/godox-control/mesh_state.json`.

## Notes

- The Godox phone app must be fully closed and out of range: the light takes
  one connection at a time.
- If the Godox app was used before, the mesh sequence number may be stale —
  bump it in `mesh_state.json` or re-provision.

## License

MIT — see [LICENSE](LICENSE). Not affiliated with, endorsed by, or sponsored by
Godox Photo Equipment Co., Ltd.
