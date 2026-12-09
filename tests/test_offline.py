"""Offline tests of FS25_FarmInventory: loads the scripts named in modDesc.xml into Lua 5.1 (lupa) with a
stubbed game engine and fake GUI element trees, then exercises the mod. Every test gets a fresh Lua state.
Every check message starts with the IDs of the requirements it checks (docs/specs, e.g. "STOCK-011 wheat of silo and
extension"); `python ../.github/ci/spec_coverage.py --strict` lists the requirements no test names.
Usage: python tests/test_offline.py        (needs: pip install lupa)   exit code 0 = all passed"""
import os
import re
import sys
import xml.etree.ElementTree as ET

import lupa.lua51 as lua51

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# GIANTS Lua knows `continue`; same transformation as .github/ci/fs25_mod.py (line numbers stay)
CONTINUE_RE = re.compile(r"(?<![\w.:'\"])continue(?![\w])")

MOD_DESC = ET.parse(os.path.join(PROJ, "modDesc.xml")).getroot()
SCRIPTS = [e.get("filename") for e in MOD_DESC.iter("sourceFile")]
TEXTS = {e.get("name"): e.get("text")
         for e in ET.parse(os.path.join(PROJ, "translations", "l10n_en.xml")).getroot().iter("text")}

# ----------------------------------------------------------------------------------------------- engine stubs
STUBS = r'''
LOG = {}
function print(...)
    local parts = {}
    for i = 1, select("#", ...) do parts[#parts + 1] = tostring(select(i, ...)) end
    LOG[#LOG + 1] = table.concat(parts, "\t")
end
function logHas(s)
    for _, line in ipairs(LOG) do if line:find(s, 1, true) then return true end end
    return false
end
function eq(actual, expected, what)
    if actual ~= expected then
        error(string.format("%s: expected <%s>, got <%s>", what or "value", tostring(expected), tostring(actual)), 2)
    end
end
function ok(value, what) if not value then error(what or "expected a true value", 2) end end
CALLS = {}
function note(name) CALLS[name] = (CALLS[name] or 0) + 1 end
function calls(name) return CALLS[name] or 0 end

Utils = {
    appendedFunction = function(old, new) return function(...) if old ~= nil then old(...) end return new(...) end end,
    prependedFunction = function(old, new) return function(...) new(...) if old ~= nil then return old(...) end end end,
    overwrittenFunction = function(old, new) return function(self, ...) return new(self, old, ...) end end,
}
function table.removeElement(t, element)
    for i, v in ipairs(t) do if v == element then table.remove(t, i) return true end end
    return false
end
LISTENERS = {}
function addModEventListener(listener) table.insert(LISTENERS, listener) end
function fire(name, ...)
    for _, listener in ipairs(LISTENERS) do if listener[name] ~= nil then listener[name](listener, ...) end end
end

-- texts: an unknown key is an error, so a text the script asks for must be in l10n_en.xml
local function formatNumber(n)
    local s = string.format("%.0f", n)
    local k = 1
    while k > 0 do s, k = s:gsub("^(-?%d+)(%d%d%d)", "%1,%2") end
    return s
end
g_i18n = {
    getText = function(self, name) local v = TR[name] if v == nil then error("missing text " .. name) end return v end,
    formatNumber = function(self, n) return formatNumber(n) end,
    formatVolume = function(self, n) return formatNumber(n) .. " l" end,
}
InputAction = {MENU_BACK = "MENU_BACK", MENU_EXTRA_1 = "MENU_EXTRA_1", MENU_EXTRA_2 = "MENU_EXTRA_2",
    MENU_EXTRA_3 = "MENU_EXTRA_3", MENU_EXTRA_4 = "MENU_EXTRA_4"}
BunkerSilo = {STATE_FILL = 0, STATE_CLOSED = 1, STATE_FERMENTED = 2, STATE_DRAIN = 3}
function setTextBold() end
function getTextWidth(size, text) return size * #text end

-- fill types
FT = {}
g_fillTypeManager = {fillTypes = {}, categoryNameToFillTypes = {LIQUID = {}}}
for i, name in ipairs({"WHEAT", "BARLEY", "CANOLA", "MILK", "WATER", "SILAGE", "CHAFF", "FLOUR", "TMR", "HAY"}) do
    FT[name] = i
    g_fillTypeManager.fillTypes[i] = {index = i, name = name, title = name:sub(1, 1) .. name:sub(2):lower()}
end
g_fillTypeManager.categoryNameToFillTypes.LIQUID[FT.MILK] = true     -- WATER is only a liquid by its name
function g_fillTypeManager:getFillTypeByIndex(i) return self.fillTypes[i] end
function g_fillTypeManager:getFillTypeNameByIndex(i) return self.fillTypes[i] ~= nil and self.fillTypes[i].name or nil end
function g_fillTypeManager:getFillTypeIndexByName(name) return FT[name] end
function ft(name) return g_fillTypeManager.fillTypes[FT[name]] end

-- mission, placeables
g_currentMission = {missionInfo = {mapId = "MapUS"}, placeableSystem = {placeables = {}}, getFarmId = function() return 1 end}
POS = {}
function getWorldTranslation(node) return POS[node][1], 0, POS[node][2] end
function placeable(t)
    local node = #g_currentMission.placeableSystem.placeables + 100
    POS[node] = {t.x or 0, t.z or 0}
    local name = t.name
    t.rootNode, t.configFileName, t.farm = node, t.xml or (name .. ".xml"), t.farm or 1
    t.getOwnerFarmId = function(self) return self.farm end
    t.getName = function() return name end
    table.insert(g_currentMission.placeableSystem.placeables, t)
    return t
end
function storage(levels) return {fillLevels = levels} end

-- XMLFile kept in memory: XML_STORE[filename] = list of location keys
XML_STORE = {}
function getUserProfileAppPath() return "profile/" end
function createFolder(path) note("createFolder") end
XMLFile = {}
function XMLFile.loadIfExists(name, filename)
    local keys = XML_STORE[filename]
    if keys == nil then return nil end
    return {
        iterate = function(self, base, fn) for i = 1, #keys do fn(i, string.format("%s(%d)", base, i - 1)) end end,
        getString = function(self, key) return keys[tonumber(key:match("%((%d+)%)#key$")) + 1] end,
        delete = function() end,
    }
end
function XMLFile.create(name, filename, root)
    local keys = {}
    return {
        setString = function(self, key, value) keys[tonumber(key:match("%((%d+)%)#key$")) + 1] = value end,
        save = function() XML_STORE[filename] = keys note("xmlSave") end,
        delete = function() end,
    }
end
HIDDEN_XML = "profile/modSettings/FS25_FarmInventory_hidden.xml"

-- GUI elements: el{} is a plain element, txt() a text element (has setText)
local Element = {}
Element.__index = Element
function Element:setVisible(v) self.visible = v end
function Element:setSize(w, h) self.size = {w or self.size[1], h or self.size[2]} end
function Element:setTarget() end
function Element:getDescendantByName(name)
    for _, child in ipairs(self.elements) do
        if child.name == name then return child end
        local found = child:getDescendantByName(name)
        if found ~= nil then return found end
    end
    return nil
end
function Element:clone(parent)
    local copy = {}
    for k, v in pairs(self) do copy[k] = v end
    copy.size, copy.elements, copy.parent = {self.size[1], self.size[2]}, {}, parent
    setmetatable(copy, getmetatable(self))
    for _, child in ipairs(self.elements) do child:clone(copy) end
    if parent ~= nil then table.insert(parent.elements, copy) end
    return copy
end
function Element:delete()
    self.deleted = true
    if self.parent ~= nil then table.removeElement(self.parent.elements, self) end
end
function Element:invalidateLayout() note("invalidateLayout") end
function Element:updateAbsolutePosition() end
local TextElement = setmetatable({}, {__index = Element})
TextElement.__index = TextElement
function TextElement:setText(text) self.text = text end
function TextElement:getIconSize() return self.iconSize or 0 end
local function init(t, class)
    t.elements = t.elements or {}
    t.size = t.size or {0.1, 0.04}
    if t.visible == nil then t.visible = true end
    for _, child in ipairs(t.elements) do child.parent = t end
    return setmetatable(t, class)
end
function el(t) return init(t or {}, Element) end
function txt(text, t) t = t or {} t.text = text return init(t, TextElement) end

-- the game's frame class (the price list code is stripped from gameSource.zip, so this is only its shape)
function newFrameClass()
    local F = {SUB_CATEGORY = {PRICES = 1, VEHICLES = 2}}
    function F:onFrameOpen() note("game.onFrameOpen") end
    function F:onFrameClose() note("game.onFrameClose") end
    function F:update(dt) note("game.update") end
    function F:updateAcceptedFillTypes() note("game.updateAcceptedFillTypes") end
    function F:getNumberOfSections(list) note("game.getNumberOfSections") return #self.fillTypes end
    function F:getNumberOfItemsInSection(list, section) note("game.getNumberOfItemsInSection") return #self.fillTypes[section] end
    function F:getTitleForSectionHeader(list, section) note("game.getTitleForSectionHeader") return "GAME SECTION " .. section end
    function F:populateCellForItemInSection(list, section, index, cell) note("game.populateCell") return "gameResult" end
    return F
end
InGameMenuStatisticsFrame = newFrameClass()
LoadTrigger = {toggleLoading = function(trigger, ...)
    note("game.toggleLoading")
    trigger.shown, trigger.extra = trigger.source:getAllFillLevels(trigger.farmId)
    return "started", nil, 3
end}

function newList()
    return {selectedSectionIndex = 1, selectedIndex = 1,
        reloadData = function(self) note("reloadData") end,
        setSelectedItem = function(self, section, index) note("setSelectedItem") self.selectedSectionIndex, self.selectedIndex = section, index end}
end
-- a statistics frame instance as the mod sees it: tabs PRICES / VEHICLES, product list, button lists per sub-tab
function newFrame()
    local frame = setmetatable({}, {__index = InGameMenuStatisticsFrame})
    frame.playerFarm = {farmId = 1}
    frame.fillTypes = {{ft("WHEAT"), ft("BARLEY"), ft("CANOLA")},
        {ft("MILK"), ft("WATER"), ft("SILAGE"), ft("CHAFF"), ft("FLOUR"), ft("HAY")}}   -- TMR is not in the price list
    frame.productList, frame.priceList = newList(), newList()
    frame.subCategoryPaging = {state = 1, getState = function(self) return self.state end,
        setState = function(self, state) self.state = state end}
    local function tab(text)
        return txt(text, {textAutoWidth = true, textSize = 0.02, textBold = true, iconSize = 0.005, fitExtraWidth = 0.01,
            target = frame, elements = {el({name = "background"})}})
    end
    local pricesTab, vehiclesTab = tab("PRICES"), tab("VEHICLES")
    pricesTab.onClickCallback = function(target, element)
        note("game.pricesClick")
        target.subCategoryPaging:setState(1)
    end
    frame.subCategoryTabs = {pricesTab, vehiclesTab}
    frame.subCategoryBox = el({elements = {pricesTab, vehiclesTab}})
    frame.categoryHeaderText = txt("PRICES")
    frame.menuButtonInfo = {{{inputAction = InputAction.MENU_BACK}, {inputAction = InputAction.MENU_EXTRA_2, text = "STATIONS"}},
        {{inputAction = InputAction.MENU_BACK}}}
    frame.setMenuButtonInfoDirty = function() note("dirty") end
    for _, id in ipairs({"priceListSliderBox", "fluctuationsLayoutBg", "fluctuationsContainer"}) do frame[id] = el() end
    frame.priceList.visible = true
    frame.priceList.setVisible = function(self, v) self.visible = v end
    frame.noFluctuationsText = txt("No price changes", {visible = false})
    frame.noSellpointsText = txt("No selling stations", {visible = false})
    return frame
end

-- A farm with one of everything; the list order the mod must produce is:
-- Farm Silo, Milk Tank (liquid), Cow Barn (feeding robot), Bunker, Mill, Cow Barn (animals)
function standardFarm()
    placeable({name = "Cow Barn", x = 50, z = 60,
        spec_husbandry = {storage = storage({[FT.MILK] = 80})},
        spec_husbandryFeedingRobot = {feedingRobot = {
            unloadingSpots = {{fillTypes = {[FT.HAY] = true}, fillLevel = 10, capacity = 100},
                {fillType = FT.SILAGE, fillLevel = 0, capacity = 200},
                {fillLevel = 107103, capacity = 120000}},
            fillTypeToUnloadingSpot = {[FT.TMR] = 3}}}})
    placeable({name = "Mill", spec_productionPoint = {productionPoint = {
        storage = storage({[FT.WHEAT] = 200, [FT.FLOUR] = 50}), outputFillTypeIds = {[FT.FLOUR] = true}}}})
    placeable({name = "Bunker", spec_bunkerSilo = {bunkerSilo = {state = BunkerSilo.STATE_FERMENTED,
        inputFillType = FT.CHAFF, outputFillType = FT.SILAGE, fillLevel = 3000}}})
    placeable({name = "Milk Tank", spec_silo = {storages = {storage({[FT.MILK] = 500})}}})
    placeable({name = "Farm Silo", x = 10.4, z = -20.6, xml = "silo.xml",
        spec_silo = {storages = {storage({[FT.WHEAT] = 600, [FT.BARLEY] = 0.4, [FT.CANOLA] = 0}), storage({[FT.WHEAT] = 400})}}})
    placeable({name = "Neighbor Silo", farm = 2, spec_silo = {storages = {storage({[FT.WHEAT] = 9999})}}})
end
SILO_KEY = "MapUS|silo.xml|10|-21"
function names(locations)
    local out = {}
    for _, location in ipairs(locations) do out[#out + 1] = location.kind .. ":" .. location.name end
    return table.concat(out, ", ")
end
-- the fill types of every list section, e.g. "WHEAT / MILK / HAY,SILAGE,TMR"
function sections(frame)
    local out = {}
    for _, entries in ipairs(frame.fillTypes) do
        local row = {}
        for _, entry in ipairs(entries) do row[#row + 1] = entry.name end
        out[#out + 1] = table.concat(row, ",")
    end
    return table.concat(out, " / ")
end
-- opens the menu on a new frame and clicks the INVENTORY tab
function openInventory()
    fire("loadMap", "map")
    local frame = newFrame()
    frame:onFrameOpen()
    frame.sptTab.onClickCallback()
    return frame
end
'''


