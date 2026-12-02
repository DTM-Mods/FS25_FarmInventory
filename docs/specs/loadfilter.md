# Silo load filter (LOAD)
At a silo's load trigger the game lists the goods the player can load. The mod shows only the goods actually in
stock there, so empty entries don't have to be scrolled past. It swaps the source's `getAllFillLevels` for a
filtered one only while the game builds that list (`LoadTrigger.toggleLoading`).

## The list
- **LOAD-001** The fill type list at a load trigger lists only the goods the source holds 0.5 liters or more of
  (`SiloLoadFilter.MIN_LEVEL`).
- **LOAD-002** When no good reaches 0.5 liters the game's own list is used unchanged.
- **LOAD-003** The list stays the game's when the trigger is already loading (the key stops loading), when the
  trigger or its source has infinite capacity, when the source isn't a table or has no `getAllFillLevels`, and when
  the fill levels aren't a table.
- **LOAD-004** The source's own fill level table is not changed; every other value `getAllFillLevels` returns, and
  every result of the game's function, is passed on.
- **LOAD-005** An entry whose amount isn't a number is left out of the filtered list like an empty one.

## Cleaning up
- **LOAD-010** After the game's function, the source has exactly its own `getAllFillLevels` back (its own field,
  or none so the class function shows again).
- **LOAD-011** If the game's function stops with an error, the swap is undone on the next frame (several newest
  first), and also when the map unloads.
- **LOAD-012** The hook acts only between the map's load and its unload (`LoadTrigger.sltHandler`); without it the
  game's function runs unfiltered.
