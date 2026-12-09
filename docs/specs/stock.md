# Farm stock (STOCK)
What the mod counts as the farm's stock: one storage location per silo, storage building, feeding robot, bunker
silo, production point and animal pen the farm owns, each with the goods it holds and their amounts in liters. The INVENTORY list,
Show Stations and the hidden list all build on these locations.

## Which placeables count
- **STOCK-001** Only placeables owned by the listed farm (`getOwnerFarmId()` equal to its farm id) count. Without a
  placeable system or without a farm id there are no locations.
- **STOCK-002** The listed farm is the menu frame's `playerFarm.farmId`, or `g_currentMission:getFarmId()` when the
  frame has no player farm.
- **STOCK-003** One placeable gives one location per storage spec it has (silo, storage building or production
  point, feeding robot, bunker silo, animal pen), so a barn with a feeding robot is both a FEEDING ROBOT and an ANIMALS location.
- **STOCK-004** A location's name is the placeable's `getName()`, or an empty name when the placeable has no
  `getName`.
- **STOCK-005** A good counts with an amount above 0 only; amounts of 0 or less and missing amounts are not
  recorded, and the same good from several storages of one location is added up.

## Silos
- **STOCK-010** A silo (`spec_silo`) is one SILO location with the goods of all its storages (`storages[i].fillLevels`).
- **STOCK-011** A silo extension (`spec_siloExtension.storage`) owned by the farm is added into the own silo whose
  loading station or unloading station is among the keys of the extension's `loadingStations` or
  `unloadingStations`, also when that silo has only one of the two stations.
- **STOCK-012** A silo extension connected to no own silo is a SILO location of its own, with the extension's name,
  after the silos.
- **STOCK-013** A silo whose every stored good is a liquid comes after all other silos (liquid storage right after
  the dry silos); a silo with nothing stored counts as dry.
- **STOCK-014** A fill type is a liquid when the map's `LIQUID` fill type category has it, or else when its name
  is, ends with, or has as a part between underscores one of MILK, WATER, DIESEL, HERBICIDE, LIQUIDFERTILIZER,
  LIQUIDLIME, LIQUIDMANURE, DIGESTATE, DEF, METHANE, OIL, SYRUP, JUICE, WHEY, CREAM, VINEGAR, BRINE, SLURRY or
  ETHANOL (also on maps without categories): GOATMILK, GRAPEJUICE and SUNFLOWER_OIL are liquids, OILSEEDRADISH,
  CREAMEDSPINACH and WATERMELON are not. A fill type the game doesn't know is not a liquid, and without a fill type
  manager nothing is.
- **STOCK-015** A silo extension connected to several own silos is added into only one of them: the first in the
  placeable system's order, whatever order its station lists give.

## Storage buildings
- **STOCK-025** A production point, from any mod, is one STORAGE location instead of a PRODUCTION when every one
  of its productions (`productionPoint.productions[i]`) has the same goods as inputs and as outputs
  (`inputs[j].type`, `outputs[j].type`, at least one): it only changes a good's shape (bales and loose goods, wood
  and log pallets) or stores it, never turns one good into another, and every good in it can be put in and taken
  out. Examples: the Fed Mods Pack Bale Storages (`ballenlager.xml`, `ballenlager2.xml`, `ballenlager3.xml`), Wood
  Storages (`holzlager.xml`, `holzlagerXL.xml`) and diesel filling station (`Tanke.xml`), the Fed Produktions Pack
  central warehouses (`Zentrallager_*.xml`) and the FS25_LogisticsHub depots (`depot_food.xml`, `depot_goods.xml`).
- **STOCK-026** A STORAGE location holds every good in the production point's storage; one without a storage holds
  nothing. A production point without a production list, with a production that has no inputs, or with one whose
  outputs differ from its inputs stays a PRODUCTION.

## Bunker silos
- **STOCK-020** A bunker silo is one BUNKER SILO location holding its `fillLevel` of one good: the input fill type
  while it is being filled, the output fill type when it is closed, fermented or being drained (the good the game
  shows in the bunker's info).

## Productions
- **STOCK-030** A production point is one PRODUCTION location with only the goods it makes (`outputFillTypeIds`)
  and their amounts in its storage; its inputs are left out. When the output list is missing, every good in its
  storage counts; a production without a storage holds nothing.

## Feeding robots
- **STOCK-040** A placeable with a feeding robot (`spec_husbandryFeedingRobot.feedingRobot`) is one FEEDING ROBOT
  location with one row per bin (`unloadingSpots`), in bin order and empty bins included, each with its good, its
  fill level and its capacity (0 when missing). A robot that gives no rows is no location.
- **STOCK-041** A bin's good is the first of: its `fillTypes` (a list: the first entry; a set: the lowest fill type
  index), its `fillTypeIndex`, its `fillType`, or the entry of the robot's `fillTypeToUnloadingSpot` that points to
  the bin or to its number.
- **STOCK-042** A bin whose good can't be found is left out; the first such bin after the scripts load (each
  savegame) writes `[FarmInventory] feeding robot bin without a known fill type, fields: <name>=<type>, ...` to the
  log, later ones write nothing.
- **STOCK-043** With FS25_PigBarnWithRobot's spec (`spec_FS25_PigBarnWithRobot.pigFeedRobot.groups`) the rows come
  from its groups instead of the robot's bins: the good named by the group's `hopper.marker`, else the group's
  `foodFillType`, with the group's `fillLevel` and `capacity`; a group with neither is left out. A pig barn spec
  without a `groups` list is ignored and the robot's bins are used.
- **STOCK-044** A robot without a bin list, or a placeable without a robot, gives no rows and no error.

## Animal pens
- **STOCK-050** An animal pen with a storage (`spec_husbandry.storage`) is one ANIMALS location with every good in
  that storage (milk, manure, ...).

## Order, totals and keys
- **STOCK-060** Locations come in this order: dry silos, liquid silos, storage buildings, feeding robots, bunker silos, productions,
  animal pens; within each kind in the placeable system's order.
- **STOCK-061** The farm's total of a good is the sum over all its locations, hidden ones included.
- **STOCK-062** A good counts as in stock from 0.5 liters (`FarmInventory.MIN_LEVEL`; "half a liter" in the patch
  notes): smaller residues show as 0 l in the game.
- **STOCK-070** Every location has a key `<map id>|<placeable xml file>|<x>|<z>`, x and z being the placeable's
  root node position rounded to whole meters; 0 and 0 without a root node, and an empty map id without mission
  info. All locations of one placeable share its key.
