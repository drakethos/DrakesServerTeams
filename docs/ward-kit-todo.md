# Ward kit: to do next

State on 2026-12-23, branch `feature/team-ward-kit` (not merged). Wolf, dragon and the three base tiers work in game.
Pictures: `images/ward-kit-ingame.png` (game), `images/ward-kit-preview.png` (Blender).

## Broken, fix first

- [ ] **Channels stay open during an upgrade (T-58).** The figure should close up while the new base rises. Likely cause, not proven: in
      `Visuals/TeamWardVisual.cs`, `_openAt = -1f` means "redo", but -1 is also the "all closed" value, so nothing is applied. Try -99f.
- [ ] **T-58 expects the wrong count:** `plugs 7/7` should be `plugs 6/6` (tier 2 has 5 sheets, the wolf 1).
- [ ] **T-57 is out of date:** it expects `stone|stone_runes:1 slots`; the statue is now read from the game and returns
      `stone|stone_runes:2 slots 1324 tris|channels 1`. A new Odin replaces this check anyway.
- [ ] **Grass pokes up through the bases.** Seen in test pictures, where the test also switches grass updates off; check in normal play first.
- [ ] After fixing, rerun T-57, T-58 and V-15.

## New figures (Derrick, 2026-12-23)

The game's old man now looks lame beside the others. Goal: 5 to 8 figures, all standing up in the same bell-shaped profile, with
overlapping bands, a rune down the front, carved channels and glowing eyes.

Asked for:

- [ ] **Odin, new version.** Still clearly Odin, but as lively as the wolf and dragon. Ideas: deep hood, one glowing eye and one scarred shut,
      long braided beard over the rune panel, cloak in layered bands with channels, Gungnir held upright, a raven on the shoulder.
      Decide whether it replaces the game's statue as the default or stands beside it.
- [ ] **Raven.** Wings folded round the body like the dragon's, layered feather bands, heavy beak, light between the long feathers.
- [ ] **Stag, new model.** Upright chest and forelegs, thick neck mane as the beard, broad antlers with light running up them. Replaces the old one
      (`make_team_figures.py`, `figure_stag.glb`), which is still the first attempt's style.

Proposed, Derrick to pick:

- [ ] **Bear.** Reared up, heavy shoulders, paws on the rune panel. The widest, strongest outline.
- [ ] **Serpent (Jormungandr).** Coiled upright, the coils are the bands, light between them, hooded head on top.
- [ ] **Valkyrie.** Winged helm, wings as the cloak, sword point down over the rune panel. The only other human figure.
- Spares: boar (tusks, bristled back), ram (curled horns), troll.

With Odin, wolf, dragon, raven, stag, bear, serpent and valkyrie that makes 8.

## How to

- Models: add a function to `Models/make_ward_kit.py` (`Figure`, `band`, `front_panel`, `head_loft`), look with `Models/preview_ward_kit.py`.
- Then add the `.glb` to `DrakesServerTeams.csproj` and the name to `WardFigures.Ids`.
- Each figure: about 1.8 m tall, inside a 0.63 m radius (the capture ring), front towards Blender -Y, shallow channels.
- Freya and Thor are borrowed from the game's own statues and have no channels; decide whether to keep them once the set is complete.
