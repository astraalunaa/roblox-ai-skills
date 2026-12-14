# Upstream v2.0, and what this fork did with it

This fork started as the **1.0 pack** (`5aad881`) plus a long modification pass on
this machine. Upstream has since shipped **v2.0** (`cf6891a`, tagged `v2.0`): a
"300-star update" that reworked every skill, added seven new ones, and switched
the installer to `npx`.

It is merged here on `main`. This file is the record of *how*, so the next
upstream release is a ten-minute job instead of an afternoon.

## What came across

| From upstream v2.0 | Status here |
|---|---|
| 7 new skills: `game-feasibility`, `obsidian-brain`, `roblox-cutscene`, `roblox-game-health`, `roblox-game-ideas`, `roblox-liveops`, `roblox-market-research` | **Taken as-is** |
| ~330 files nobody here had touched | **Taken as-is** |
| The 35 files both sides changed | **This fork's version kept**, then reviewed below |
| `install.sh` / `README.md` / new `npx` installer | **Taken** (upstream's are strictly newer) |

The merge was `git merge upstream/main -X ours`, then the files in the table below
were checked one by one. `-X ours` still merged upstream's *non-conflicting* hunks
inside those files - it only resolves overlapping edits - so the result is "my
work, plus upstream's additions where they did not collide", not a blind revert.

## The 35 files both sides changed

Grouped by what the fork's version actually does that upstream's does not.

### `roblox-code` (5)

| File | The fork's change |
|---|---|
| `SKILL.md` | No framework: services/controllers are plain Modules run by `Lifecycle`; typed `Network`; type-gate guidance |
| `scripts/new_project.py` | The whole scaffold: `Core/Lifecycle.luau` + spec, `Network.luau` (TypedRemote), Scribe bundle, Fusion `UIController`, Rokit pins incl. `luau-lsp` |
| `scripts/check.py` | Upstream's file **taken** (3 extra real gates: ambiguous calls, part placement, types), then the `aftman` → `rokit` message fix re-applied |
| `references/traps.md` | Rewritten lifecycle/network traps |
| `LOCAL.template.md` | Machine-specific paths and tool names |

### `create-roblox-game` (13)

| File | The fork's change |
|---|---|
| `SKILL.md` | Stack table (Rokit, no framework, TypedRemote), section/handoff wording |
| `scripts/push_sources.py`, `push_module.py`, `push_patch.py`, `rbxlx_sources.py`, `push_zstd.py`, `publish_store.py` | The MCP sync path: building `.rbxlx` from Rojo instead of pushing per-file |
| `scripts/place_state.py`, `preflight.py`, `section.py`, `validate.py`, `verify_sync.py`, `verify_wired.py`, `new_game.py` | Assorted hardening from real builds |
| `references/pipeline.md`, `mcp.md`, `recovery.md`, `sync.md` | Rewritten around the built-file sync and the new module-state limits |

### Everything else (17)

`roblox-ui` (6: `SKILL.md`, `scripts/ui_build.py`, `verify_ui.py`,
`references/ui-recipes.md`, `scripts/emit_mount.py`, `scripts/detect_ui_framework.py`),
`roblox-map` (3), `roblox-build-orchestrator` (2), `roblox-skills-setup` (2),
`roblox-animation` (1), `roblox-3d-model` (1), `roblox-vfx` (2).

**Where the two forks genuinely disagree**, rather than one being ahead:

- **`roblox-ui`.** Upstream v2.0 dropped Fusion emission entirely and went to
  plain Instances + `nineslice` + a `SettingsController`. This fork has a Fusion
  0.3 **component** emitter (`Components/*.luau`), the `ScaleLayout` page system,
  per-device PNGs and `verify_framework_bindings.py`. That is a design fork, not
  a stale copy: this fork's UI work is what `roblox-code`'s `UIController`
  mounts. Upstream's new UI files arrived as *additional* files
  (`nineslice.py`, `verify_gestalt.py`, the settings/localization references)
  and can be adopted feature by feature.
- **`roblox-code/check.py`.** Upstream's gate list is a superset of the fork's
  and was taken wholesale. The only fork line re-applied is the tool-manager
  name in two skip messages.

## What is intentionally different from upstream, in one line each

- No service framework. Knit was archived 2024-07-31; `Lifecycle` is 30 lines
  and a spec, and `services` is a plain name→module table.
- One typed `Network.luau` instead of bare `RemoteEvent`s, because a wrong
  payload should be a squiggle, not a runtime nil.
- Six gates before Studio (build, test, ambiguous calls, placement, types,
  lint/format), not four.
- Generated asset libraries (VFX textures, ~250 MB) are built by the skill, never
  committed. See `.gitignore`.

## Pulling the next upstream release

```sh
git fetch upstream --tags
git log --oneline main..upstream/main          # what is new
git diff --stat main...upstream/main | tail    # how big

# list files BOTH sides touched since the last common base - the review list
base=$(git merge-base main upstream/main)
comm -12 <(git diff --name-only "$base" main | sort) \
         <(git diff --name-only "$base" upstream/main | sort) > /tmp/both.txt

git switch -c upstream-next
git merge upstream/main -X ours
# then review every file in /tmp/both.txt by hand; upstream's non-conflicting
# hunks are already in, this list is where the judgement calls live.

git switch main && git merge --ff-only upstream-next
```

Then re-run the proof before trusting it:

```sh
cd /tmp && rm -rf proof
python ~/.claude/skills/roblox-code/scripts/new_project.py "Proof" --dir /tmp/proof
cd /tmp/proof && rokit install && wally install
python ~/.claude/skills/roblox-code/scripts/check.py     # all gates must be green
```

## Publishing this fork

The repo currently has one remote, `upstream` (SyphoDev-yt). To publish:

```sh
# once, on GitHub: fork SyphoDev-yt/roblox-ai-skills (the web button, or `gh repo fork`)
git remote add origin git@github.com:<you>/roblox-ai-skills.git
git push -u origin main

# later, to pull upstream again without renaming anything:
git fetch upstream && git merge upstream/main
```

`origin` = your fork (push here), `upstream` = SyphoDev's repo (fetch from here).
Never push to `upstream`.