def new_lua(pre="", scripts=None):
    """A fresh Lua 5.1 state with the stubs, `pre` run before the mod's scripts, then the scripts."""
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.globals().TR = lua.table_from(TEXTS)
    run(lua, STUBS, "=stubs")
    if pre:
        run(lua, pre, "=pre")
    for rel in (SCRIPTS if scripts is None else scripts):
        run(lua, read_script(rel), "@" + rel)
    return lua


def read_script(rel):
    src = open(os.path.join(PROJ, rel), encoding="utf-8").read()
    return CONTINUE_RE.sub("do end", src)


def run(lua, code, chunk="=test"):
    result = lua.globals().loadstring(code, chunk)
    if isinstance(result, tuple):      # nil, message
        raise SyntaxError(result[1])
    return result()


TESTS = []


def test(func):
    TESTS.append(func)
    return func


# ----------------------------------------------------------------------------------------------- loading, hooks
@test
def scripts_load_and_hooks_register():
    assert SCRIPTS == ["scripts/FarmInventory.lua", "scripts/SiloLoadFilter.lua"], "MOD-002 script order: %s" % SCRIPTS
    lua = new_lua(pre="GAME = {}; for k, v in pairs(InGameMenuStatisticsFrame) do GAME[k] = v end; GAME_TOGGLE = LoadTrigger.toggleLoading")
    run(lua, r'''
    eq(#LISTENERS, 2, "MOD-002 mod event listeners")
    ok(LISTENERS[1] == FarmInventory and LISTENERS[2] == SiloLoadFilter, "MOD-002 listeners are the two mod tables")
    ok(type(FarmInventory.loadMap) == "function" and type(FarmInventory.deleteMap) == "function" and FarmInventory.update == nil,
        "MOD-002 FarmInventory listens to loadMap and deleteMap")
    ok(type(SiloLoadFilter.loadMap) == "function" and type(SiloLoadFilter.update) == "function"
        and type(SiloLoadFilter.deleteMap) == "function", "MOD-002 SiloLoadFilter listens to loadMap, update and deleteMap")
    ok(logHas("[SiloLoadFilter] LoadTrigger.toggleLoading hooked, empty fill types hidden"), "MOD-023 log line of the hooked filter")
    ok(InGameMenuStatisticsFrame.sptHooksInstalled and LoadTrigger.sltHooksInstalled, "TAB-030 hook flags")
    for _, name in ipairs({"onFrameOpen", "onFrameClose", "update", "updateAcceptedFillTypes", "getNumberOfSections",
        "getNumberOfItemsInSection", "getTitleForSectionHeader", "populateCellForItemInSection"}) do
        ok(InGameMenuStatisticsFrame[name] ~= GAME[name], "TAB-030 " .. name .. " was not wrapped")
    end
    ok(LoadTrigger.toggleLoading ~= GAME_TOGGLE, "LOAD-012 LoadTrigger.toggleLoading was not wrapped")
    ''')
    # a second load (next savegame in the same game session) must not stack the hooks again
    run(lua, "WRAPPED = InGameMenuStatisticsFrame.onFrameOpen; WRAPPED_TOGGLE = LoadTrigger.toggleLoading")
    for rel in SCRIPTS:
        run(lua, read_script(rel), "@" + rel)
    run(lua, r'''
    ok(InGameMenuStatisticsFrame.onFrameOpen == WRAPPED and LoadTrigger.toggleLoading == WRAPPED_TOGGLE, "MOD-024 hooks were stacked")
    ''')


@test
def unshipped_diag_script_compiles():
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    result = lua.globals().loadstring(read_script("scripts/SiloPricesDiag.lua"), "@scripts/SiloPricesDiag.lua")
    assert not isinstance(result, tuple), "MOD-005 SiloPricesDiag.lua does not compile: %s" % (result,)


@test
def missing_game_classes_disable_the_mod_without_error():
    lua = new_lua(pre="InGameMenuStatisticsFrame = nil; LoadTrigger = nil")
    run(lua, r'''
    eq(#LISTENERS, 0, "MOD-020 MOD-023 listeners without the game classes")
    ok(logHas("[FarmInventory] InGameMenuStatisticsFrame not available, tab disabled"), "MOD-020 no log line for the missing frame class")
    ok(logHas("[SiloLoadFilter] LoadTrigger.toggleLoading not available, filter disabled"), "MOD-023 no log line for the missing LoadTrigger")
    -- the data side still works
    standardFarm()
    eq(#FarmInventory.getOwnLocations(1), 6, "MOD-020 the stock functions still work")
    g_currentMission.placeableSystem = nil
    eq(#FarmInventory.getOwnLocations(1), 0, "STOCK-001 locations without a placeable system")
    ''')
    lua = new_lua(pre="LoadTrigger = {}")       # class there, function gone
    run(lua, 'eq(#LISTENERS, 1, "MOD-023 listeners"); eq(LoadTrigger.toggleLoading, nil, "MOD-023 toggleLoading"); ok(logHas("[SiloLoadFilter] LoadTrigger.toggleLoading not available, filter disabled"), "MOD-023 log line")')


@test
def missing_prices_sub_tab_disables_the_tab_without_error():
    # the class is there but its sub-tab table, or PRICES in it, is gone after a patch
    for pre in ("InGameMenuStatisticsFrame.SUB_CATEGORY = nil", "InGameMenuStatisticsFrame.SUB_CATEGORY = {VEHICLES = 2}"):
        lua = new_lua(pre="GAME_OPEN = InGameMenuStatisticsFrame.onFrameOpen; " + pre)
        run(lua, r'''
        ok(logHas("[FarmInventory] InGameMenuStatisticsFrame.SUB_CATEGORY.PRICES not available, tab disabled"), "MOD-021 no log line for the missing sub-tab")
        ok(#LISTENERS == 1 and LISTENERS[1] == SiloLoadFilter, "MOD-021 only the load filter listens")
        ok(InGameMenuStatisticsFrame.onFrameOpen == GAME_OPEN and not InGameMenuStatisticsFrame.sptHooksInstalled, "MOD-021 frame hooked anyway")
        standardFarm()
        eq(#FarmInventory.getOwnLocations(1), 6, "locations")
        ''')


@test
def missing_list_function_is_logged_and_the_rest_still_hooks():
    lua = new_lua(pre="InGameMenuStatisticsFrame.populateCellForItemInSection = nil; InGameMenuStatisticsFrame.onFrameOpen = nil")
    run(lua, r'''
    ok(logHas("[FarmInventory] InGameMenuStatisticsFrame.populateCellForItemInSection not found, PRODUCTIONS section may not show"), "MOD-022 missing function not logged")
    eq(InGameMenuStatisticsFrame.populateCellForItemInSection, nil, "MOD-022 populateCellForItemInSection")
    standardFarm()
    local frame = openInventory()        -- onFrameOpen did not exist in the "game": the appended hook still runs
    ok(frame.sptTab ~= nil and frame.sptActive, "MOD-022 tab not set up")
    eq(frame:getNumberOfSections(frame.productList), 6, "MOD-022 sections")
    ''')


@test
def hooks_only_act_between_loadMap_and_deleteMap():
    lua = new_lua()
    run(lua, r'''
    standardFarm()
    local frame = newFrame()
    frame:onFrameOpen(); frame:update(16); frame:updateAcceptedFillTypes(); frame:onFrameClose()
    eq(frame.sptTab, nil, "TAB-030 tab before loadMap")
    eq(frame:getNumberOfSections(frame.productList), 2, "TAB-030 sections before loadMap")
    eq(calls("game.onFrameOpen") + calls("game.update") + calls("game.updateAcceptedFillTypes") + calls("game.onFrameClose"), 4, "TAB-030 game functions run")

    fire("loadMap", "map")
    ok(InGameMenuStatisticsFrame.sptHandler == FarmInventory and LoadTrigger.sltHandler == SiloLoadFilter, "TAB-030 LOAD-012 handlers after loadMap")
    eq(FarmInventory.texts.label, "INVENTORY", "MOD-010 tab label")
    eq(FarmInventory.texts.kinds.feedingRobot, "FEEDING ROBOT", "MOD-010 kind text")
    frame:onFrameOpen()
    ok(frame.sptTab ~= nil, "TAB-001 no tab after loadMap")

    g_inGameMenu = {pageStatistics = frame}
    fire("deleteMap")
    ok(InGameMenuStatisticsFrame.sptHandler == nil and LoadTrigger.sltHandler == nil, "TAB-030 LOAD-012 handlers after deleteMap")
    eq(frame.sptTab, nil, "TAB-032 tab after deleteMap")
    frame:onFrameOpen()
    eq(frame.sptTab, nil, "TAB-030 tab set up by a stale hook")
    eq(frame:getTitleForSectionHeader(frame.productList, 1), "GAME SECTION 1", "TAB-030 title after deleteMap")
    ''')


# ----------------------------------------------------------------------------------------------- stored goods
@test
def is_liquid_by_category_then_by_name():
    run(new_lua(), r'''
    ok(FarmInventory.isLiquid(FT.MILK), "STOCK-014 MILK is in the LIQUID category")
    ok(FarmInventory.isLiquid(FT.WATER), "STOCK-014 WATER is a liquid by name")
    ok(not FarmInventory.isLiquid(FT.WHEAT), "STOCK-014 WHEAT is not a liquid")
    ok(not FarmInventory.isLiquid(999), "STOCK-014 an unknown fill type is not a liquid")
    g_fillTypeManager.categoryNameToFillTypes = nil       -- map without categories
    ok(FarmInventory.isLiquid(FT.MILK) and not FarmInventory.isLiquid(FT.HAY), "STOCK-014 name fallback without categories")
    ''')


@test
def locations_come_in_list_order_with_summed_levels():
    run(new_lua(), r'''
    standardFarm()
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "silo:Farm Silo, silo:Milk Tank, feedingRobot:Cow Barn, bunkerSilo:Bunker, production:Mill, animals:Cow Barn", "STOCK-060 STOCK-003 STOCK-013 order")
    local silo = locations[1]
    eq(silo.levels[FT.WHEAT], 1000, "STOCK-010 STOCK-005 wheat over two storages")
    eq(silo.levels[FT.BARLEY], 0.4, "STOCK-005 barley residue")
    eq(silo.levels[FT.CANOLA], nil, "STOCK-005 an empty fill type")
    eq(silo.key, SILO_KEY, "STOCK-070 location key (map, xml, rounded x and z)")
    eq(names(FarmInventory.getOwnLocations(2)), "silo:Neighbor Silo", "STOCK-001 the other farm")
    eq(#FarmInventory.getOwnLocations(nil), 0, "STOCK-001 no farm id")
    -- a placeable without a node still gets a key
    eq(FarmInventory.getPlaceableKey({configFileName = "a.xml"}), "MapUS|a.xml|0|0", "STOCK-070 key without a root node")
    ''')


@test
def bunker_silo_fill_type_follows_its_state():
    run(new_lua(), r'''
    local bunker = {inputFillType = FT.CHAFF, outputFillType = FT.SILAGE, fillLevel = 3000}
    placeable({name = "Bunker", spec_bunkerSilo = {bunkerSilo = bunker}})
    for state, expected in pairs({[BunkerSilo.STATE_FILL] = FT.CHAFF, [BunkerSilo.STATE_CLOSED] = FT.SILAGE,
        [BunkerSilo.STATE_FERMENTED] = FT.SILAGE, [BunkerSilo.STATE_DRAIN] = FT.SILAGE}) do
        bunker.state = state
        local levels = FarmInventory.getOwnLocations(1)[1].levels
        eq(levels[expected], 3000, "STOCK-020 level in state " .. state)
        eq(next(levels, next(levels)), nil, "STOCK-020 only one fill type in state " .. state)
    end
    ''')


@test
def production_lists_only_its_outputs():
    run(new_lua(), r'''
    local point = {storage = storage({[FT.WHEAT] = 200, [FT.FLOUR] = 50}), outputFillTypeIds = {[FT.FLOUR] = true}}
    placeable({name = "Mill", spec_productionPoint = {productionPoint = point}})
    local levels = FarmInventory.getOwnLocations(1)[1].levels
    eq(levels[FT.FLOUR], 50, "STOCK-030 output"); eq(levels[FT.WHEAT], nil, "STOCK-030 input")
    point.outputFillTypeIds = nil        -- field gone after a game patch: everything shows
    levels = FarmInventory.getOwnLocations(1)[1].levels
    eq(levels[FT.FLOUR], 50, "STOCK-030 output without the list"); eq(levels[FT.WHEAT], 200, "STOCK-030 input without the list")
    ''')


