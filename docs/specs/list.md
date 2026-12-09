# INVENTORY list (LIST)
While the INVENTORY tab is on, the Prices page's product list shows the farm's stock: one section per storage
location with a heading, and under it the goods stored there with the amount in that place. The game still draws
the rows, so stations, prices and price history stay as on PRICES; the mod only changes which rows there are, the
headings and the amount texts.

## Sections and rows
- **LIST-001** The list has one section per location (see STOCK-060 for the order) that has something to show;
  locations with no good of 0.5 liters or more are left out, except a feeding robot, which is listed while it has a
  bin to show, empty or not (see LIST-004).
- **LIST-002** A section's rows are the game's own price list entries (the same objects) whose good the location
  holds 0.5 liters or more of, in the game's list order over all of its sections; a good kept in two places shows
  under both.
- **LIST-003** Price list entries are read in every shape: a fill type index, `{index}`, `{fillTypeIndex}`,
  `{fillType = index}` or `{fillType = {index}}`; an entry without a fill type index is never listed.
- **LIST-004** A feeding robot's section lists every bin in bin order, empty ones too, each with the game's price
  list entry of its good, or the good's fill type when the price list doesn't have it; a bin whose good neither
  has is left out, and the remaining bins stay matched to their rows.
- **LIST-007** A STORAGE section (STOCK-025) also lists the goods it holds 0.5 liters or more of that the game's
  price list doesn't have (no station on the map buys them), each as its fill type, after the price list's rows and
  sorted by the good's title; a good the fill type manager doesn't know is left out. Other kinds of location list
  only price list entries (LIST-002).
- **LIST-005** Without list data (no `fillTypes` on the frame) nothing is listed and nothing is swapped.
- **LIST-006** Filtering again while the filtered list is in place starts from the game's full list again, which
  stays the list that is put back.

## Headings
- **LIST-010** A section's heading is `<KIND>  |  <location name>` with the kinds SILO, STORAGE, FEEDING ROBOT,
  BUNKER SILO, PRODUCTION and ANIMALS; a hidden location that is shown gets `  (HIDDEN)` after it.

## Amounts
- **LIST-020** After the game fills a row, the row's stored amount text shows the amount of that good in that
  location in the game's volume format without decimals (`500 l`).
- **LIST-021** The amount text is the cell's first attribute of `storage`, `fillLevel`, `storageAmount`, `amount`,
  `stock`, `quantity` that is a text element; else the first text element in the cell (depth first) whose text is
  not the good's name and is `-` or holds a digit. It is remembered on the cell; a cell without one gets no amount
  and no error.
- **LIST-022** A feeding robot row shows `<fill level> / <capacity>`, the fill level in the game's number format
  and the capacity in its volume format, both without decimals (`107,103 / 120,000 l`), and every other text of
  the row except the good's name is cleared (no prices).
- **LIST-024** A STORAGE row of a good not in the price list (LIST-007) shows its amount as in LIST-020, and every
  other text of the row except the good's name is cleared (no prices); its rows of goods in the price list keep the
  game's prices.
- **LIST-023** The game's own row function always runs first and its result is returned.

## Serving the list
- **LIST-030** Only the product list is served from the filtered list (number of sections and rows, headings,
  rows), and only while the tab is on, outside Show Stations and while the game hasn't changed the list (the frame's
  list is still the mod's filtered table, with as many sections as when it was filtered, and every row still holds
  the entry it was filtered with: an entry replaced in place or a section added is a changed list); any other list
  or state gets the game's own functions.
- **LIST-031** A section that isn't there has no rows.
- **LIST-032** When the game rebuilds its list while the tab is on, the next frame filters the new list (which
  becomes the full list to put back) and reloads it.
- **LIST-033** Filtering keeps the selected good selected, at the first place it is in the new list, or else
  selects the first row of the first section with rows; the list is reloaded.
- **LIST-034** When the game replaced or changed the list while the tab was on and the tab is switched off before
  the next frame filtered it again (PRICES click, another sub-tab or closing the menu), the game's list stays: the
  full list from before is not put back over it.

## Nothing in stock
- **LIST-040** With nothing to list (outside Show Stations) the page hides the price list, its slider, the
  fluctuations background and container and the no fluctuations text, and the no selling stations text shows
  "No goods stored in your silos, productions or animal pens."; elements the page doesn't have are skipped.
- **LIST-041** When there is something to list again, or the tab is switched off, each of those elements gets back
  the visibility it had, and the no selling stations text its own text and visibility.

## Show Stations
- **LIST-050** In Show Stations with the tab on, a station's accepted goods are limited to goods the farm has 0.5
  liters or more of in all its locations together; an entry without a fill type index stays, and the station's
  price list is reloaded. With the tab off, or without a selected station, nothing changes.

## In the game
- **LIST-060** The rows, headings and amounts line up in the game's Prices page, and the right side shows the
  stations, prices and price history of the selected good as on PRICES. [manual]
