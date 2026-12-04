# Hiding locations (HIDE)
A player can hide whole storage locations they don't want to see in the INVENTORY list, and show them again. The
buttons sit in the menu's bottom bar while the tab is on; the hidden list is the player's own and is kept in the
game's modSettings folder, not in the savegame.

## Hiding and showing
- **HIDE-001** HIDE hides the location of the selected section; UNHIDE on a hidden one shows it again. The list is
  filtered again at once.
- **HIDE-002** A location is hidden by its key (see STOCK-070), so hiding one location of a placeable hides all of
  its locations (a barn's FEEDING ROBOT and ANIMALS go together).
- **HIDE-003** Hidden locations are left out of the list; with SHOW HIDDEN on they are listed with "(HIDDEN)" in
  their heading (see LIST-010). SHOW HIDDEN is off when the menu is first used and toggles the list at once.
- **HIDE-004** Without a selected location (Show Stations, no list, or a list the game rebuilt) HIDE does nothing.
- **HIDE-005** SHOW HIDDEN stays as the player set it while the savegame is loaded, also when the menu is closed and
  opened again; after the map unloads it is off again, so the next savegame in the same game session starts with
  hidden locations left out.

## Buttons
- **HIDE-010** While the tab is on and outside Show Stations, the PRICES sub-tab's bottom bar gets HIDE (UNHIDE
  when the selected location is hidden) when a location is selected, and "SHOW HIDDEN (n)" ("HIDE HIDDEN (n)"
  while hidden ones are shown) when n of the farm's locations are hidden, n above 0.
- **HIDE-011** The buttons take the first of Menu Extra 2, Menu Extra 3 and Menu Extra 4 that the PRICES bar
  doesn't use yet, HIDE first; a button without a free action is left out, and an action the game doesn't have is
  skipped.
- **HIDE-012** The buttons are only rebuilt, and the bar updated, when a button text changes or the game replaced
  its button list or dropped the buttons; otherwise every frame leaves the bar alone.
- **HIDE-013** Show Stations, a missing button list and switching the tab off remove the mod's buttons (only those)
  and update the bar; closing the menu removes them without updating the bar. The other sub-tabs' bars are never
  changed.

## The saved list
- **HIDE-020** Every HIDE and UNHIDE saves the hidden keys, sorted, to
  `modSettings/FS25_FarmInventory_hidden.xml` in the player's profile (`farmInventoryHidden.location(i)#key`),
  creating the folder first.
- **HIDE-021** Loading a map reads the list back; without the file nothing is hidden, and entries without a key
  are skipped.
- **HIDE-022** When the file can't be written the log says `[FarmInventory] could not save the hidden list`.