@test
def storage_building_is_a_production_that_only_passes_goods_through():
    run(new_lua(), r'''
    local function line(fillTypes, outTypes)
        local inputs, outputs = {}, {}
        for _, t in ipairs(fillTypes) do inputs[#inputs + 1] = {type = t, amount = 50000} end
        for _, t in ipairs(outTypes or fillTypes) do outputs[#outputs + 1] = {type = t, amount = 50000} end
        return {inputs = inputs, outputs = outputs}
    end
    -- Bale Storage: straw in -> straw out, hay in -> hay out, wheat (two lines of it) -> wheat
    local bale = {storage = storage({[FT.HAY] = 286744, [FT.WHEAT] = 10, [FT.SILAGE] = 0}),
        outputFillTypeIds = {[FT.HAY] = true}, productions = {line({FT.HAY}), line({FT.WHEAT, FT.WHEAT}, {FT.WHEAT})}}
    placeable({name = "Bale Storage", xml = "mods/FS25_Fed_Mods_Pack/ballenlager2.xml", spec_productionPoint = {productionPoint = bale}})
    placeable({name = "Mill", spec_productionPoint = {productionPoint = {storage = storage({[FT.FLOUR] = 5}),
        outputFillTypeIds = {[FT.FLOUR] = true}, productions = {line({FT.WHEAT}, {FT.FLOUR})}}}})
    placeable({name = "Hub", xml = "mods/FS25_LogisticsHub/placeables/depot_food.xml", spec_productionPoint = {productionPoint = {
        storage = storage({[FT.FLOUR] = 7}), productions = {line({FT.FLOUR})}}}})
    placeable({name = "Liquid Tank", spec_silo = {storages = {storage({[FT.MILK] = 9})}}})
    placeable({name = "Farm Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 9})}}})
    placeable({name = "Barn", spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{fillType = FT.HAY, fillLevel = 1, capacity = 2}}}}})
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "silo:Farm Silo, silo:Liquid Tank, storage:Bale Storage, storage:Hub, feedingRobot:Barn, production:Mill",
        "STOCK-025 STOCK-060 storage buildings of any mod right after the silos, before the feeding robots")
    eq(locations[3].levels[FT.HAY], 286744, "STOCK-026 output good"); eq(locations[3].levels[FT.WHEAT], 10, "STOCK-026 every good in it")
    eq(locations[3].levels[FT.SILAGE], nil, "STOCK-026 STOCK-005 an empty good")
    -- not a storage: a line that makes something else, a line without inputs, an extra output, no production list
    for _, lines in ipairs({{line({FT.HAY}), line({FT.WHEAT}, {FT.FLOUR})}, {line({}, {FT.HAY})},
        {line({FT.HAY}, {FT.HAY, FT.WHEAT})}, {}}) do
        bale.productions = lines
        eq(names(FarmInventory.getOwnLocations(1)), "silo:Farm Silo, silo:Liquid Tank, storage:Hub, feedingRobot:Barn, production:Bale Storage, production:Mill",
            "STOCK-026 a production that changes goods stays a production (" .. #lines .. " lines)")
    end
    bale.productions = nil
    ok(not FarmInventory.isStorageBuilding(bale), "STOCK-026 no production list")
    bale.productions = {line({FT.HAY})}
    bale.storage = nil
    eq(FarmInventory.getOwnLocations(1)[3].kind, "storage", "STOCK-026 storage without a storage")
    eq(next(FarmInventory.getOwnLocations(1)[3].levels), nil, "STOCK-026 a storage building without a storage holds nothing")
    ''')


@test
def storage_section_lists_goods_no_station_buys_without_prices():
    run(new_lua(), r'''
    -- TMR is not in the price list; 77 is unknown to the fill type manager; BARLEY is a residue
    local inOut = {}
    for _, t in ipairs({FT.TMR, FT.HAY, FT.WHEAT, FT.BARLEY}) do inOut[#inOut + 1] = {inputs = {{type = t}}, outputs = {{type = t}}} end
    g_fillTypeManager.fillTypes[FT.TMR].title = "Aaa feed"      -- sorts first among the unpriced goods by its title
    g_fillTypeManager.fillTypes[11] = {index = 11, name = "STRAW", title = "Straw"}
    placeable({name = "Bale Storage", spec_productionPoint = {productionPoint = {productions = inOut,
        storage = storage({[11] = 649113, [FT.TMR] = 5, [FT.HAY] = 571840, [FT.WHEAT] = 3, [FT.BARLEY] = 0.4, [77] = 9})}}})
    placeable({name = "Mill", spec_productionPoint = {productionPoint = {storage = storage({[FT.TMR] = 5, [FT.FLOUR] = 2})}}})
    local frame = openInventory()
    local list = frame.productList
    eq(sections(frame), "WHEAT,HAY,TMR,STRAW / FLOUR", "LIST-007 LIST-002 priced goods in list order, then unpriced ones by title; only storages")
    eq(frame:getTitleForSectionHeader(list, 1), "STORAGE  |  Bale Storage", "LIST-010 storage title")
    eq(frame:getNumberOfItemsInSection(list, 1), 4, "LIST-007 rows served")
    local function cellFor(index)
        local cell = el({elements = {txt(frame.fillTypes[1][index].title), txt("-"), txt("450"), el({elements = {txt("+3 %")}})}})
        frame:populateCellForItemInSection(list, 1, index, cell)
        return cell
    end
    local cell = cellFor(2)          -- hay: has a buyer, keeps its prices
    eq(cell.elements[2].text, "571,840 l", "LIST-020 amount"); eq(cell.elements[3].text, "450", "LIST-024 priced row keeps its price")
    cell = cellFor(4)                -- straw: nobody buys it
    eq(cell.elements[1].text, "Straw", "LIST-024 name"); eq(cell.elements[2].text, "649,113 l", "LIST-024 amount")
    eq(cell.elements[3].text, "", "LIST-024 price cleared"); eq(cell.elements[4].elements[1].text, "", "LIST-024 nested price text cleared")
    cell = cellFor(3)
    eq(cell.elements[2].text, "5 l", "LIST-024 amount of the first unpriced good")
    ''')


@test
def silo_extension_counts_toward_its_silo():
    run(new_lua(), r'''
    local load, unload = {}, {}
    placeable({name = "Extension A", spec_siloExtension = {storage = {fillLevels = {[FT.WHEAT] = 50, [FT.CANOLA] = 7},
        loadingStations = {[load] = load}, unloadingStations = {[unload] = unload}}}})
    placeable({name = "Farm Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 100})}, loadingStation = load, unloadingStation = unload}})
    placeable({name = "Lonely Extension", spec_siloExtension = {storage = {fillLevels = {[FT.BARLEY] = 5}}}})
    placeable({name = "Water Extension", spec_siloExtension = {storage = {fillLevels = {[FT.WATER] = 30}, loadingStations = {[{}] = true}}}})
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "silo:Farm Silo, silo:Lonely Extension, silo:Water Extension", "STOCK-011 STOCK-012 STOCK-013 locations (liquid one last)")
    eq(locations[1].levels[FT.WHEAT], 150, "STOCK-011 wheat of silo and extension")
    eq(locations[1].levels[FT.CANOLA], 7, "STOCK-011 canola only in the extension")
    eq(locations[2].levels[FT.BARLEY], 5, "STOCK-012 unconnected extension")
    ''')


@test
def silo_with_only_one_station_still_takes_its_extension():
    run(new_lua(), r'''
    local unload, load = {}, {}
    placeable({name = "Unload Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 100})}, unloadingStation = unload}})
    placeable({name = "Extension A", spec_siloExtension = {storage = {fillLevels = {[FT.WHEAT] = 50}, unloadingStations = {[unload] = unload}}}})
    placeable({name = "Load Silo", spec_silo = {storages = {storage({[FT.BARLEY] = 10})}, loadingStation = load}})
    placeable({name = "Extension B", spec_siloExtension = {storage = {fillLevels = {[FT.BARLEY] = 5}, loadingStations = {[load] = load}}}})
    placeable({name = "Bare Silo", spec_silo = {storages = {storage({[FT.CANOLA] = 1})}}})      -- no station at all
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "silo:Unload Silo, silo:Load Silo, silo:Bare Silo", "STOCK-011 locations")
    eq(locations[1].levels[FT.WHEAT], 150, "STOCK-011 wheat of the silo without a loading station and its extension")
    eq(locations[2].levels[FT.BARLEY], 15, "STOCK-011 barley of the silo without an unloading station and its extension")
    ''')


@test
def silo_extension_on_several_silos_counts_toward_the_first():
    run(new_lua(), r'''
    -- the extension's loading list (searched first) names the second silo, its unloading list the first
    local loadA, unloadB = {}, {}
    placeable({name = "Silo A", spec_silo = {storages = {storage({[FT.WHEAT] = 100})}, unloadingStation = {}, loadingStation = loadA}})
    placeable({name = "Silo B", spec_silo = {storages = {storage({[FT.WHEAT] = 10})}, unloadingStation = unloadB}})
    placeable({name = "Extension", spec_siloExtension = {storage = {fillLevels = {[FT.WHEAT] = 50},
        loadingStations = {[unloadB] = unloadB}, unloadingStations = {[loadA] = loadA}}}})
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "silo:Silo A, silo:Silo B", "STOCK-015 locations")
    eq(locations[1].levels[FT.WHEAT], 150, "STOCK-015 the extension counts toward the first silo")
    eq(locations[2].levels[FT.WHEAT], 10, "STOCK-015 the second silo keeps only its own wheat")

    -- many silos in one station list: still the first placed one, whatever order pairs() gives
    g_currentMission.placeableSystem.placeables = {}
    local stations = {}
    for i = 1, 20 do
        local station = {}
        stations[station] = station
        placeable({name = "Silo " .. i, spec_silo = {storages = {storage({[FT.BARLEY] = 1})}, loadingStation = station}})
    end
    placeable({name = "Big Extension", spec_siloExtension = {storage = {fillLevels = {[FT.BARLEY] = 9}, loadingStations = stations}}})
    locations = FarmInventory.getOwnLocations(1)
    eq(#locations, 20, "STOCK-015 no location of its own")
    eq(locations[1].levels[FT.BARLEY], 10, "STOCK-015 the first of 20 connected silos takes the extension")
    for i = 2, 20 do eq(locations[i].levels[FT.BARLEY], 1, "STOCK-015 silo " .. i .. " keeps only its own barley") end
    ''')


@test
def feeding_robot_rows_from_every_known_field_layout():
    run(new_lua(), r'''
    local robot = {unloadingSpots = {
        {fillTypes = {FT.CHAFF, FT.CANOLA}, fillLevel = 1, capacity = 10},         -- list: first one
        {fillTypes = {[FT.HAY] = true, [FT.SILAGE] = true}, fillLevel = 2},        -- set: lowest index
        {fillTypeIndex = FT.WATER, capacity = 30},
        {fillType = FT.MILK, fillLevel = 4, capacity = 40},
        {someNewField = true, fillLevel = 5, capacity = 50},                       -- unknown layout
        {fillLevel = 6, capacity = 60},                                            -- found through the robot's map
        {anotherNewField = 1}}}
    robot.fillTypeToUnloadingSpot = {[FT.TMR] = robot.unloadingSpots[6]}
    local rows = FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = robot}})
    local out = {}
    for _, row in ipairs(rows) do out[#out + 1] = string.format("%d:%d/%d", row.fillTypeIndex, row.level, row.capacity) end
    eq(table.concat(out, " "), string.format("%d:1/10 %d:2/0 %d:0/30 %d:4/40 %d:6/60", FT.CHAFF, FT.SILAGE, FT.WATER, FT.MILK, FT.TMR), "STOCK-040 STOCK-041 STOCK-042 rows")
    local dumps = 0
    for _, line in ipairs(LOG) do if line:find("feeding robot bin without a known fill type", 1, true) then dumps = dumps + 1 end end
    eq(dumps, 1, "STOCK-042 unknown bins are logged once")
    ok(logHas("[FarmInventory] feeding robot bin without a known fill type, fields: "), "STOCK-042 log line")
    ok(logHas("someNewField=boolean"), "STOCK-042 the unknown bin's fields are in the log")

    -- FS25_PigBarnWithRobot keeps its hoppers in its own spec, which wins over the robot's bins
    rows = FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = robot},
        ["spec_FS25_PigBarnWithRobot.pigFeedRobot"] = {groups = {{hopper = {marker = "HAY"}, fillLevel = 5, capacity = 50}, {foodFillType = FT.TMR}, {}}}})
    eq(#rows, 2, "STOCK-043 pig barn rows")
    eq(rows[1].fillTypeIndex, FT.HAY, "STOCK-043 hopper marker"); eq(rows[1].level, 5, "STOCK-043 hopper level"); eq(rows[1].capacity, 50, "STOCK-043 hopper capacity"); eq(rows[2].fillTypeIndex, FT.TMR, "STOCK-043 food fill type")
    -- no robot, or a robot without bins (field renamed by a patch): no rows, no error
    eq(#FarmInventory.getFeedingRobotRows({}), 0, "STOCK-044 no robot")
    eq(#FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = {}}}), 0, "STOCK-044 robot without unloadingSpots")
    ''')


@test
def own_fill_levels_total_over_all_locations():
    run(new_lua(), r'''
    standardFarm()
    local levels = FarmInventory.getOwnFillLevels(1)
    eq(levels[FT.WHEAT], 1000, "STOCK-061 wheat (the mill's input is not counted)")
    eq(levels[FT.MILK], 580, "STOCK-061 milk in tank and barn")
    eq(levels[FT.SILAGE], 3000, "STOCK-061 silage"); eq(levels[FT.FLOUR], 50, "STOCK-061 flour")
    eq(levels[FT.HAY], 10, "STOCK-061 hay in the robot"); eq(levels[FT.TMR], 107103, "STOCK-061 tmr in the robot")
    eq(levels[FT.CHAFF], nil, "STOCK-061 chaff"); eq(levels[FT.CANOLA], nil, "STOCK-061 canola")
    ''')


