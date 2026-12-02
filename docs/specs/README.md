# Specs

What Farm Inventory Plus must do, as numbered requirements. The offline tests in `tests/` name the IDs they check;
`spec_coverage.py` lists the requirements no test covers (DTM-Mods/.github, `ci/README.md`, section "Specs"). Run
the tests with `python tests/test_offline.py` and the check with `python ../.github/ci/spec_coverage.py --strict`
from the mod's folder; the CI build runs both (`spec-check: strict` in `.github/workflows/build.yml`).

New work starts here: change the spec first, then the code and the tests. A requirement that is dropped is
struck through and stays (`~~**LIST-012**~~ Retired in 1.1.0.0, replaced by LIST-031.`); its number is never used again.

| File | Area | IDs |
|------|------|-----|
| [stock.md](stock.md) | What counts as the farm's stock: its storage locations, their goods and amounts, their order and keys | `STOCK-` |
| [list.md](list.md) | The INVENTORY list: sections, headings, rows and amounts, the empty page, Show Stations | `LIST-` |
| [tab.md](tab.md) | The INVENTORY tab: adding it, switching it on and off, closing the menu, the hooks | `TAB-` |
| [hide.md](hide.md) | Hiding locations: HIDE / UNHIDE and SHOW HIDDEN, their buttons, the saved hidden list | `HIDE-` |
| [loadfilter.md](loadfilter.md) | The silo load filter: the fill type list at a load trigger only shows goods in stock | `LOAD-` |
| [package.md](package.md) | modDesc.xml, the texts, loading the scripts, multiplayer | `MOD-` |

Tags at the end of a requirement: `[manual]` only checkable in the game (no test needed), `[todo]` planned, not built.

Written in American English, like everything the player reads (color, center, liter; cover crop, not `catch crop`):
the spec check reports British spellings and terms.
