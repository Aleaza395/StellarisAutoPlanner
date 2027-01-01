#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only loaders for the installed Stellaris 4.6.2 vanilla data.

Everything here only reads files below VANILLA.  The generated mod is validated
against these tables so that every id it references provably exists in the
running game version.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

VANILLA = Path(os.environ.get("STELLARIS_VANILLA", r"E:/SteamLibrary/steamapps/common/Stellaris"))


# --------------------------------------------------------------------------- #
# low-level parsers
# --------------------------------------------------------------------------- #
def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="ignore")


def parse_braced(txt: str, start: int):
    """Return (block_text, end_index) for the '{' at txt[start]."""
    if txt[start] != "{":
        raise ValueError(f"expected '{{' at {start}")
    depth = 0
    i = start
    in_str = False
    esc = False
    n = len(txt)
    while i < n:
        ch = txt[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "#":
                nl = txt.find("\n", i)
                if nl == -1:
                    nl = n
                i = nl
                continue
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return txt[start : i + 1], i + 1
        i += 1
    raise ValueError("unbalanced braces")


def iter_named_blocks(txt: str, name_pattern: str):
    """Yield (name, block_text) for `name = { ... }` at line start."""
    for m in re.finditer(r"^(" + name_pattern + r")\s*=\s*\{", txt, re.M):
        block, _ = parse_braced(txt, m.end() - 1)
        yield m.group(1), block


def unique_words(inner: str):
    return re.findall(r'"?([A-Za-z0-9_]+)"?', inner)


# --------------------------------------------------------------------------- #
# scripted variables
# --------------------------------------------------------------------------- #
def load_vars() -> dict:
    variables: dict[str, float] = {}
    var_dir = VANILLA / "common" / "scripted_variables"
    for f in sorted(var_dir.glob("*.txt")):
        for line in read_text(f).splitlines():
            m = re.match(r"\s*@([A-Za-z0-9_]+)\s*=\s*(-?[\d.]+)", line)
            if m:
                variables[m.group(1)] = float(m.group(2))
    return variables


def resolve_number(token: str, local_vars: dict, global_vars: dict):
    token = token.strip().strip('"')
    if token.startswith("@"):
        name = token[1:]
        if name in local_vars:
            return local_vars[name]
        return global_vars.get(name)
    try:
        return float(token)
    except ValueError:
        return None


def local_vars_of(txt: str) -> dict:
    out = {}
    for line in txt.splitlines():
        m = re.match(r"\s*@([A-Za-z0-9_]+)\s*=\s*(-?[\d.]+)", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


# --------------------------------------------------------------------------- #
# components
# --------------------------------------------------------------------------- #
def load_components(global_vars: dict) -> dict:
    comps: dict[str, dict] = {}
    comp_dir = VANILLA / "common" / "component_templates"
    kinds = (
        "weapon_component_template",
        "utility_component_template",
        "strike_craft_component_template",
    )
    pattern = r"^(?:" + "|".join(kinds) + r")\s*=\s*\{"
    for f in sorted(comp_dir.glob("*.txt")):
        txt = read_text(f)
        local = {**global_vars, **local_vars_of(txt)}
        for m in re.finditer(pattern, txt, re.M):
            block, _ = parse_braced(txt, m.end() - 1)
            kind = m.group(0).split("=")[0].strip().replace("_component_template", "")
            km = re.search(r'^\s*key\s*=\s*"([^"]+)"', block, re.M)
            if not km:
                continue
            key = km.group(1)
            sm = re.search(r'^\s*size\s*=\s*"?([A-Za-z0-9_]+)"?', block, re.M)
            pm = re.search(r"^\s*power\s*=\s*([^\s#]+)", block, re.M)
            pref = re.search(r"prerequisites\s*=\s*\{([^}]*)\}", block, re.S)
            power = resolve_number(pm.group(1), local, global_vars) if pm else None
            if pm and power is None:
                raise RuntimeError(f"cannot resolve power {pm.group(1)} for {key}")
            comps[key] = {
                "kind": kind,
                "size": sm.group(1).lower() if sm else "",
                "power": power,
                "raw_power": pm.group(1) if pm else None,
                "prereq": unique_words(pref.group(1)) if pref else [],
                "file": f.name,
            }
    return comps


# --------------------------------------------------------------------------- #
# component slot templates + ship section templates
# --------------------------------------------------------------------------- #
def load_slot_templates() -> dict:
    out = {}
    folder = VANILLA / "common" / "component_slot_templates"
    for f in sorted(folder.glob("*.txt")):
        txt = read_text(f)
        for name, block in iter_named_blocks(txt, r"[A-Za-z0-9_]+"):
            sm = re.search(r"^\s*size\s*=\s*([A-Za-z0-9_]+)", block, re.M)
            cm = re.search(r"^\s*component\s*=\s*([A-Za-z0-9_]+)", block, re.M)
            if sm and cm:
                out[name] = {"size": sm.group(1).lower(), "component": cm.group(1).lower()}
    return out


def load_sections() -> dict:
    sections: dict[str, dict] = {}
    folder = VANILLA / "common" / "section_templates"
    for f in sorted(folder.glob("*.txt")):
        txt = read_text(f)
        for m in re.finditer(r"^ship_section_template\s*=\s*\{", txt, re.M):
            block, _ = parse_braced(txt, m.end() - 1)
            km = re.search(r'^\s*key\s*=\s*"([^"]+)"', block, re.M)
            sm = re.search(r"^\s*ship_size\s*=\s*([A-Za-z0-9_]+)", block, re.M)
            fm = re.search(r"^\s*fits_on_slot\s*=\s*([A-Za-z0-9_]+)", block, re.M)
            if not (km and sm and fm):
                continue
            weapons = []
            for cm in re.finditer(r"component_slot\s*=\s*\{", block):
                cblock, _ = parse_braced(block, cm.end() - 1)
                nm = re.search(r'^\s*name\s*=\s*"([^"]+)"', cblock, re.M)
                tm = re.search(r'^\s*template\s*=\s*"([^"]+)"', cblock, re.M)
                if nm and tm:
                    weapons.append((nm.group(1), tm.group(1)))
            util = []
            for key, prefix in (
                ("small_utility_slots", "SMALL_UTILITY"),
                ("medium_utility_slots", "MEDIUM_UTILITY"),
                ("large_utility_slots", "LARGE_UTILITY"),
                ("aux_utility_slots", "AUX_UTILITY"),
            ):
                um = re.search(r"^\s*" + key + r"\s*=\s*(\d+)", block, re.M)
                if um:
                    util.extend(f"{prefix}_{i}" for i in range(1, int(um.group(1)) + 1))
            sections[km.group(1)] = {
                "ship_size": sm.group(1),
                "fits_on_slot": fm.group(1),
                "weapons": weapons,
                "utility": util,
                "all_slots": [w[0] for w in weapons] + util,
            }
    return sections


# --------------------------------------------------------------------------- #
# buildings
# --------------------------------------------------------------------------- #
def _immediate_blocks(s: str):
    out = []
    i = 0
    while i < len(s):
        if s[i] == "{":
            blk, end = parse_braced(s, i)
            out.append(blk)
            i = end
        else:
            i += 1
    return out


_ENTRY_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*")


def _no_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        in_q = False
        cut = len(line)
        for i, ch in enumerate(line):
            if ch == '"' and (i == 0 or line[i - 1] != "\\"):
                in_q = not in_q
            elif ch == "#" and not in_q:
                cut = i
                break
        out.append(line[:cut])
    return "\n".join(out)


def _flat_entries(inner: str):
    """Yield top-level key/value pairs of a block body; nested blocks are skipped."""
    i, n = 0, len(inner)
    while i < n:
        m = _ENTRY_RE.search(inner, i)
        if not m:
            return
        key, j = m.group(1), m.end()
        while j < n and inner[j].isspace():
            j += 1
        if j < n and inner[j] == "{":
            _, i = parse_braced(inner, j)
            continue
        k = j
        while k < n and not inner[k].isspace():
            k += 1
        yield key, inner[j:k]
        i = k


_RING_YES = re.compile(r"has_ringworld_output_boost\s*=\s*yes")


def _parse_building_cost(resources_block: str, local: dict, global_vars: dict) -> dict:
    """Parse the `resources` block of a building into a cost dict.

    Two kinds of entries are conditional: `cost = { trigger = { ... } ... }`
    blocks and the `nomadic_cost_switcher*` inline scripts (which carry a
    TRIGGER parameter).  SAP only builds on standard (non-ringworld) colonies,
    so the ringworld variant (`has_ringworld_output_boost = yes`) is skipped
    and the default/normal branch is counted.
    """
    cost: dict[str, float] = {}
    rb = _immediate_blocks(_no_comments(resources_block))
    if not rb:
        return cost
    top = rb[0]

    def add(key, token):
        val = resolve_number(token, local, global_vars)
        if val is not None and val > 0:
            cost[key] = cost.get(key, 0.0) + val

    for cm in re.finditer(r"\bcost\s*=\s*\{", top):
        cblk, _ = parse_braced(top, cm.end() - 1)
        if _RING_YES.search(cblk):
            continue  # ringworld-only variant
        for k, v in _flat_entries(cblk[1:-1]):
            if k in ("trigger", "mult", "value"):
                continue
            add(k, v)
    for im in re.finditer(r"inline_script\s*=\s*\{", top):
        iblk, _ = parse_braced(top, im.end() - 1)
        if "nomadic_cost_switcher" not in iblk or _RING_YES.search(iblk):
            continue
        cm = re.search(r"\bCOST\s*=\s*(\S+)", iblk)
        rm = re.search(r"\bREGULAR_RESOURCE\s*=\s*(\w+)", iblk)
        if cm and rm:
            add(rm.group(1), cm.group(1))
    return cost


def _expand_path_inline_scripts(block: str) -> str:
    """Replace `inline_script = <path>` lines with common/inline_scripts/<path>.txt.

    Only the path form (no braces) is expanded; the `inline_script = { ... }`
    parameter form is left untouched.  Needed because e.g. the entropy-drinker
    lifecrypt buildings keep their `resources`/`prerequisites` in inline scripts.
    """
    def repl(m):
        p = VANILLA / "common" / "inline_scripts" / (m.group(1).strip() + ".txt")
        if not p.exists():
            return m.group(0)
        return read_text(p)
    return re.sub(r"(?m)^\s*inline_script\s*=\s*([A-Za-z0-9_/]+)\s*$", repl, block)


def load_buildings(global_vars: dict) -> dict:
    buildings: dict[str, dict] = {}
    folder = VANILLA / "common" / "buildings"
    for f in sorted(folder.glob("*.txt")):
        txt = read_text(f)
        local = {**global_vars, **local_vars_of(txt)}
        for name, block in iter_named_blocks(txt, r"building_[A-Za-z0-9_]+"):
            if name in buildings:
                continue
            block = _expand_path_inline_scripts(block)
            res = re.search(r"^\s*resources\s*=\s*\{", block, re.M)
            cost = _parse_building_cost(block[res.end() - 1 :], local, global_vars) if res else {}
            pref = re.search(r"prerequisites\s*=\s*\{([^}]*)\}", block, re.S)
            pl = re.search(r"planet_limit\s*=\s*(\d+)", block)
            bt = re.search(r"base_buildtime\s*=\s*([^\s#]+)", block)
            bt_val = resolve_number(bt.group(1), local, global_vars) if bt else None
            upkeep = {}
            if res:
                resources, _ = parse_braced(block, res.end()-1)
                for m in re.finditer(r"\bupkeep\s*=\s*\{", resources):
                    section, _ = parse_braced(resources, m.end()-1)
                    for key, token in re.findall(r"\b(rare_crystals|exotic_gases|volatile_motes)\s*=\s*([^\s#}]+)", section):
                        value = resolve_number(token, local, global_vars)
                        if value is not None and value > 0:
                            upkeep[key] = max(upkeep.get(key, 0), value)
            buildings[name] = {
                "rare_upkeep": upkeep,
                "cost": {k: int(round(v)) for k, v in cost.items() if v > 0},
                "prereq": unique_words(pref.group(1)) if pref else [],
                "planet_limit": int(pl.group(1)) if pl else None,
                "buildtime": bt_val,
                "file": f.name,
            }
    return buildings


# --------------------------------------------------------------------------- #
# ids: zones / districts / techs / hulls
# --------------------------------------------------------------------------- #
def load_id_set(folder: str, pattern: str) -> set:
    out = set()
    for f in sorted((VANILLA / folder).glob("*.txt")):
        txt = read_text(f)
        out.update(re.findall(pattern, txt, re.M))
    return out


def load_techs() -> set:
    techs = set()
    folder = VANILLA / "common" / "technology"
    for f in sorted(folder.glob("*.txt")):
        txt = read_text(f)
        techs.update(re.findall(r"^\s*(tech_[A-Za-z0-9_]+)\s*=\s*\{", txt, re.M))
        # allow the rare `technology = { ... }` wrapper with key = tech_x
        for m in re.finditer(r"\bkey\s*=\s*\"(tech_[A-Za-z0-9_]+)\"", txt):
            techs.add(m.group(1))
    return techs


def load_hull_prereqs(hull_names) -> dict:
    out = {}
    folder = VANILLA / "common" / "ship_sizes"
    for f in sorted(folder.glob("*.txt")):
        txt = read_text(f)
        for name in hull_names:
            m = re.search(r"^" + re.escape(name) + r"\s*=\s*\{", txt, re.M)
            if not m:
                continue
            block, _ = parse_braced(txt, m.end() - 1)
            pm = re.search(r"prerequisites\s*=\s*\{([^}]*)\}", block, re.S)
            out.setdefault(name, unique_words(pm.group(1)) if pm else [])
    return out


def load_localisation(lang: str) -> dict:
    """Read vanilla localisation names for the building/district/zone ids.

    Used for human-readable progress lines in events and generated docs.
    Returns {key: display text} with first definition winning.
    """
    out: dict[str, str] = {}
    folder = VANILLA / "localisation" / lang
    for f in sorted(folder.glob("*.yml")):
        txt = read_text(f)
        for line in txt.splitlines():
            m = re.match(r'^\s*([A-Za-z0-9_.]+):\d*\s*"(.*)"\s*$', line)
            if not m:
                continue
            key = m.group(1)
            if key.startswith(("building_", "district_", "zone_")):
                out.setdefault(key, m.group(2))
    return out


def load_all() -> dict:
    global_vars = load_vars()
    return {
        "vars": global_vars,
        "components": load_components(global_vars),
        "slot_templates": load_slot_templates(),
        "sections": load_sections(),
        "buildings": load_buildings(global_vars),
        "zones": load_id_set("common/zones", r"^(zone_[A-Za-z0-9_]+)\s*=\s*\{"),
        "districts": load_id_set("common/districts", r"^(district_[A-Za-z0-9_]+)\s*=\s*\{"),
        "techs": load_techs(),
        "hull_prereqs": load_hull_prereqs(
            ["corvette", "frigate", "destroyer", "cruiser", "battleship", "titan"]
        ),
    }


if __name__ == "__main__":
    data = load_all()
    print("components:", len(data["components"]))
    print("sections:", len(data["sections"]))
    print("buildings:", len(data["buildings"]))
    print("zones:", len(data["zones"]), "districts:", len(data["districts"]))
    print("techs:", len(data["techs"]))
    print("hull prereqs:", data["hull_prereqs"])
    for k in ("CORVETTE_ZERO_POINT_REACTOR", "CRUISER_ZERO_POINT_REACTOR",
              "BATTLESHIP_ZERO_POINT_REACTOR", "TITAN_ZERO_POINT_REACTOR",
              "STRIKE_CRAFT_HANGAR_3", "SMALL_CRYSTAL_ARMOR_2", "FIRE_CONTROL_1"):
        print(k, data["components"].get(k))