# ----------------------------------------------------------------------------------------------- filtered list
@test
def filter_builds_one_section_per_location():
    run(new_lua(), r'''
    standardFarm()
    local frame = newFrame()
    local full = frame.fillTypes
    eq(FarmInventory.applyFilter(frame), 8, "LIST-001 LIST-004 rows")
    -- barley (0.4 l) is under MIN_LEVEL; the robot lists every bin, TMR from the fill type manager
    eq(sections(frame), "WHEAT / MILK / HAY,SILAGE,TMR / SILAGE / FLOUR / MILK", "LIST-001 LIST-002 LIST-004 sections")
    eq(names(frame.sptLocations), "silo:Farm Silo, silo:Milk Tank, feedingRobot:Cow Barn, bunkerSilo:Bunker, production:Mill, animals:Cow Barn", "LIST-001 locations")
    ok(frame.fillTypes[2][1] == full[2][1], "LIST-002 rows are the game's own entries")
    ok(frame.sptFullFillTypes == full, "LIST-006 full list kept")
    eq(FarmInventory.applyFilter(frame), 8, "LIST-006 rows when applied twice")
    ok(frame.sptFullFillTypes == full, "LIST-006 full list kept when applied twice")

    -- goods keep the game's order; every entry shape the game might use is understood
    g_currentMission.placeableSystem.placeables = {}
    placeable({name = "Silo", spec_silo = {storages = {storage({[FT.HAY] = 1, [FT.WHEAT] = 0.5, [FT.CANOLA] = 2, [FT.MILK] = 3, [FT.FLOUR] = 4})}}})
    frame = newFrame()
    local shapes = {FT.MILK, {fillTypeIndex = FT.CANOLA}, {fillType = FT.WHEAT}, {fillType = {index = FT.HAY}}, {index = FT.BARLEY}, "junk", {}}
    frame.fillTypes = {shapes, {ft("FLOUR")}}
    eq(FarmInventory.applyFilter(frame), 5, "LIST-003 rows of mixed shapes")
    eq(#frame.fillTypes, 1, "LIST-002 sections")
    for i = 1, 4 do ok(frame.fillTypes[1][i] == shapes[i], "LIST-002 LIST-003 row " .. i .. " out of the game's order") end
    ok(frame.fillTypes[1][5] == ft("FLOUR"), "LIST-002 row from the game's second section")

    frame = newFrame(); frame.fillTypes = nil
    eq(FarmInventory.applyFilter(frame), 0, "LIST-005 no list data")
    ok(frame.fillTypes == nil and frame.sptFilteredFillTypes == nil and frame.sptFullFillTypes == nil, "LIST-005 nothing swapped")
    ''')


@test
def hidden_locations_are_left_out_saved_and_loaded():
    run(new_lua(), r'''
    standardFarm()
    fire("loadMap", "map")
    eq(next(FarmInventory.hidden), nil, "HIDE-021 hidden list without a file")
    local barnKey = FarmInventory.getOwnLocations(1)[3].key
    FarmInventory.hidden[SILO_KEY] = true
    FarmInventory.hidden[barnKey] = true       -- hides the robot and the animals of the barn
    local frame = newFrame()
    eq(FarmInventory.applyFilter(frame), 3, "HIDE-002 HIDE-003 rows with hidden locations")
    eq(sections(frame), "MILK / SILAGE / FLOUR", "HIDE-002 HIDE-003 sections")
    eq(frame.sptHiddenCount, 3, "HIDE-002 hidden count")
    frame.sptShowHidden = true
    eq(FarmInventory.applyFilter(frame), 8, "HIDE-003 rows with SHOW HIDDEN")

    FarmInventory.saveHidden()
    eq(table.concat(XML_STORE[HIDDEN_XML], ";"), barnKey .. ";" .. SILO_KEY, "HIDE-020 saved keys, sorted")
    FarmInventory.hidden = nil
    FarmInventory.loadHidden()
    ok(FarmInventory.hidden[SILO_KEY] and FarmInventory.hidden[barnKey], "HIDE-021 keys not read back")
    ok(FarmInventory.isHidden({key = SILO_KEY}) and not FarmInventory.isHidden({key = "x"}) and not FarmInventory.isHidden({}), "HIDE-002 isHidden")
    ''')


@test
def list_data_source_serves_the_filtered_list_only_for_the_product_list():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    local list = frame.productList
    FarmInventory.hidden[SILO_KEY] = true; frame.sptShowHidden = true
    eq(frame:getNumberOfSections(list), 6, "LIST-030 sections")
    eq(frame:getNumberOfItemsInSection(list, 3), 3, "LIST-030 LIST-004 robot bins")
    eq(frame:getNumberOfItemsInSection(list, 7), 0, "LIST-031 items of a section that isn't there")
    eq(frame:getTitleForSectionHeader(list, 1), "SILO  |  Farm Silo  (HIDDEN)", "LIST-010 HIDE-003 hidden silo title")
    eq(frame:getTitleForSectionHeader(list, 3), "FEEDING ROBOT  |  Cow Barn", "LIST-010 robot title")
    eq(frame:getTitleForSectionHeader(list, 4), "BUNKER SILO  |  Bunker", "LIST-010 bunker title")
    eq(frame:getTitleForSectionHeader(list, 5), "PRODUCTION  |  Mill", "LIST-010 production title")
    eq(frame:getTitleForSectionHeader(list, 6), "ANIMALS  |  Cow Barn", "LIST-010 animals title")
    eq(calls("game.getNumberOfSections") + calls("game.getNumberOfItemsInSection") + calls("game.getTitleForSectionHeader"), 0, "LIST-030 game functions used")

    -- another list (the stations' price list) and station mode go to the game
    eq(frame:getTitleForSectionHeader(frame.priceList, 1), "GAME SECTION 1", "LIST-030 other list")
    frame.sellingStationMode = true
    eq(frame:getTitleForSectionHeader(list, 1), "GAME SECTION 1", "LIST-030 station mode")
    frame.sellingStationMode = false
    -- so does a list the game rebuilt behind the mod's back
    table.insert(frame.fillTypes[1], ft("HAY"))
    eq(frame:getTitleForSectionHeader(list, 1), "GAME SECTION 1", "LIST-030 list changed by the game")
    eq(frame:getNumberOfItemsInSection(list, 1), 2, "LIST-030 items from the game")

    -- an entry replaced in place (same number of rows) and a section added are changes too
    frame = openInventory()
    list = frame.productList
    local entries = frame.fillTypes[1]
    entries[1] = ft("BARLEY")
    eq(#entries, 1, "LIST-030 the section keeps its number of rows")
    eq(frame:getTitleForSectionHeader(list, 1), "GAME SECTION 1", "LIST-030 an entry replaced in place: the game's list")
    frame = openInventory()
    list = frame.productList
    table.insert(frame.fillTypes, {ft("HAY")})
    eq(frame:getTitleForSectionHeader(list, 1), "GAME SECTION 1", "LIST-030 a section added: the game's list")
    ''')


# ----------------------------------------------------------------------------------------------- list cells
@test
def cell_amount_found_by_attribute_name():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    local name, price, level = txt("Milk"), txt("1,200"), txt("-")
    local cell = el({elements = {name, price, level}})
    cell.attributes = {fillLevel = level, storage = el()}     -- "storage" exists but is no text element
    cell.getAttribute = function(self, attribute) return self.attributes[attribute] end
    eq(frame:populateCellForItemInSection(frame.productList, 2, 1, cell), "gameResult", "LIST-023 result of the game's function")
    eq(level.text, "500 l", "LIST-020 LIST-021 amount in the milk tank")
    eq(price.text, "1,200", "LIST-020 price"); eq(name.text, "Milk", "LIST-020 name")
    -- the same good in another location shows that location's amount
    frame:populateCellForItemInSection(frame.productList, 6, 1, cell)
    eq(level.text, "80 l", "LIST-020 amount in the barn")
    eq(calls("game.populateCell"), 2, "LIST-023 game's populate calls")
    -- other list, missing cell or a row that isn't there: only the game's function runs
    eq(frame:populateCellForItemInSection(frame.priceList, 1, 1, cell), "gameResult", "LIST-030 other list")
    eq(frame:populateCellForItemInSection(frame.productList, 1, 1, nil), "gameResult", "LIST-030 no cell")
    eq(frame:populateCellForItemInSection(frame.productList, 1, 9, cell), "gameResult", "LIST-023 row out of range")
    eq(level.text, "80 l", "amount untouched")
    ''')


@test
def cell_amount_found_by_scanning_the_element_tree():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    -- no attribute names (renamed by a patch): first text that is not the name and holds "-" or a digit, at any depth
    local name, label, level, price = txt("Wheat"), txt("in stock"), txt("-"), txt("950")
    local cell = el({elements = {el({name = "icon"}), el({elements = {name, label}}), el({elements = {el({elements = {level}}), price}})}})
    cell.getAttribute = function() return nil end
    frame:populateCellForItemInSection(frame.productList, 1, 1, cell)
    eq(level.text, "1,000 l", "LIST-021 amount"); eq(price.text, "950", "LIST-021 price"); eq(label.text, "in stock", "LIST-021 label"); eq(name.text, "Wheat", "LIST-021 name")
    ok(cell.sptStorageText == level, "LIST-021 amount element cached on the cell")
    -- the cell is reused for another row: the cached element is written even though it now holds other text
    price.text = "-"
    frame:populateCellForItemInSection(frame.productList, 5, 1, cell)
    eq(level.text, "50 l", "LIST-021 flour in the mill"); eq(price.text, "-", "LIST-021 price of the reused cell")
    -- a cell without any matching text: nothing is written, no error
    local plain = el({elements = {txt("Wheat"), txt("in stock")}})
    eq(frame:populateCellForItemInSection(frame.productList, 1, 1, plain), "gameResult", "LIST-021 plain cell")
    eq(plain.elements[2].text, "in stock", "LIST-021 plain cell text")
    ''')


@test
def feeding_robot_cell_shows_level_and_capacity_without_prices():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    local function cellFor(title)
        local cell = el({elements = {txt(title), txt("-"), txt("450"), el({elements = {txt("+3 %"), el({name = "trend"})}})}})
        return cell
    end
    local cell = cellFor("Hay")
    frame:populateCellForItemInSection(frame.productList, 3, 1, cell)
    eq(cell.elements[1].text, "Hay", "LIST-022 name"); eq(cell.elements[2].text, "10 / 100 l", "LIST-022 amount")
    eq(cell.elements[3].text, "", "LIST-022 price"); eq(cell.elements[4].elements[1].text, "", "LIST-022 nested price text")
    cell = cellFor("Silage")
    frame:populateCellForItemInSection(frame.productList, 3, 2, cell)
    eq(cell.elements[2].text, "0 / 200 l", "LIST-022 empty bin")
    cell = cellFor("Tmr")                    -- a feed the price list doesn't have
    frame:populateCellForItemInSection(frame.productList, 3, 3, cell)
    eq(cell.elements[2].text, "107,103 / 120,000 l", "LIST-004 LIST-022 third bin"); eq(cell.elements[1].text, "Tmr", "LIST-022 name of the third bin")
    ''')


@test
def robot_bin_with_a_fill_type_the_game_does_not_know_is_left_out():
    run(new_lua(), r'''
    -- 77 is in neither the price list nor the fill type manager (a mod that was removed)
    placeable({name = "Barn", spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {
        {fillType = FT.SILAGE, fillLevel = 1, capacity = 10}, {fillType = 77, fillLevel = 2, capacity = 20},
        {fillType = FT.HAY, fillLevel = 3, capacity = 30}, {fillType = FT.TMR, fillLevel = 4, capacity = 40}}}}})
    local frame = openInventory()
    local list = frame.productList
    eq(sections(frame), "SILAGE,HAY,TMR", "LIST-004 rows")
    eq(frame:getNumberOfItemsInSection(list, 1), 3, "LIST-004 rows served")
    eq(#frame.sptLocations[1].rows, 3, "LIST-004 bins kept in step with the rows")
    -- every row shows its own bin
    for index, expected in ipairs({"1 / 10 l", "3 / 30 l", "4 / 40 l"}) do
        local cell = el({elements = {txt(frame.fillTypes[1][index].title), txt("-"), txt("450")}})
        frame:populateCellForItemInSection(list, 1, index, cell)
        eq(cell.elements[2].text, expected, "LIST-004 amount of row " .. index)
        eq(cell.elements[3].text, "", "LIST-004 price of row " .. index)
    end
    -- a robot with only unknown bins has no section
    g_currentMission.placeableSystem.placeables = {}
    placeable({name = "Barn", spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{fillType = 77, fillLevel = 2, capacity = 20}}}}})
    FarmInventory.refresh(frame)
    eq(#frame.fillTypes, 0, "LIST-004 sections with only an unknown bin")
    ''')


