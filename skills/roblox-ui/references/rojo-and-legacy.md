# Rojo projects and older tooling

The main workflow in `SKILL.md` builds straight into Roblox Studio through the
Studio MCP. Read this file only if the project is synced from disk with **Rojo**.

## Contents
1. Building for Rojo (`--model`)
2. Content properties cannot travel through a live Rojo session
3. The icon bank (Rojo only)
4. File-based gates: `verify_labels.py`, `verify_icon_wiring.py`, `verify_name_contract.py`

---

## 1. Building for Rojo

```bash
python scripts/ui_build.py <spec>.json --out src/StarterGui --model --icons icons
```

`--model` adds `Page.model.json` next to the PNG and Luau. Rojo takes the
ScreenGui's name from the FILE name, so the root carries no `name` field. In a
Rojo project the file on disk is the source of truth: do not leave a page built
by `execute_luau` in the place as well, or Studio holds two copies that drift.
Clear injected instances after a screenshot.

## 2. Content properties and the live Rojo plugin

Measured 2026-09-06: connecting a live Rojo session died with

    RbxDom.EncodedValue:196: unexpected Content value 'rbxassetid://1234567890'

and NOTHING synced. `rojo build` (the CLI) accepted the same file, so every
offline gate passed. The mismatch is between the CLI's encoder and the plugin's
Lua decoder for Roblox's newer Content type.

So by default the `.model.json` carries no `Image` (or other Content) property.
Every icon keeps an `IconName` attribute and a client controller applies the id
at runtime from a generated bank. `--keep-content` ships the real ids in the
`.model.json` anyway (fine for `rojo build`, risky for live sync).

The Luau builder is unaffected and always carries the real id, which is why the
Studio MCP path needs none of this.

## 3. The icon bank

```bash
python scripts/gen_icon_bank.py --map icons.json --out src/shared/Config/UiIcons.luau
```

Writes a ModuleScript `{ coin = "rbxassetid://..." }` from the same `icons.json`
the uploader writes. A controller turns `IconName` into an id with it.

## 4. File-based gates

These read `.model.json` files and a `src/` tree on disk. In a Studio-first
project use `references/studio_checks.luau` through `execute_luau` instead.

```bash
python scripts/verify_labels.py --ui src/StarterGui --client src/client
python scripts/verify_icon_wiring.py --gui src/StarterGui --bank src/shared/Config/UiIcons.luau
python scripts/verify_name_contract.py --gui src/StarterGui --contract ui/name_contract.json
```

`verify_name_contract.py` is useful outside Rojo too: when controllers are
written before the UI, build with `--model` into a scratch folder just to run it.
It checks that every name a controller binds exists with the right shape (a
button where `IsA("GuiButton")` is tested, a `Text` child where SetText writes).

`upload_icons.py` uploads through Open Cloud and needs `upload_asset.py` from the
separate `roblox-3d-model` skill plus `ROBLOX_API_KEY` and a user or group id.
Upload as assetType **Image, never Decal**: a Decal wraps an image and has a
different id; assigning it renders nothing, with no error.
