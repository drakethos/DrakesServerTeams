# Ward kit: state and what is left

State on 2026-12-25, branch `feature/team-ward-kit` (not merged). Seven figures (Odin, wolf, dragon, raven, stag, bear, sea serpent) on three base
tiers work in game; T-53, T-57, T-58 and V-16 pass. Pictures: `images/ward-figures-ingame.jpg` (game: front, side, night, off),
`images/ward-figures-preview.jpg` (Blender), `images/ward-kit-ingame.png` (wolf and dragon).

## Done

- Channels close during an upgrade. `_openAt = -1` ("redo") was also the "all closed" value; it is `Redo` (-99) now.
- Odin is the default figure. The game's guard stone stays as `stone`; Freya and Thor stay too.
- Grass does not come up through the base when the game's grass system runs (V-16). The earlier pictures had it switched off.

## To decide (Derrick)

- Keep Freya and Thor? They are the game's own statues and have no channels, so they don't light up like the rest.
- Merge? The branch also holds the older banner and logo work (first commit) and needs the unreleased Libs graft branch.

## Spares

Valkyrie (winged helm, wings as the cloak, sword point down), boar, ram, troll.

## How to add a figure

- A function in `Models/make_ward_kit.py`: `Figure`, `band`, `front_panel`, `head_loft`, and the shared helpers `lock` (hair, fur), `feathers`,
  `web_fin`, `grooved` (a bar with a channel), `bead` (a dot of light). Look with `Models/preview_ward_kit.py`.
- Then the `.glb` in `DrakesServerTeams.csproj`, the name in `WardFigures.Ids`, and tests T-57 and V-16.
- About 1.8 m tall, inside a 0.63 m radius (the capture ring), front towards Blender -Y, shallow channels.
- `tube` needs an `up` that is not along the path: upright tubes with the default twist and leave holes.
