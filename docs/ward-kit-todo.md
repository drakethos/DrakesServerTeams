# Ward kit: state and what is left

State on 2026-12-25 (0.3.0-beta.1). Seven figures (Odin, wolf, dragon, raven, stag, bear, sea serpent) on three base
tiers work in game; T-53, T-57, T-58 and V-16 pass. Pictures: `images/ward-figures-ingame.jpg` (game: front, side, night, off),
`images/ward-kit-ingame.png` (wolf and dragon).

## Done

- Channels close during an upgrade. `_openAt = -1` ("redo") was also the "all closed" value; it is `Redo` (-99) now.
- Odin is the default figure, without spear and raven (`ODIN_EXTRAS = True` in `make_ward_kit.py` brings them back). The game's guard stone stays as `stone`. Freya and Thor (the game's statues, no channels) are removed.
- Grass does not come up through the base when the game's grass system runs (V-16). The earlier pictures had it switched off.

## Left

- Nothing has run on Windows or a dedicated server yet with the bundle and without Jotunn. Suites `-Server` and `-Player2` need a server and a second player.

## Spares

Valkyrie (winged helm, wings as the cloak, sword point down), boar, ram, troll.

## How to add a figure

- A function in `Models/make_ward_kit.py`: `Figure`, `band`, `front_panel`, `head_loft`, and the shared helpers `lock` (hair, fur), `feathers`,
  `web_fin`, `grooved` (a bar with a channel), `bead` (a dot of light). Look with `Models/preview_ward_kit.py`.
- Then `python3 Models/bake_bundle.py`, the name in `WardFigures.Ids`, and tests T-57 and V-16.
- About 1.8 m tall, inside a 0.63 m radius (the capture ring), front towards Blender -Y, shallow channels.
- `tube` needs an `up` that is not along the path: upright tubes with the default twist and leave holes.
