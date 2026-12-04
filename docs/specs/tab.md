# INVENTORY tab (TAB)
The INVENTORY tab sits next to PRICES in the Prices menu. It is a copy of the PRICES tab button: the page stays
on the game's PRICES sub-tab and only its list data is swapped while the tab is on. Switching to PRICES, to another
sub-tab or closing the menu puts the game's list back.

## The tab button
- **TAB-001** When the Prices menu opens, a copy of the PRICES tab labeled "INVENTORY" is added to the sub-tab box
  after the other tabs, once; opening the menu again adds no other.
- **TAB-002** A tab that sizes to its text gets the width of its icon, plus the width of the text it shows
  (`text`, as the game may upper-case it, not the `sourceText` it was set from) in its own boldness, plus 0.001, plus
  its extra width; its background gets the same width. A tab of fixed width keeps its size.
- **TAB-003** INVENTORY shows as selected while the tab is on and the page is on PRICES; PRICES shows as selected
  only while the tab is off; on another sub-tab neither does (their backgrounds the same).
- **TAB-004** A menu without sub-tabs, without sub-tab paging or without a PRICES tab gets no INVENTORY tab and no
  error.
- **TAB-005** A tab left over from an earlier savegame in the same game session is removed and replaced by a new
  one.
- **TAB-006** After adding the tab the sub-tab box lays out again.

## Switching on and off
- **TAB-010** Clicking INVENTORY leaves Show Stations first, then runs the game's own PRICES click (or sets the
  page to PRICES when there is none), shows the farm's stock (see LIST-001) and sets the page header to INVENTORY.
- **TAB-011** Clicking PRICES switches the tab off: the game's full list comes back and is reloaded, the selected
  good stays selected in it, the header gets its text back, and the game's own PRICES click runs.
- **TAB-012** Switching to another sub-tab while the tab is on (keyboard paging) switches it off on the next frame,
  leaving that sub-tab's header alone.
- **TAB-013** While the tab is on, every frame puts the INVENTORY header back when the game changed it.
- **TAB-014** Clicking INVENTORY again while the tab is on filters the game's full list again and keeps the header
  text from before the first click, which TAB-011 puts back.

## Closing the menu
- **TAB-020** Closing the menu while the tab is on puts the full list back silently: no list reload, no selection
  change event and no button bar update; the selected good stays selected in the full list, at its first place
  when the list has it twice (the list's first row when it isn't there). The list is reloaded once the next time
  the menu opens with the tab off.
- **TAB-021** Closing the menu with the tab off changes nothing.

## Hooks and the savegame session
- **TAB-030** The mod hooks the frame's open, close, update and accepted goods functions and the four list
  functions once; they act only between the map's load and its unload (`InGameMenuStatisticsFrame.sptHandler`).
  Without it the game's functions run unchanged.
- **TAB-031** The game's own open, update and accepted goods functions run before the mod's, its close after the
  mod's.
- **TAB-032** When the map unloads, the tab is switched off and removed, and the PRICES tab gets back exactly its
  own click and selection functions (its background too).
- **TAB-033** A controller's shoulder buttons page past INVENTORY; it is opened with the mouse. [manual]
- **TAB-034** INVENTORY looks like the game's own sub-tabs and fits beside them. [manual]