# ----------------------------------------------------------------------------------------------- tab, activation
@test
def setup_adds_one_inventory_tab_next_to_prices():
    run(new_lua(), r'''
    standardFarm()
    fire("loadMap", "map")
    local frame = newFrame()
    local pricesTab = frame.subCategoryTabs[1]
    local gameClick = pricesTab.onClickCallback
    frame:onFrameOpen()
    local tab = frame.sptTab
    eq(#frame.subCategoryBox.elements, 3, "TAB-001 tabs in the box")
    ok(tab ~= pricesTab and tab.parent == frame.subCategoryBox and frame.subCategoryBox.elements[3] == tab, "TAB-001 tab is a clone in the tab box")
    eq(tab.text, "INVENTORY", "TAB-001 tab text"); eq(pricesTab.text, "PRICES", "TAB-001 PRICES tab text")
    -- icon 0.005 + text 9 * 0.02 + 0.001 + extra 0.01
    ok(math.abs(tab.size[1] - 0.196) < 1e-9, "TAB-002 tab width " .. tab.size[1])
    ok(math.abs(tab:getDescendantByName("background").size[1] - 0.196) < 1e-9, "TAB-002 background width")
    eq(pricesTab.size[1], 0.1, "TAB-002 PRICES tab width")
    ok(calls("invalidateLayout") >= 1, "TAB-006 tab box layout not invalidated")
    ok(pricesTab.getIsSelected() and not tab.getIsSelected(), "TAB-003 PRICES selected at first")

    frame:onFrameOpen(); frame:onFrameOpen()
    eq(#frame.subCategoryBox.elements, 3, "TAB-001 tabs after opening the menu again")

    tab.onClickCallback()
    ok(frame.sptActive and tab.getIsSelected() and not pricesTab.getIsSelected(), "TAB-003 INVENTORY selected after a click")
    ok(tab:getDescendantByName("background").getIsSelected() and not pricesTab:getDescendantByName("background").getIsSelected(), "TAB-003 tab backgrounds")
    frame.subCategoryPaging:setState(2)
    ok(not tab.getIsSelected() and not pricesTab.getIsSelected(), "TAB-003 neither selected on another sub-tab")

    -- teardown puts the PRICES tab back exactly and removes the clone
    FarmInventory.teardown(frame)
    ok(pricesTab.onClickCallback == gameClick, "TAB-032 PRICES click handler not restored")
    eq(rawget(pricesTab, "getIsSelected"), nil, "TAB-032 PRICES getIsSelected")
    eq(rawget(pricesTab:getDescendantByName("background"), "getIsSelected"), nil, "TAB-032 PRICES background getIsSelected")
    ok(tab.deleted and frame.sptTab == nil and #frame.subCategoryBox.elements == 2, "TAB-032 clone not deleted")

    -- a frame without the expected fields (changed by a patch) is left alone
    for _, field in ipairs({"subCategoryTabs", "subCategoryPaging"}) do
        local other = newFrame(); other[field] = nil
        other:onFrameOpen()
        eq(other.sptTab, nil, "TAB-004 tab without " .. field)
    end
    local other = newFrame(); other.subCategoryTabs = {}
    other:onFrameOpen()
    eq(other.sptTab, nil, "TAB-004 tab without a PRICES tab")
    ''')


@test
def activate_swaps_the_list_and_prices_click_restores_it():
    run(new_lua(), r'''
    standardFarm()
    fire("loadMap", "map")
    local frame = newFrame()
    local full, list = frame.fillTypes, frame.productList
    frame:onFrameOpen()
    list.selectedSectionIndex, list.selectedIndex = 2, 1          -- MILK
    frame.sptTab.onClickCallback()
    eq(calls("game.pricesClick"), 1, "TAB-010 the game's PRICES handler ran")
    eq(sections(frame), "WHEAT / MILK / HAY,SILAGE,TMR / SILAGE / FLOUR / MILK", "TAB-010 sections")
    eq(frame.categoryHeaderText.text, "INVENTORY", "TAB-010 header")
    eq(calls("reloadData"), 1, "LIST-033 list reloads")
    eq(list.selectedSectionIndex .. "." .. list.selectedIndex, "2.1", "LIST-033 MILK still selected (first place it is kept)")
    ok(frame.priceList.visible and not frame.noSellpointsText.visible, "LIST-040 no empty page with goods in stock")

    list.selectedSectionIndex, list.selectedIndex = 5, 1          -- FLOUR in the mill
    frame.subCategoryTabs[1].onClickCallback(frame, frame.subCategoryTabs[1])
    ok(not frame.sptActive and frame.fillTypes == full, "TAB-011 full list not restored")
    eq(frame.sptFilteredFillTypes, nil, "TAB-011 filter state"); eq(frame.sptLocations, nil, "TAB-011 locations state")
    eq(calls("game.pricesClick"), 2, "TAB-011 the game's PRICES handler ran again")
    eq(frame.categoryHeaderText.text, "PRICES", "TAB-011 header restored")
    eq(list.selectedSectionIndex .. "." .. list.selectedIndex, "2.5", "TAB-011 FLOUR selected in the full list")
    eq(frame:getNumberOfSections(list), 2, "TAB-011 sections of the full list")

    -- leaving station mode first
    frame.sellingStationMode = true
    frame.onButtonChangeSellingStationMode = function(self) self.sellingStationMode = false note("leftStationMode") end
    frame.sptTab.onClickCallback()
    eq(calls("leftStationMode"), 1, "TAB-010 station mode left"); eq(#frame.fillTypes, 6, "TAB-010 sections after station mode")
    ''')


@test
def empty_farm_shows_the_no_goods_text_and_restores_the_page():
    run(new_lua(), r'''
    placeable({name = "Empty Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 0.2})}}})
    local frame = openInventory()
    eq(#frame.fillTypes, 0, "LIST-001 sections")
    eq(frame:getNumberOfSections(frame.productList), 0, "LIST-001 sections served")
    for _, id in ipairs(FarmInventory.EMPTY_STATE_HIDDEN) do
        ok(frame[id] ~= nil and frame[id].visible == false, "LIST-040 " .. id .. " still visible")
    end
    eq(frame.noSellpointsText.text, TR.ui_sptNoGoods, "LIST-040 no goods text"); eq(frame.noSellpointsText.visible, true, "LIST-040 no goods text visible")
    -- in Show Stations the page is the game's even with nothing to list
    frame.sellingStationMode = true
    FarmInventory.refresh(frame)
    ok(frame.priceList.visible and frame.noSellpointsText.text == "No selling stations", "LIST-040 no empty page in Show Stations")
    frame.sellingStationMode = false
    FarmInventory.refresh(frame)
    ok(not frame.priceList.visible and frame.noSellpointsText.text == TR.ui_sptNoGoods, "LIST-040 the empty page is back after Show Stations")

    frame.subCategoryTabs[1].onClickCallback(frame, frame.subCategoryTabs[1])
    ok(frame.priceList.visible and frame.priceListSliderBox.visible and frame.fluctuationsContainer.visible, "LIST-041 page elements not shown again")
    eq(frame.noFluctuationsText.visible, false, "LIST-041 an element that was hidden before")
    eq(frame.noSellpointsText.text, "No selling stations", "LIST-041 the game's text"); eq(frame.noSellpointsText.visible, false, "LIST-041 the game's text visibility")

    -- a frame that lost some of these elements in a patch
    local bare = newFrame()
    for _, id in ipairs({"priceList", "noSellpointsText", "fluctuationsLayoutBg", "categoryHeaderText"}) do bare[id] = nil end
    bare:onFrameOpen(); bare.sptTab.onClickCallback()
    ok(bare.sptEmptyShown, "LIST-040 empty state on the bare frame")
    bare:onFrameClose()
    ok(not bare.sptEmptyShown and not bare.sptActive, "LIST-041 bare frame closed")
    ''')


