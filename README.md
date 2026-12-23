<p align="center">
  <img src="assets/banner.svg" alt="Destruction Simulation: Break things on cue, with debris that sells the impact" width="100%">
</p>

# Destruction Simulation

> With this skill, Claude can plan, build, bake, check and render a staged break in Blender that happens on a chosen frame and at a chosen point.

[![Validate](https://github.com/cbevss/claude-destruction-simulation/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-destruction-simulation/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-destruction-simulation?sort=semver)](https://github.com/cbevss/claude-destruction-simulation/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

A destruction shot fails in familiar ways: the object explodes on the first frame, refuses to break, sags before it is touched, or falls into equal cubes. This skill gives Claude the fracture code, the bond and trigger logic, the headless bake with a numeric fault check, and the rules behind them.

The central one: a Blender breaking threshold is an impulse per simulation substep, so the same number means a different strength at another substep count, frame rate or time scale.

![A grey slab is punched through by a dark sphere; rubble flies out behind and dust rolls off the hole](assets/previews/wall-impact.gif)

Rendered by `scripts/blender_destroy.py` from `templates/concrete-wall.json` and assembled by `scripts/sheet.py`. Blender 5.3.1, Cycles CPU, 480x270, 16 samples.

## What it does

- Voronoi fracture in pure Python, seeded uniformly, towards an impact point, radially for panes, or stretched into splinters.
- Fracture of closed custom meshes, including hollow ones, by bisecting along cell planes.
- A breakable bond network with weakening near the hit and anchors to hold what survives.
- Triggers on a chosen frame: a keyed projectile, a burst without a visible object, or a released collapse.
- Slow motion through the rigid body time scale, with launch speeds corrected for it.
- Headless bake, then checks for early movement, explosion, tunnelling and breaks, plus a sound cue sheet.
- Chips and dust placed where bonds actually opened.
- A fragment budget from the camera and from measured bake times.

## Use cases

- A product bursting through a wall or pane in an advert.
- A vessel or casing shattering in slow motion.
- A logo plinth or column collapsing on a beat.
- Diagnosing a rigid body setup that explodes, will not break or floats.
- Turning a finished bake into timing notes for sound design.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-destruction-simulation --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-destruction-simulation --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-destruction-simulation.git ~/.claude/skills/destruction-simulation
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-destruction-simulation.git "$HOME\.claude\skills\destruction-simulation"`. For a single project, clone into `.claude/skills/destruction-simulation` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/destruction-simulation`.

To update: `npx skills update destruction-simulation --global`. To remove: `npx skills remove destruction-simulation --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request is about breaking, shattering or collapsing something in Blender, or about a fracture simulation that misbehaves. You can also call it with `/destruction-simulation` followed by the task.

```text
Smash a ball through a 2 m concrete panel on frame 24 and keep the edges standing.
This glass pane should burst towards camera in slow motion without the cracks showing beforehand.
My fractured wall explodes on frame 1. Find out why and fix it.
Nothing breaks when the hammer hits. Tune the constraints.
Fracture this vase so the pieces are small at the impact and large at the rim.
Collapse the brick pier on frame 40 and give me a cue sheet for the sound editor.
How many fragments can I afford for a 3 second shot at 4 m from a 50 mm lens?
```

## Example output

`templates/ceramic-vase.json`: a hollow vessel fractured into 90 pieces, struck at time scale 0.2, returning to full speed for the settle.

![Six frames from contact to the settled pile of shards](assets/previews/vase-slow-motion.jpg)

Frames 11, 15, 19, 25, 40 and 60, rendered by `scripts/blender_destroy.py` (Blender 5.3.1, Cycles CPU, 32 samples). The cue sheet from the same run is `examples/advanced/cues.csv`.

![Pane bursting: intact, opening, debris in flight](assets/previews/glass-burst.jpg)

`templates/glass-burst.json`, frames 9, 14 and 30.

![Pier standing, falling, and lying as rubble](assets/previews/column-collapse.jpg)

`templates/column-collapse.json`, frames 8, 24 and 48.

![Timber plank struck from above: before contact, splintering, and the stubs left on both anchors](assets/previews/timber-plank.jpg)

`templates/timber-plank.json`, frames 19, 21 and 50, with `--motion-blur 0.5` (Blender 5.3.1, Cycles CPU, 24 samples).

![Front section of four seeding patterns](assets/previews/patterns.png)

The four seeding patterns, drawn by `python scripts/sheet.py patterns` with Pillow 13.0.0.

## Compatibility

| Item | Status | Notes |
|---|---|---|
| Blender 5.3.1, Windows 11, background | Tested | all Blender scripts and templates |
| Python 3.13, Pillow 13.0.0 | Tested | planning, analysis and sheet scripts |
| Linux, macOS | Documented, not tested | no platform-specific code |
| Blender 4.2 LTS to 4.5 | Documented, not tested | property names checked in the 4.2 source |
| Blender 3.x | Conceptual | material code would need changes |

Details are in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: Claude Code only.

To run the scripts: Python 3.10 or newer (tested on 3.13); Pillow for `sheet.py`; Blender 5.3 for `blender_destroy.py`, `mesh_fracture.py` and `bake_driver.py`.

## Repository structure

```text
SKILL.md                 workflow, rules and acceptance criteria
references/              fundamentals, configuration, workflows, advanced, troubleshooting, QC, compatibility, sources
scripts/voronoi.py       cells and seeding
scripts/shot.py          configuration, bonds, trigger keys
scripts/mesh_fracture.py fracture of closed meshes (Blender)
scripts/blender_destroy.py build, bake, debris, dust, render (Blender)
scripts/bake_driver.py   bake and check any .blend (Blender)
scripts/events.py        faults, break frames, hits, cue sheet
scripts/debris.py        ballistic chips and dust sources
scripts/budget.py        fragment limit and bake estimate
scripts/sheet.py         contact sheets, GIF, pattern figure
templates/               five shots and a bake calibration
examples/                basic, intermediate, advanced
tests/                   pytest suite
assets/                  banner and previews
```

## Testing and validation

The tests cover the geometry (cells fill the box, stay nearest their seed, are closed), seeding, threshold and trigger maths, break, hit and fault detection, chip motion, the budget, the templates and `--help` of each script. With Blender present they also bake a small wall, re-bake the saved file and fracture four hollow and concave shapes.

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

The Blender tests run when `blender` is on PATH or `BLENDER` points to it; they share one Blender session (`tests/blender_checks.py`). If Blender has to be launched some other way, run that file there and set `BLENDER_RESULTS` to the JSON it writes.

Local result on Windows 11 with Python 3.13 and Blender 5.3.1: 61 passed, 0 failed, 0 skipped, with the Blender checks run in one background session and read back through `BLENDER_RESULTS`. Without Blender the nine Blender tests are skipped. CI runs the validator and tests on Ubuntu without Blender, so the Blender tests are skipped there. Linux, macOS, Blender 4.x and GPU rendering were not tested.

## Troubleshooting

| Problem | Fix |
|---|---|
| Fragments burst apart on frame 1 | switch the collision margin off; apply object scale |
| Nothing breaks | halve `bonds.strength`; it is an impulse per substep |
| Different result after raising substeps | re-tune, or use `force` mode for load-driven shots |
| `shot.py` rejects the time scale | move the ramp after contact |
| Script failed but exit code is 0 | add `--python-exit-code 1` |

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Are the strength values real material strengths?** No. They are art-direction values tuned for this solver.

**Can it fracture my model?** If it is a closed mesh. Set `target.mesh` to `file.blend:ObjectName`; object scale is applied for you.

**Does it need the Cell Fracture add-on?** No.

**Is the result repeatable?** Two bakes of the same file in Blender 5.3.1 gave identical positions. Keep the baked file for approved takes.

**Can it do smoke or fire?** No. The dust is a few animated volumes; use fluid-simulation for flow.

## Known limitations

- Voronoi only: no brick bond layouts, fibrous tearing, bending metal or runtime re-fracture.
- Whole-number frame rates only; simulate 23.976 at 24 and conform.
- One strength law per object; materials cannot be mixed inside one config.
- Mesh bisection can leave open fragments on finely tessellated curved sources (2 of 150 on a sphere). The report counts them.
- Chips do not collide with fragments, only with a flat floor.
- Custom mesh textures and UVs are not carried over; fragments receive generated materials.
- The intact-to-fragments swap assumes both shade alike.

## Related skills

- [blender-physics-simulation](https://github.com/cbevss/claude-blender-physics-simulation): general rigid body, cloth and cache setup.
- [particle-simulation](https://github.com/cbevss/claude-particle-simulation): large particle systems.
- [fluid-simulation](https://github.com/cbevss/claude-fluid-simulation): smoke, fire and liquid.
- [speed-ramping](https://github.com/cbevss/claude-speed-ramping): retiming finished footage.
- [cinematic-sound-design](https://github.com/cbevss/claude-cinematic-sound-design): impacts and debris sound from the cue sheet.
- [exploded-view-animation](https://github.com/cbevss/claude-exploded-view-animation): clean disassembly.

The whole collection: [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

Corrections and tested examples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). No third-party assets are bundled; all meshes, materials and images are generated by the code here.
