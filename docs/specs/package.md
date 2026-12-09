# The mod package (MOD)
What `modDesc.xml` and the l10n file declare, how the scripts load, also when game parts they need are missing,
and what the mod does in multiplayer.

## modDesc.xml
- **MOD-001** The mod is "Farm Inventory Plus" by "DTM Mods, PropaineX", descVersion 116, supports multiplayer and
  has the icon `icon_farmInventory.dds`.
- **MOD-002** The scripts load in this order: `scripts/FarmInventory.lua`, `scripts/SiloLoadFilter.lua`. They
  register two mod event listeners: FarmInventory (loadMap, deleteMap) and SiloLoadFilter (loadMap, update,
  deleteMap).
- **MOD-003** The description is in the 27 game languages (en, de, fr, fc, es, ea, it, nl, pl, cz, br, pt, ru, uk,
  tr, hu, ro, sv, da, no, fi, jp, kr, ct, cs, id, vi). The English one starts with the lines `Description:`,
  `Hotkeys:` and `GitHub: https://github.com/DTM-Mods/FS25_FarmInventory`, the German one with `Beschreibung:`,
  `Tastenkombinationen:` and the same `GitHub:` line.
- **MOD-004** The mod has no key bindings of its own: modDesc.xml declares no actions and no input bindings.
- **MOD-005** The diagnostic script `scripts/SiloPricesDiag.lua` is not loaded (modDesc.xml doesn't name it) and
  not shipped (`.modignore` leaves it out); it still compiles.
- **MOD-006** Every description names the tab and its buttons as the game shows them, in capitals: INVENTORY,
  HIDE and SHOW HIDDEN; none calls the tab "Inventory".

## Texts
- **MOD-010** `translations/l10n_en.xml` has every text the scripts use, in English: INVENTORY, "No goods stored in
  your silos, productions or animal pens.", SILO, STORAGE, FEEDING ROBOT, BUNKER SILO, PRODUCTION, ANIMALS, HIDE, UNHIDE,
  SHOW HIDDEN, HIDE HIDDEN and HIDDEN.

## Loading
- **MOD-020** Without the game's statistics frame class, the log says `[FarmInventory] InGameMenuStatisticsFrame
  not available, tab disabled`, and there is no hook, no tab and no error; the stock functions still work.
- **MOD-021** When the frame class has no PRICES sub-tab (`SUB_CATEGORY.PRICES`), the log says
  `[FarmInventory] InGameMenuStatisticsFrame.SUB_CATEGORY.PRICES not available, tab disabled`, and the frame isn't
  hooked.
- **MOD-022** A list function missing from the frame class is left alone and logged as
  `[FarmInventory] InGameMenuStatisticsFrame.<name> not found, PRODUCTIONS section may not show`; the other hooks
  still go in.
- **MOD-023** Without `LoadTrigger.toggleLoading` the log says `[SiloLoadFilter] LoadTrigger.toggleLoading not
  available, filter disabled` and the filter registers nothing; with it the log says `[SiloLoadFilter]
  LoadTrigger.toggleLoading hooked, empty fill types hidden`.
- **MOD-024** Loading the scripts again in the same game session (the next savegame) doesn't wrap the game's
  functions a second time.

## Multiplayer
- **MOD-030** Everything runs in each player's own game: the mod has no network events, sends nothing and writes
  nothing into the savegame; each player sees their own farm's stock (see STOCK-002).
- **MOD-031** On a multiplayer client the amounts match what the farm's storages hold on the server. [manual]