@test
def closing_the_menu_restores_silently_and_reloads_on_next_open():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    local list = frame.productList
    FarmInventory.updateButtons(frame)
    list.selectedSectionIndex, list.selectedIndex = 4, 1          -- SILAGE in the bunker
    local reloads, selects, dirty = calls("reloadData"), calls("setSelectedItem"), calls("dirty")
    frame:onFrameClose()
    eq(calls("game.onFrameClose"), 1, "TAB-031 the game's close")
    ok(not frame.sptActive and #frame.fillTypes == 2, "TAB-020 full list not restored")
    eq(calls("reloadData"), reloads, "TAB-020 list reloads while closing")
    eq(calls("setSelectedItem"), selects, "TAB-020 selection events while closing")
    eq(calls("dirty"), dirty, "TAB-020 HIDE-013 button bar updates while closing")
    eq(#frame.menuButtonInfo[1], 2, "HIDE-013 buttons of the PRICES sub-tab")
    eq(list.selectedSectionIndex .. "." .. list.selectedIndex, "2.3", "TAB-020 SILAGE selected in the full list")
    frame:onFrameClose()                                           -- closing twice is harmless
    ok(calls("reloadData") == reloads and calls("setSelectedItem") == selects and list.selectedSectionIndex == 2 and list.selectedIndex == 3,
        "TAB-021 closing with the tab off changed something")

    frame:onFrameOpen()
    eq(calls("reloadData"), reloads + 1, "TAB-020 list reloaded on the next open")
    eq(frame.sptReloadOnOpen, nil, "TAB-020 reload flag")
    eq(#frame.subCategoryBox.elements, 3, "TAB-001 tabs")
    frame:onFrameOpen()
    eq(calls("reloadData"), reloads + 1, "TAB-020 list reloaded only once")
    ''')


@test
def update_follows_tab_changes_and_lists_rebuilt_by_the_game():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    frame:update(16)
    eq(calls("reloadData"), 1, "LIST-032 no reload while nothing changed")

    -- the game rebuilds its list while the tab is open
    local rebuilt = {{ft("WHEAT")}, {ft("MILK"), ft("FLOUR")}}
    frame.fillTypes = rebuilt
    frame.categoryHeaderText.text = "PRICES"
    frame:update(16)
    eq(sections(frame), "WHEAT / MILK / HAY,SILAGE,TMR / FLOUR / MILK", "LIST-032 sections after the rebuild")
    ok(frame.sptFullFillTypes == rebuilt, "LIST-032 the rebuilt list is the full list now")
    eq(frame.categoryHeaderText.text, "INVENTORY", "TAB-013 header put back")
    eq(calls("reloadData"), 2, "LIST-032 reload after the rebuild")

    -- another sub-tab (keyboard paging): the tab switches itself off
    frame.subCategoryPaging:setState(2)
    frame.categoryHeaderText.text = "VEHICLES"
    frame:update(16)
    ok(not frame.sptActive and frame.fillTypes == rebuilt, "TAB-012 not switched off on another sub-tab")
    eq(frame.categoryHeaderText.text, "VEHICLES", "TAB-012 the other sub-tab's header")
    frame:update(16)
    eq(calls("game.update"), 4, "TAB-031 the game's update")
    ''')


@test
def station_mode_accepted_goods_are_limited_to_stock():
    run(new_lua(), r'''
    standardFarm()
    fire("loadMap", "map")
    local frame = newFrame()
    local unknown = {title = "?"}
    -- barley: 0.4 l in the silo, under MIN_LEVEL, so it is no more "in stock" here than in the list
    frame.currentAcceptedFillTypes = {ft("WHEAT"), ft("CANOLA"), ft("BARLEY"), ft("FLOUR"), unknown, ft("CHAFF"), ft("MILK")}
    frame:updateAcceptedFillTypes()
    eq(#frame.currentAcceptedFillTypes, 7, "LIST-050 accepted goods while the tab is off")
    frame:onFrameOpen(); frame.sptTab.onClickCallback()
    local reloads = calls("reloadData")
    frame:updateAcceptedFillTypes()
    local accepted = frame.currentAcceptedFillTypes
    ok(#accepted == 4 and accepted[1] == ft("WHEAT") and accepted[2] == ft("FLOUR") and accepted[3] == unknown
        and accepted[4] == ft("MILK"), "LIST-050 accepted goods in stock: " .. #accepted)
    eq(calls("reloadData"), reloads + 1, "LIST-050 price list reload")
    frame.currentAcceptedFillTypes = nil
    frame:updateAcceptedFillTypes()                                -- no station selected: no error
    eq(calls("reloadData"), reloads + 1, "LIST-050 no reload without a selected station")
    ''')


# ----------------------------------------------------------------------------------------------- buttons
@test
def buttons_take_free_menu_actions_and_hide_or_show_locations():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    local infos, list = frame.menuButtonInfo[1], frame.productList
    local function button(text)
        for _, info in ipairs(infos) do if info.sptOwner == FarmInventory and info.text == text then return info end end
        return nil
    end
    frame:update(16)
    eq(#infos, 3, "HIDE-010 buttons (MENU_BACK, the game's, HIDE)")
    local hide = button("HIDE")
    ok(hide ~= nil, "HIDE-010 no HIDE button")
    eq(hide.inputAction, "MENU_EXTRA_3", "HIDE-011 HIDE action (MENU_EXTRA_2 is taken by the game)")
    eq(#frame.menuButtonInfo[2], 1, "HIDE-013 buttons of the other sub-tab")
    local dirty = calls("dirty")
    frame:update(16); frame:update(16)
    ok(button("HIDE") == hide and #infos == 3 and calls("dirty") == dirty, "HIDE-012 buttons rebuilt although nothing changed")

    -- HIDE on the selected section (Farm Silo)
    hide.callback()
    eq(sections(frame), "MILK / HAY,SILAGE,TMR / SILAGE / FLOUR / MILK", "HIDE-001 sections without the silo")
    eq(table.concat(XML_STORE[HIDDEN_XML], ";"), SILO_KEY, "HIDE-001 HIDE-020 saved hidden list")
    ok(calls("createFolder") == 1 and calls("xmlSave") == 1, "HIDE-020 hidden list saved once")
    eq(#infos, 4, "HIDE-010 buttons after hiding")
    eq(button("HIDE").inputAction, "MENU_EXTRA_3", "HIDE-011 HIDE action")
    eq(button("SHOW HIDDEN (1)").inputAction, "MENU_EXTRA_4", "HIDE-010 HIDE-011 SHOW HIDDEN action")

    button("SHOW HIDDEN (1)").callback()
    eq(#frame.fillTypes, 6, "HIDE-003 sections with hidden ones shown")
    ok(button("HIDE HIDDEN (1)") ~= nil and button("SHOW HIDDEN (1)") == nil, "HIDE-010 SHOW HIDDEN did not turn into HIDE HIDDEN")
    list.selectedSectionIndex, list.selectedIndex = 1, 1
    frame:update(16)
    ok(button("UNHIDE") ~= nil and button("HIDE") == nil, "HIDE-010 no UNHIDE on the hidden silo")
    button("UNHIDE").callback()
    eq(#XML_STORE[HIDDEN_XML], 0, "HIDE-001 HIDE-020 saved hidden list after UNHIDE")
    ok(button("HIDE") ~= nil and button("HIDE HIDDEN (1)") == nil and #infos == 3, "HIDE-010 buttons after UNHIDE")

    -- the game replaces the button list: the button is added to the new one
    infos = {{inputAction = InputAction.MENU_BACK}}
    frame.menuButtonInfo[1] = infos
    frame:update(16)
    eq(button("HIDE").inputAction, "MENU_EXTRA_2", "HIDE-011 HIDE-012 HIDE in the new list, first free action")

    -- station mode and leaving the tab take them out again
    dirty = calls("dirty")
    frame.sellingStationMode = true
    frame:update(16)
    eq(#infos, 1, "HIDE-013 buttons in station mode")
    eq(calls("dirty"), dirty + 1, "HIDE-013 the bar is updated when Show Stations removes the buttons")
    frame.sellingStationMode = false
    frame:update(16)
    eq(#infos, 2, "HIDE-010 buttons back after station mode")
    dirty = calls("dirty")
    frame.subCategoryTabs[1].onClickCallback(frame, frame.subCategoryTabs[1])
    ok(#infos == 1 and frame.sptButtons == nil and calls("dirty") == dirty + 1, "HIDE-013 buttons not removed with the tab")
    ''')


@test
def buttons_cope_with_no_free_action_and_a_missing_button_list():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    FarmInventory.hidden[SILO_KEY] = true
    FarmInventory.refresh(frame)
    local infos = frame.menuButtonInfo[1]
    table.insert(infos, {inputAction = InputAction.MENU_EXTRA_3})
    InputAction.MENU_EXTRA_4 = nil                 -- action removed by a patch: only what fits is added
    frame:update(16)
    eq(#infos, 3, "HIDE-011 buttons when no action is free")
    infos[3] = nil
    frame.sptButtons = nil
    frame:update(16)
    ok(#infos == 3 and infos[3].text == "HIDE" and infos[3].inputAction == "MENU_EXTRA_3", "HIDE-011 one free action goes to HIDE")

    local dirty = calls("dirty")
    frame.menuButtonInfo = nil                     -- field renamed by a patch
    frame:update(16)
    eq(frame.sptButtons, nil, "HIDE-013 button state without a button list")
    eq(calls("dirty"), dirty + 1, "HIDE-013 the bar is updated when the button list is gone")
    FarmInventory.toggleShowHidden(frame)
    eq(#frame.fillTypes, 6, "HIDE-003 SHOW HIDDEN still works without a button list")
    ''')


# ----------------------------------------------------------------------------------------------- silo load filter
@test
def load_filter_shows_only_goods_in_stock():
    run(new_lua(), r'''
    fire("loadMap", "map")
    local Source = {}
    Source.__index = Source
    function Source:getAllFillLevels(farmId) return self.levels, "capacity " .. tostring(farmId) end
    local source = setmetatable({levels = {[FT.WHEAT] = 1200, [FT.BARLEY] = 0.4, [FT.CANOLA] = 0, [FT.MILK] = 0.5}}, Source)
    local trigger = {source = source, farmId = 1}
    local a, b, c = LoadTrigger.toggleLoading(trigger)
    ok(a == "started" and b == nil and c == 3, "LOAD-004 the game's results are passed on")
    eq(trigger.shown[FT.WHEAT], 1200, "LOAD-001 wheat"); eq(trigger.shown[FT.MILK], 0.5, "LOAD-001 milk at the minimum")
    eq(trigger.shown[FT.BARLEY], nil, "LOAD-001 barley residue"); eq(trigger.shown[FT.CANOLA], nil, "LOAD-001 empty canola")
    eq(trigger.extra, "capacity 1", "LOAD-004 second result of getAllFillLevels")
    eq(source.levels[FT.BARLEY], 0.4, "LOAD-004 the storage's own table")
    eq(rawget(source, "getAllFillLevels"), nil, "LOAD-010 the swapped function was not taken out again")
    ok(source.getAllFillLevels == Source.getAllFillLevels and #SiloLoadFilter.swaps == 0, "LOAD-010 source not back to its class function")

    -- nothing in stock: the game's own list
    source.levels = {[FT.WHEAT] = 0, [FT.BARLEY] = 0.2}
    LoadTrigger.toggleLoading(trigger)
    ok(trigger.shown == source.levels, "LOAD-002 full list when nothing is in stock")
    -- a source with its own function gets exactly that one back
    local own = function(self) return {[FT.HAY] = 5, [FT.TMR] = 0} end
    source.getAllFillLevels = own
    LoadTrigger.toggleLoading(trigger)
    ok(trigger.shown[FT.HAY] == 5 and trigger.shown[FT.TMR] == nil and rawget(source, "getAllFillLevels") == own, "LOAD-001 LOAD-010 own function")
    -- something that is not a table goes through untouched
    source.getAllFillLevels = function() return nil end
    LoadTrigger.toggleLoading(trigger)
    eq(trigger.shown, nil, "LOAD-003 nil fill levels")
    ''')


@test
def load_filter_stands_back_and_cleans_up_after_errors():
    run(new_lua(), r'''
    fire("loadMap", "map")
    local levels = {[FT.WHEAT] = 5, [FT.CANOLA] = 0}
    local function newSource() return {getAllFillLevels = function() return levels end} end
    -- cases where the list must stay the game's
    for what, trigger in pairs({
        ["while loading"] = {source = newSource(), isLoading = true},
        ["infinite trigger"] = {source = newSource(), hasInfiniteCapacity = true},
        ["infinite source"] = {source = setmetatable({hasInfiniteCapacity = true}, {__index = newSource()})}}) do
        LoadTrigger.toggleLoading(trigger)
        ok(trigger.shown == levels, "LOAD-003 list filtered " .. what)
    end
    -- the game's function stops with an error: the swap is undone on the next frame
    local source = newSource()
    local own = source.getAllFillLevels
    local failed = not pcall(SiloLoadFilter.toggleLoading, {source = source}, function() error("game error") end)
    ok(failed and source.getAllFillLevels ~= own and #SiloLoadFilter.swaps == 1, "LOAD-011 swap expected to be left after the error")
    fire("update", 16)
    ok(source.getAllFillLevels == own and #SiloLoadFilter.swaps == 0, "LOAD-011 swap not undone by update")
    -- no handler (savegame without the mod): the game's function, unfiltered
    fire("deleteMap")
    local trigger = {source = newSource()}
    LoadTrigger.toggleLoading(trigger)
    ok(trigger.shown == levels, "LOAD-012 list filtered after deleteMap")
    ''')


# ----------------------------------------------------------------------------------------------- more stock cases
@test
def stock_names_amounts_and_liquid_order():
    run(new_lua(), r'''
    local odd = placeable({name = "Odd Silo", spec_silo = {storages = {storage({[FT.WHEAT] = -5, [FT.BARLEY] = 0, [FT.CANOLA] = 3}), {}}}})
    odd.getName = nil
    placeable({name = "Empty Bunker", spec_bunkerSilo = {bunkerSilo = {state = BunkerSilo.STATE_FILL, inputFillType = FT.CHAFF}}})
    local locations = FarmInventory.getOwnLocations(1)
    eq(locations[1].name, "", "STOCK-004 name of a placeable without getName")
    eq(locations[1].levels[FT.WHEAT], nil, "STOCK-005 a negative amount is not recorded")
    eq(locations[1].levels[FT.BARLEY], nil, "STOCK-005 an amount of 0 is not recorded")
    eq(locations[1].levels[FT.CANOLA], 3, "STOCK-005 a positive amount")
    eq(next(locations[2].levels), nil, "STOCK-005 a missing amount is not recorded")

    -- liquid silos after the dry ones; a silo with nothing stored is dry, one dry good makes a silo dry
    g_currentMission.placeableSystem.placeables = {}
    placeable({name = "Milk Tank", spec_silo = {storages = {storage({[FT.MILK] = 5})}}})
    placeable({name = "Mixed", spec_silo = {storages = {storage({[FT.MILK] = 5, [FT.WHEAT] = 1})}}})
    placeable({name = "Water Tank", spec_silo = {storages = {storage({[FT.WATER] = 9})}}})
    placeable({name = "Empty", spec_silo = {storages = {storage({})}}})
    eq(names(FarmInventory.getOwnLocations(1)), "silo:Mixed, silo:Empty, silo:Milk Tank, silo:Water Tank", "STOCK-013 dry silos, then liquid ones")

    -- the LIQUID category alone makes a liquid; the name list is the one in the spec
    g_fillTypeManager.categoryNameToFillTypes.LIQUID[FT.HAY] = true
    ok(FarmInventory.isLiquid(FT.HAY), "STOCK-014 a fill type in the LIQUID category is a liquid")
    eq(table.concat(FarmInventory.LIQUID_NAMES, ","), "MILK,WATER,DIESEL,HERBICIDE,LIQUIDFERTILIZER,LIQUIDLIME,LIQUIDMANURE,"
        .. "DIGESTATE,DEF,METHANE,OIL,SYRUP,JUICE,WHEY,CREAM,VINEGAR,BRINE,SLURRY,ETHANOL", "STOCK-014 liquid names")
    g_fillTypeManager.fillTypes[50] = {index = 50, name = "SUNFLOWER_OIL"}
    g_fillTypeManager.categoryNameToFillTypes = {}
    ok(FarmInventory.isLiquid(50), "STOCK-014 a name holding OIL is a liquid")
    -- whole name, its end or a part between underscores; a liquid word elsewhere in the name doesn't count
    local liquidByName = {OIL = true, GOATMILK = true, GRAPEJUICE = true, SALT_WATER = true, MILK_BOTTLED = true,
        LIQUIDMANURE = true, OILSEEDRADISH = false, CREAMEDSPINACH = false, WATERMELON = false, TOILETPAPER = false,
        DEFENDER = false}
    local index = 60
    for name, isLiquid in pairs(liquidByName) do
        index = index + 1
        g_fillTypeManager.fillTypes[index] = {index = index, name = name}
        eq(FarmInventory.isLiquid(index), isLiquid, "STOCK-014 " .. name .. (isLiquid and " is" or " is not") .. " a liquid")
    end
    g_fillTypeManager = nil
    ok(not FarmInventory.isLiquid(FT.MILK), "STOCK-014 without a fill type manager nothing is a liquid")
    ''')


@test
def stock_player_farm_robots_animals_and_keys():
    run(new_lua(), r'''
    placeable({name = "Mine", spec_silo = {storages = {storage({[FT.WHEAT] = 5})}}})
    placeable({name = "Theirs", farm = 2, spec_silo = {storages = {storage({[FT.WHEAT] = 7})}}})
    g_currentMission.getFarmId = function() return 2 end
    fire("loadMap", "map")
    local frame = newFrame()                          -- playerFarm.farmId = 1
    FarmInventory.applyFilter(frame)
    eq(names(frame.sptLocations), "silo:Mine", "STOCK-002 the frame's player farm comes first")
    frame = newFrame(); frame.playerFarm = nil
    FarmInventory.applyFilter(frame)
    eq(names(frame.sptLocations), "silo:Theirs", "STOCK-002 the mission's farm without a player farm")
    frame = newFrame(); frame.playerFarm = {}
    FarmInventory.applyFilter(frame)
    eq(names(frame.sptLocations), "silo:Theirs", "STOCK-002 the mission's farm without a player farm id")

    -- feeding robots: no rows, no location; missing level and capacity are 0
    g_currentMission.placeableSystem.placeables = {}
    placeable({name = "No Robot", spec_husbandryFeedingRobot = {}})
    placeable({name = "Unknown Bins", spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{someField = 1}}}}})
    placeable({name = "Bare Bin", spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{fillType = FT.HAY}}}}})
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "feedingRobot:Bare Bin", "STOCK-040 STOCK-044 a robot without rows is no location")
    local row = locations[1].rows[1]
    ok(row.fillTypeIndex == FT.HAY and row.level == 0 and row.capacity == 0, "STOCK-040 a bin without level and capacity")
    -- the pig barn: an unknown marker falls back to foodFillType; its groups replace the robot's bins
    local rows = FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{fillType = FT.HAY}}}},
        ["spec_FS25_PigBarnWithRobot.pigFeedRobot"] = {groups = {{hopper = {marker = "NOPE"}, foodFillType = FT.TMR, capacity = 9}}}})
    ok(#rows == 1 and rows[1].fillTypeIndex == FT.TMR and rows[1].level == 0 and rows[1].capacity == 9, "STOCK-043 marker unknown to the game")
    rows = FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{fillType = FT.HAY}}}},
        ["spec_FS25_PigBarnWithRobot.pigFeedRobot"] = {groups = {}}})
    eq(#rows, 0, "STOCK-043 the pig barn's groups are used instead of the robot's bins")

    -- animal pens: every good in the storage; a pen without a storage is no location
    g_currentMission.placeableSystem.placeables = {}
    placeable({name = "Barn", spec_husbandry = {storage = storage({[FT.MILK] = 80, [FT.WATER] = 3})}})
    placeable({name = "Pasture", spec_husbandry = {}})
    locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "animals:Barn", "STOCK-050 animal pens with a storage")
    ok(locations[1].levels[FT.MILK] == 80 and locations[1].levels[FT.WATER] == 3, "STOCK-050 every good in the pen's storage")

    -- keys: rounded to whole meters, 0 and 0 without a root node, empty map id without mission info
    g_currentMission.placeableSystem.placeables = {}
    local barn = placeable({name = "Cow Barn", x = 10.5, z = -3.5, xml = "barn.xml", spec_husbandry = {storage = storage({[FT.MILK] = 1})},
        spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{fillType = FT.HAY}}}}})
    locations = FarmInventory.getOwnLocations(1)
    eq(locations[1].key, "MapUS|barn.xml|11|-3", "STOCK-070 key rounded to whole meters")
    eq(locations[2].key, locations[1].key, "STOCK-070 all locations of one placeable share its key")
    eq(FarmInventory.getPlaceableKey({configFileName = "a.xml", rootNode = 0}), "MapUS|a.xml|0|0", "STOCK-070 root node 0")
    g_currentMission.missionInfo = nil
    eq(FarmInventory.getPlaceableKey({configFileName = "a.xml"}), "|a.xml|0|0", "STOCK-070 no mission info")
    ''')


@test
def stock_threshold_and_hidden_totals():
    run(new_lua(), r'''
    eq(FarmInventory.MIN_LEVEL, 0.5, "STOCK-062 the in-stock threshold")
    placeable({name = "Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 0.5, [FT.BARLEY] = 0.49})}}})
    local frame = newFrame()
    FarmInventory.applyFilter(frame)
    eq(sections(frame), "WHEAT", "STOCK-062 LIST-001 0.5 liters count, 0.49 don't")

    g_currentMission.placeableSystem.placeables = {}
    standardFarm()
    frame = openInventory()
    FarmInventory.hidden[SILO_KEY] = true
    eq(FarmInventory.getOwnFillLevels(1)[FT.WHEAT], 1000, "STOCK-061 a hidden location still counts in the total")
    frame.currentAcceptedFillTypes = {ft("WHEAT"), ft("CHAFF")}
    frame:updateAcceptedFillTypes()
    ok(#frame.currentAcceptedFillTypes == 1 and frame.currentAcceptedFillTypes[1] == ft("WHEAT"), "STOCK-061 LIST-050 wheat only in a hidden silo")
    ''')


# ----------------------------------------------------------------------------------------------- more list cases
@test
def list_robot_with_empty_bins_and_selection_fallback():
    run(new_lua(), r'''
    placeable({name = "Barn", spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {
        {fillType = FT.HAY, fillLevel = 0, capacity = 10}, {fillType = FT.SILAGE, capacity = 20}}}}})
    placeable({name = "Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 5, [FT.BARLEY] = 6})}}})
    fire("loadMap", "map")
    local frame = newFrame()
    frame:onFrameOpen()
    local list = frame.productList
    list.selectedSectionIndex, list.selectedIndex = 1, 3          -- CANOLA, which the farm doesn't have
    frame.sptTab.onClickCallback()
    eq(sections(frame), "WHEAT,BARLEY / HAY,SILAGE", "LIST-001 LIST-004 a robot with only empty bins is listed")
    eq(list.selectedSectionIndex .. "." .. list.selectedIndex, "1.1", "LIST-033 the first row when the good isn't listed")
    list.selectedSectionIndex, list.selectedIndex = 1, 2          -- BARLEY
    FarmInventory.refresh(frame)
    eq(list.selectedSectionIndex .. "." .. list.selectedIndex, "1.2", "LIST-033 the selected good stays selected")
    -- nothing to list: nothing selected
    g_currentMission.placeableSystem.placeables = {}
    local selects = calls("setSelectedItem")
    FarmInventory.refresh(frame)
    eq(calls("setSelectedItem"), selects, "LIST-033 no selection in an empty list")
    ''')


@test
def game_cell_function_runs_first():
    lua = new_lua(pre=r'''
    function InGameMenuStatisticsFrame:populateCellForItemInSection(list, section, index, cell)
        note("game.populateCell")
        if cell ~= nil then cell.elements[2].text = "-"; cell.elements[3].text = "777" end
        return "gameResult"
    end''')
    run(lua, r'''
    standardFarm()
    local frame = openInventory()
    -- before the game fills the cell no text holds "-" or a digit: the amount can only be found afterwards
    local cell = el({elements = {txt("Wheat"), txt("x"), txt("y")}})
    eq(frame:populateCellForItemInSection(frame.productList, 1, 1, cell), "gameResult", "LIST-023 the game's result")
    eq(cell.elements[2].text, "1,000 l", "LIST-023 the game's function runs before the amount is written")
    eq(cell.elements[3].text, "777", "LIST-023 the game's other texts stay")
    ''')


# ----------------------------------------------------------------------------------------------- more tab cases
@test
def tab_width_leftover_tab_and_click_fallback():
    run(new_lua(), r'''
    standardFarm()
    fire("loadMap", "map")
    BOLD = {}
    function setTextBold(bold) BOLD[#BOLD + 1] = tostring(bold) end
    local frame = newFrame()
    frame:onFrameOpen()
    eq(table.concat(BOLD, ","), "true,false", "TAB-002 the text is measured in the tab's own boldness")

    -- a tab of fixed width keeps its size
    frame = newFrame()
    frame.subCategoryTabs[1].textAutoWidth = false
    frame:onFrameOpen()
    eq(frame.sptTab.size[1], 0.1, "TAB-002 a fixed-width tab keeps its size")
    eq(frame.sptTab:getDescendantByName("background").size[1], 0.1, "TAB-002 its background too")

    -- a tab left over from an earlier savegame (another FarmInventory table) is replaced
    frame = newFrame()
    local old = el({sptOwner = {}})
    table.insert(frame.subCategoryBox.elements, old); old.parent = frame.subCategoryBox
    frame.sptTab = old
    frame:onFrameOpen()
    ok(old.deleted and frame.sptTab ~= old and frame.sptTab.sptOwner == FarmInventory, "TAB-005 the old tab is replaced")
    eq(#frame.subCategoryBox.elements, 3, "TAB-005 tabs after replacing the old one")

    -- no game PRICES click: the page is set to PRICES directly
    frame = newFrame()
    frame.subCategoryTabs[1].onClickCallback = nil
    frame:onFrameOpen()
    frame.subCategoryPaging:setState(2)
    frame.sptTab.onClickCallback()
    ok(frame.subCategoryPaging:getState() == 1 and frame.sptActive, "TAB-010 the page goes to PRICES without the game's click")
    eq(frame.categoryHeaderText.text, "INVENTORY", "TAB-010 header without the game's click")

    -- closing with a selected good the full list doesn't have (TMR, a robot bin): its first row
    frame = openInventory()
    frame.productList.selectedSectionIndex, frame.productList.selectedIndex = 3, 3
    frame:onFrameClose()
    eq(frame.productList.selectedSectionIndex .. "." .. frame.productList.selectedIndex, "1.1", "TAB-020 first row of the full list")

    -- closing with a good the full list has twice (WHEAT also in the second section): its first place
    frame = newFrame()
    table.insert(frame.fillTypes[2], ft("WHEAT"))
    frame:onFrameOpen(); frame.sptTab.onClickCallback()
    eq(frame.fillTypes[1][1], ft("WHEAT"), "TAB-020 WHEAT first in the farm's list")
    frame.productList.selectedSectionIndex, frame.productList.selectedIndex = 1, 1
    frame:onFrameClose()
    eq(frame.productList.selectedSectionIndex .. "." .. frame.productList.selectedIndex, "1.1", "TAB-020 a good listed twice: its first place")

    -- the width is measured on the text the tab shows, not on a source text the clone kept from PRICES
    frame = newFrame()
    frame.subCategoryTabs[1].sourceText = "Prices"
    frame:onFrameOpen()
    ok(math.abs(frame.sptTab.size[1] - 0.196) < 1e-9, "TAB-002 width of the shown text INVENTORY, got " .. frame.sptTab.size[1])
    ''')


@test
def game_functions_run_before_or_after_the_mod():
    lua = new_lua(pre=r'''
    function InGameMenuStatisticsFrame:onFrameOpen() note("game.onFrameOpen") OPEN_SAW_TAB = self.sptTab ~= nil end
    function InGameMenuStatisticsFrame:onFrameClose() note("game.onFrameClose") CLOSE_SAW_ACTIVE = self.sptActive end
    function InGameMenuStatisticsFrame:update(dt) note("game.update") self.categoryHeaderText.text = "GAME HEADER" end
    function InGameMenuStatisticsFrame:updateAcceptedFillTypes() self.currentAcceptedFillTypes = {ft("WHEAT"), ft("CHAFF")} end''')
    run(lua, r'''
    standardFarm()
    fire("loadMap", "map")
    local frame = newFrame()
    frame:onFrameOpen()
    ok(OPEN_SAW_TAB == false and frame.sptTab ~= nil, "TAB-031 the game's open runs before the mod's")
    frame.sptTab.onClickCallback()
    frame:update(16)
    eq(frame.categoryHeaderText.text, "INVENTORY", "TAB-031 the game's update runs before the mod's")
    frame:updateAcceptedFillTypes()
    eq(#frame.currentAcceptedFillTypes, 1, "TAB-031 the game's accepted goods run before the mod's")
    frame:onFrameClose()
    eq(CLOSE_SAW_ACTIVE, false, "TAB-031 the game's close runs after the mod's")
    ''')


# ----------------------------------------------------------------------------------------------- more hiding cases
@test
def show_hidden_lasts_for_the_savegame_only():
    run(new_lua(), r'''
    standardFarm()
    XML_STORE[HIDDEN_XML] = {SILO_KEY}
    local frame = openInventory()
    FarmInventory.toggleShowHidden(frame)
    ok(frame.sptShowHidden, "HIDE-005 SHOW HIDDEN on")
    frame:onFrameClose()
    frame:onFrameOpen(); frame.sptTab.onClickCallback()
    ok(frame.sptShowHidden, "HIDE-005 SHOW HIDDEN stays on after closing and opening the menu")
    eq(#frame.fillTypes, 6, "HIDE-005 the hidden silo still listed after reopening")

    -- the next savegame in the same game session (the menu frame stays): off again
    g_inGameMenu = {pageStatistics = frame}
    fire("deleteMap")
    fire("loadMap", "map")
    frame:onFrameOpen(); frame.sptTab.onClickCallback()
    ok(not frame.sptShowHidden, "HIDE-005 SHOW HIDDEN off in the next savegame")
    eq(sections(frame), "MILK / HAY,SILAGE,TMR / SILAGE / FLOUR / MILK", "HIDE-005 the hidden silo left out in the next savegame")
    ''')


@test
def hiding_needs_a_selected_location_and_reads_the_saved_list():
    run(new_lua(), r'''
    standardFarm()
    XML_STORE[HIDDEN_XML] = {SILO_KEY}
    local frame = openInventory()
    ok(not frame.sptShowHidden, "HIDE-003 SHOW HIDDEN is off at first")
    ok(FarmInventory.hidden[SILO_KEY], "HIDE-021 the saved list is read when the map loads")
    eq(sections(frame), "MILK / HAY,SILAGE,TMR / SILAGE / FLOUR / MILK", "HIDE-003 HIDE-021 the saved hidden silo is left out")

    -- no selected location: HIDE does nothing
    local saves = calls("xmlSave")
    frame.sellingStationMode = true
    FarmInventory.toggleSelectedHidden(frame)
    frame.sellingStationMode = false
    table.insert(frame.fillTypes[1], ft("HAY"))                    -- the game rebuilt its list
    FarmInventory.toggleSelectedHidden(frame)
    table.remove(frame.fillTypes[1])
    eq(calls("xmlSave"), saves, "HIDE-004 nothing saved without a selected location")
    local productList = frame.productList
    frame.productList = nil
    FarmInventory.toggleSelectedHidden(frame)
    eq(calls("xmlSave"), saves, "HIDE-004 nothing saved without a list")
    frame.productList = productList

    -- the game dropped the mod's button from its list: it is added again
    frame:update(16)
    local infos = frame.menuButtonInfo[1]
    local count = #infos
    table.remove(infos, count)
    frame:update(16)
    eq(#infos, count, "HIDE-012 a dropped button is added again")

    -- saving: the folder first, sorted keys under farmInventoryHidden.location(i)#key
    local folder, root, keys = nil, nil, {}
    function createFolder(path) folder = path end
    local create = XMLFile.create
    XMLFile.create = function(name, filename, rootName)
        root = rootName
        local xmlFile = create(name, filename, rootName)
        local setString = xmlFile.setString
        xmlFile.setString = function(self, key, value) keys[#keys + 1] = key setString(self, key, value) end
        return xmlFile
    end
    FarmInventory.saveHidden()
    ok(folder == "profile/modSettings/" and root == "farmInventoryHidden", "HIDE-020 folder and root element")
    eq(table.concat(keys, ";"), "farmInventoryHidden.location(0)#key", "HIDE-020 the key of each entry")

    -- the file can't be written
    XMLFile.create = function() return nil end
    FarmInventory.saveHidden()
    ok(logHas("[FarmInventory] could not save the hidden list"), "HIDE-022 log line when the list can't be saved")

    -- entries without a key are skipped
    XMLFile.loadIfExists = function()
        local values = {"a", nil, "b"}
        return {iterate = function(self, base, fn) for i = 1, 3 do fn(i, i) end end,
            getString = function(self, key) return values[tonumber(key:match("^(%d+)"))] end, delete = function() end}
    end
    FarmInventory.loadHidden()
    local loaded = {}
    for key in pairs(FarmInventory.hidden) do loaded[#loaded + 1] = key end
    table.sort(loaded)
    eq(table.concat(loaded, ","), "a,b", "HIDE-021 entries without a key are skipped")
    ''')


# ----------------------------------------------------------------------------------------------- more load filter cases
@test
def load_filter_odd_sources_and_nested_leftovers():
    run(new_lua(), r'''
    fire("loadMap", "map")
    local function game() note("game.direct") return "game" end
    for what, source in pairs({["a number"] = 5, ["no getAllFillLevels"] = {}}) do
        eq(SiloLoadFilter.toggleLoading({source = source}, game), "game", "LOAD-003 the game's function for " .. what)
    end
    eq(calls("game.direct"), 2, "LOAD-003 the game's function ran"); eq(#SiloLoadFilter.swaps, 0, "LOAD-003 no swap")

    -- two nested calls stop with an error: undone newest first, so the source gets its very own function back
    local own = function() return {[FT.WHEAT] = 1} end
    local source = {getAllFillLevels = own}
    local failed = not pcall(SiloLoadFilter.toggleLoading, {source = source}, function(trigger)
        SiloLoadFilter.toggleLoading(trigger, function() error("game error") end)
    end)
    ok(failed and #SiloLoadFilter.swaps == 2, "LOAD-011 two swaps left")
    fire("update", 16)
    ok(source.getAllFillLevels == own and #SiloLoadFilter.swaps == 0, "LOAD-011 newest first")

    -- a swap left when the map unloads
    pcall(SiloLoadFilter.toggleLoading, {source = source}, function() error("game error") end)
    fire("deleteMap")
    ok(source.getAllFillLevels == own and #SiloLoadFilter.swaps == 0, "LOAD-011 undone when the map unloads")
    ''')


# ----------------------------------------------------------------------------------------------- review additions
@test
def inventory_clicked_twice_keeps_the_prices_header():
    run(new_lua(), r"""
    standardFarm()
    local frame = openInventory()
    local full = frame.sptFullFillTypes
    frame.sptTab.onClickCallback()
    eq(frame.categoryHeaderText.text, "INVENTORY", "TAB-014 header after the second click")
    ok(frame.sptFullFillTypes == full and #frame.fillTypes == 6, "TAB-014 the second click filters the game's full list again")
    frame.subCategoryTabs[1].onClickCallback(frame, frame.subCategoryTabs[1])
    eq(frame.categoryHeaderText.text, "PRICES", "TAB-014 TAB-011 the header from before the first click comes back")
    ok(frame.fillTypes == full, "TAB-014 the full list comes back after two clicks")
    """)


@test
def an_entry_replaced_in_place_is_filtered_again():
    run(new_lua(), r'''
    standardFarm()
    local frame = openInventory()
    frame:update(16)
    eq(calls("reloadData"), 1, "LIST-032 no reload while nothing changed")
    -- the game replaces an entry of the filtered list in place (same number of rows): the next frame filters again
    local changed = frame.fillTypes
    changed[1][1] = ft("CANOLA")
    frame:update(16)
    eq(calls("reloadData"), 2, "LIST-030 LIST-032 an entry replaced in place is filtered again")
    ok(frame.sptFullFillTypes == changed and frame.fillTypes ~= changed, "LIST-032 the changed list is the full list now")
    frame:update(16)
    eq(calls("reloadData"), 2, "LIST-030 then it is the mod's list again: no further reload")
    ''')


@test
def switching_off_keeps_a_list_the_game_rebuilt():
    run(new_lua(), r"""
    standardFarm()
    -- the game replaced the list, then PRICES is clicked before the next frame
    local frame = openInventory()
    local rebuilt = {{ft("WHEAT")}, {ft("MILK")}}
    frame.fillTypes = rebuilt
    frame.subCategoryTabs[1].onClickCallback(frame, frame.subCategoryTabs[1])
    ok(not frame.sptActive and frame.fillTypes == rebuilt, "LIST-034 the game's new list stays after the PRICES click")
    -- the game changed a section of the filtered table in place, then the menu closes
    frame = openInventory()
    local filtered, full = frame.fillTypes, frame.sptFullFillTypes
    table.insert(filtered[1], ft("HAY"))
    frame:onFrameClose()
    ok(frame.fillTypes == filtered and frame.fillTypes ~= full, "LIST-034 a list the game changed stays after closing the menu")
    eq(frame.sptFullFillTypes, nil, "LIST-034 the old full list is dropped")
    -- an entry the game replaced in place, then the menu closes: the game's list stays too
    frame = openInventory()
    filtered, full = frame.fillTypes, frame.sptFullFillTypes
    filtered[1][1] = ft("CANOLA")
    frame:onFrameClose()
    ok(frame.fillTypes == filtered and frame.fillTypes ~= full, "LIST-030 LIST-034 a list with an entry replaced in place stays after closing the menu")
    """)


@test
def productions_without_storage_and_pig_barn_without_groups():
    run(new_lua(), r"""
    placeable({name = "Empty Mill", spec_productionPoint = {productionPoint = {outputFillTypeIds = {[FT.FLOUR] = true}}}})
    placeable({name = "Bare Mill", spec_productionPoint = {productionPoint = {}}})
    placeable({name = "Odd Mill", spec_productionPoint = {productionPoint = {storage = {}, outputFillTypeIds = {[FT.FLOUR] = true}}}})
    local locations = FarmInventory.getOwnLocations(1)
    eq(names(locations), "production:Empty Mill, production:Bare Mill, production:Odd Mill", "STOCK-030 productions without a storage")
    for i = 1, 3 do eq(next(locations[i].levels), nil, "STOCK-030 a production without a storage holds nothing (" .. i .. ")") end

    local rows = FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {
        {fillType = FT.HAY, fillLevel = 3, capacity = 9}}}}, ["spec_FS25_PigBarnWithRobot.pigFeedRobot"] = {}})
    ok(#rows == 1 and rows[1].fillTypeIndex == FT.HAY and rows[1].level == 3 and rows[1].capacity == 9,
        "STOCK-043 a pig barn spec without groups uses the robot's bins")
    """)


@test
def station_mode_keeps_goods_from_half_a_liter_over_all_locations():
    run(new_lua(), r"""
    placeable({name = "Silo", spec_silo = {storages = {storage({[FT.WHEAT] = 0.5, [FT.BARLEY] = 0.25, [FT.CANOLA] = 0.49})}}})
    placeable({name = "Barn", spec_husbandry = {storage = storage({[FT.BARLEY] = 0.25})}})
    local frame = openInventory()
    frame.currentAcceptedFillTypes = {ft("WHEAT"), ft("BARLEY"), ft("CANOLA")}
    frame:updateAcceptedFillTypes()
    local accepted = frame.currentAcceptedFillTypes
    ok(#accepted == 2 and accepted[1] == ft("WHEAT") and accepted[2] == ft("BARLEY"),
        "LIST-050 STOCK-062 0.5 l (also over two locations) stays, 0.49 l goes: " .. #accepted)
    """)


@test
def load_filter_drops_amounts_that_are_not_numbers():
    run(new_lua(), r"""
    fire("loadMap", "map")
    local levels = {[FT.WHEAT] = 5, [FT.BARLEY] = "lots", [FT.CANOLA] = true}
    local trigger = {source = {getAllFillLevels = function() return levels end}}
    LoadTrigger.toggleLoading(trigger)
    ok(trigger.shown ~= levels and trigger.shown[FT.WHEAT] == 5 and trigger.shown[FT.BARLEY] == nil
        and trigger.shown[FT.CANOLA] == nil, "LOAD-005 entries that aren't numbers are left out")
    levels = {[FT.BARLEY] = "lots"}
    LoadTrigger.toggleLoading(trigger)
    ok(trigger.shown == levels, "LOAD-005 LOAD-002 only entries that aren't numbers: the game's own list")
    """)


@test
def amount_text_attribute_order():
    run(new_lua(), r"""
    standardFarm()
    local frame = openInventory()
    local storageText, levelText = txt("-"), txt("-")
    local cell = el({elements = {txt("Wheat"), levelText, storageText}})
    cell.attributes = {fillLevel = levelText, storage = storageText}
    cell.getAttribute = function(self, attribute) return self.attributes[attribute] end
    frame:populateCellForItemInSection(frame.productList, 1, 1, cell)
    ok(storageText.text == "1,000 l" and levelText.text == "-", "LIST-021 the storage attribute comes before fillLevel")
    """)


@test
def unknown_robot_bin_is_logged_again_in_the_next_savegame():
    lua = new_lua()
    bin_code = "FarmInventory.getFeedingRobotRows({spec_husbandryFeedingRobot = {feedingRobot = {unloadingSpots = {{x = 1}}}}})"
    run(lua, r"""
    function dumps()
        local n = 0
        for _, line in ipairs(LOG) do if line:find("feeding robot bin without a known fill type", 1, true) then n = n + 1 end end
        return n
    end""")
    run(lua, bin_code)
    run(lua, bin_code)
    run(lua, 'eq(dumps(), 1, "STOCK-042 logged once in a savegame")')
    run(lua, read_script("scripts/FarmInventory.lua"), "@scripts/FarmInventory.lua")     # the next savegame loads the scripts again
    run(lua, bin_code)
    run(lua, 'eq(dumps(), 2, "STOCK-042 logged again after the scripts load for the next savegame")')


# ----------------------------------------------------------------------------------------------- modDesc, texts, docs
LANGUAGES = ["en", "de", "fr", "fc", "es", "ea", "it", "nl", "pl", "cz", "br", "pt", "ru", "uk", "tr", "hu", "ro", "sv",
             "da", "no", "fi", "jp", "kr", "ct", "cs", "id", "vi"]


def read_text(rel):
    return open(os.path.join(PROJ, rel), encoding="utf-8").read()


@test
def moddesc_declares_the_mod():
    root = MOD_DESC
    assert root.findtext("title/en") == "Farm Inventory Plus", "MOD-001 title"
    assert root.findtext("author") == "DTM Mods, PropaineX", "MOD-001 author"
    assert root.get("descVersion") == "116", "MOD-001 descVersion"
    assert root.find("multiplayer").get("supported") == "true", "MOD-001 multiplayer"
    assert root.findtext("iconFilename") == "icon_farmInventory.dds", "MOD-001 icon"
    assert os.path.isfile(os.path.join(PROJ, "icon_farmInventory.dds")), "MOD-001 icon file"

    assert [e.tag for e in root.find("description")] == LANGUAGES, "MOD-003 description languages"
    assert "the mod description is in all 27 game languages" in read_text("README.md"), "MOD-003 README: 27 languages"
    github = "GitHub: https://github.com/DTM-Mods/FS25_FarmInventory"
    for lang, words in (("en", ("Description:", "Hotkeys:")), ("de", ("Beschreibung:", "Tastenkombinationen:"))):
        lines = root.findtext("description/" + lang).strip().splitlines()
        assert lines[0].startswith(words[0]) and lines[1].startswith(words[1]) and lines[2] == github, \
            "MOD-003 first lines of the %s description: %s" % (lang, lines[:3])

    for element in root.find("description"):
        text = element.text or ""
        for name in ("INVENTORY", "HIDE", "SHOW HIDDEN"):
            assert name in text, "MOD-006 the %s description names %s" % (element.tag, name)
        assert re.search(r"(?<![A-Za-z])(?<!Farm )Inventory(?![A-Za-z])", text) is None, \
            "MOD-006 the %s description calls the tab 'Inventory'" % element.tag

    assert root.find("actions") is None and root.find("inputBinding") is None, "MOD-004 no actions or input bindings"

    assert "SiloPricesDiag" not in read_text("modDesc.xml"), "MOD-005 modDesc.xml names the diagnostic script"
    ignored = [line.strip() for line in read_text(".modignore").splitlines()]
    assert "scripts/SiloPricesDiag.lua" in ignored, "MOD-005 .modignore leaves the diagnostic script out"


@test
def english_texts_cover_every_text_the_scripts_use():
    assert TEXTS == {
        "ui_sptTabLabel": "INVENTORY",
        "ui_sptNoGoods": "No goods stored in your silos, productions or animal pens.",
        "ui_sptSilo": "SILO", "ui_sptStorage": "STORAGE", "ui_sptFeedingRobot": "FEEDING ROBOT", "ui_sptBunkerSilo": "BUNKER SILO",
        "ui_sptProduction": "PRODUCTION", "ui_sptAnimals": "ANIMALS", "ui_sptHide": "HIDE", "ui_sptUnhide": "UNHIDE",
        "ui_sptShowHidden": "SHOW HIDDEN", "ui_sptHideHidden": "HIDE HIDDEN", "ui_sptHiddenTag": "HIDDEN",
    }, "MOD-010 English texts: %s" % TEXTS
    used = set()
    for rel in SCRIPTS:
        used |= set(re.findall(r'getText\("([^"]+)"\)', read_text(rel)))
    assert used and used <= set(TEXTS), "MOD-010 texts the scripts use but l10n_en.xml lacks: %s" % (used - set(TEXTS))


@test
def no_network_and_no_savegame_data():
    for rel in SCRIPTS:
        src = read_text(rel)
        for word in ("InitEventClass", "streamWrite", "streamRead", "sendEvent", "broadcastEvent", "saveToXMLFile",
                     "g_server", "g_client", "missionInfo.savegameDirectory"):
            assert word not in src, "MOD-030 %s uses %s" % (rel, word)


@test
def docs_numbers_match_the_code():
    notes, readme = read_text("PATCH_NOTES.md"), read_text("README.md")
    assert "half a liter" in notes, "STOCK-062 the patch notes' half a liter"
    for name in ("Menu Extra 2", "Menu Extra 3", "up to Menu Extra 4"):
        assert name in readme, "HIDE-011 README names %s" % name
    run(new_lua(), r'''
    eq(FarmInventory.MIN_LEVEL, 0.5, "STOCK-062 half a liter in the list")
    eq(SiloLoadFilter.MIN_LEVEL, 0.5, "LOAD-001 half a liter at the load trigger")
    eq(table.concat(FarmInventory.BUTTON_ACTIONS, ","), "MENU_EXTRA_2,MENU_EXTRA_3,MENU_EXTRA_4", "HIDE-011 the menu actions in order")
    ''')


# ----------------------------------------------------------------------------------------------- runner
def main():
    failed = 0
    for func in TESTS:
        try:
            func()
            print(f"PASS  {func.__name__}")
        except Exception as ex:      # a Lua error, a failed check or a Python assert
            failed += 1
            message = str(ex).strip() or type(ex).__name__
            print(f"FAIL  {func.__name__}: {message.splitlines()[0]}")
    print(f"{len(TESTS) - failed} of {len(TESTS)} tests passed" + ("" if failed == 0 else f", {failed} FAILED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
