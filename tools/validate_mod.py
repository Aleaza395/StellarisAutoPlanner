#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent static validator for the generated Stellaris Auto Planner mod.

It re-parses the generated files (it does not trust the generator's in-memory
structures) and checks:
  * brace balance and basic structure of every script file
  * every building / district / zone / tech / section / component id exists in
    the installed vanilla 4.6.2 data
  * every SAP scripted effect / trigger call is defined and gets its macro
    parameters
  * every global ship design is complete, slot-correct, tech-valid and powered
  * every decision / event / design / event-option localisation key exists in
    both simplified Chinese and English
  * descriptor and on_action wiring
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
MOD = ROOT / "mod" / "StellarisAutoPlanner"
sys.path.insert(0, str(TOOLS))
import vanilla_data as vd

ERRORS = []
WARNINGS = []


def err(msg):
    ERRORS.append(msg)


def warn(msg):
    WARNINGS.append(msg)


# --------------------------------------------------------------------------- #
# generic helpers
# --------------------------------------------------------------------------- #
def strip_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        in_str = False
        esc = False
        cut = len(line)
        for i, ch in enumerate(line):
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
                    cut = i
                    break
        out.append(line[:cut])
    return "\n".join(out)


def check_braces(path: Path, text: str):
    depth = 0
    in_str = False
    esc = False
    line = 1
    for ch in text:
        if ch == "\n":
            line += 1
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                err(f"{path}: extra closing brace at line {line}")
                return
    if depth != 0:
        err(f"{path}: unbalanced braces (depth {depth} at EOF)")
    if in_str:
        err(f"{path}: unterminated string")


def parse_block(text: str, start: int):
    assert text[start] == "{"
    depth = 0
    i = start
    in_str = False
    esc = False
    while i < len(text):
        ch = text[i]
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
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start : i + 1], i + 1
        i += 1
    raise ValueError("unbalanced block")


def top_level_defs(paths, pattern):
    out = {}
    where = {}
    for p in paths:
        txt = strip_comments(vd.read_text(p))
        for m in re.finditer(pattern, txt, re.M):
            name = m.group(1)
            block, _ = parse_block(txt, txt.index("{", m.start()))
            if name in out:
                err(f"duplicate definition {name}: {where[name]} and {p}")
            out[name] = block
            where[name] = p
    return out


# --------------------------------------------------------------------------- #
# load mod files
# --------------------------------------------------------------------------- #
def mod_script_files():
    files = []
    for sub in ("common", "events"):
        files += sorted((MOD / sub).rglob("*.txt"))
    return files


def main():
    data = vd.load_all()
    comps = data["components"]
    sections = data["sections"]
    slot_templates = data["slot_templates"]
    techs = data["techs"]
    buildings = data["buildings"]
    zones = data["zones"]
    districts = data["districts"]

    script_files = mod_script_files()
    if not script_files:
        err("no script files found under mod/StellarisAutoPlanner")
        return finish()

    # 1. braces
    cleaned = {}
    for p in script_files:
        raw = vd.read_text(p)
        cleaned[p] = strip_comments(raw)
        check_braces(p, cleaned[p])

    # 2. collect definitions
    effects = top_level_defs(
        sorted((MOD / "common" / "scripted_effects").glob("*.txt")),
        r"^(sap_[A-Za-z0-9_]+)\s*=\s*\{",
    )
    triggers = top_level_defs(
        sorted((MOD / "common" / "scripted_triggers").glob("*.txt")),
        r"^(sap_[A-Za-z0-9_]+)\s*=\s*\{",
    )
    decisions = top_level_defs(
        sorted((MOD / "common" / "decisions").glob("*.txt")),
        r"^(decision_[A-Za-z0-9_]+)\s*=\s*\{",
    )
    events = {}
    event_scopes = {}
    for p in sorted((MOD / "events").glob("*.txt")):
        txt = cleaned[p]
        for m in re.finditer(r"^(planet_event|country_event|carrier_event)\s*=\s*\{", txt, re.M):
            block, _ = parse_block(txt, txt.index("{", m.start()))
            idm = re.search(r"^\s*id\s*=\s*([A-Za-z0-9_.]+)", block, re.M)
            if not idm:
                err(f"{p}: event without id")
                continue
            eid = idm.group(1)
            if eid in events:
                err(f"duplicate event id {eid}")
            events[eid] = block
            event_scopes[eid] = m.group(1)

    design_blocks = []
    p = MOD / "common" / "global_ship_designs" / "sap_ship_designs.txt"
    dtxt = cleaned[p]
    for m in re.finditer(r"^ship_design\s*=\s*\{", dtxt, re.M):
        block, _ = parse_block(dtxt, dtxt.index("{", m.start()))
        design_blocks.append(block)

    # 3. macro parameters on scripted effects
    effect_params = {}
    for name, block in effects.items():
        effect_params[name] = set(re.findall(r"\$([A-Z][A-Z0-9_]*)\$", block))
    trigger_params = {}
    for name, block in triggers.items():
        trigger_params[name] = set(re.findall(r"\$([A-Z][A-Z0-9_]*)\$", block))
        if trigger_params[name]:
            err(f"trigger {name} unexpectedly uses macro parameters: {sorted(trigger_params[name])}")

    def call_params(block: str):
        inner = block[1:-1]
        # remove nested blocks
        flat = []
        i = 0
        while i < len(inner):
            if inner[i] == "{":
                _, end = parse_block(inner, i)
                i = end
            else:
                flat.append(inner[i])
                i += 1
        text = "".join(flat)
        return {m.group(1): m.group(2) for m in re.finditer(r"\b([A-Z][A-Z0-9_]*)\s*=\s*([^\s{}]+)", text)}

    # 4. scan every script file for sap_* calls (skip top-level definitions)
    call_re = re.compile(
        r"(sap_[a-z0-9_]+)\s*=\s*(yes|no|\{)|(sap_[a-z0-9_]+)\s*=\s*(yes|no|\{)"
    )
    # simpler: iterate all matches of name = yes|no|{ and ignore ones at column 0
    call_re = re.compile(r"(sap_[a-z0-9_]+)\s*=\s*(yes|no|\{)")
    used_effects, used_triggers = set(), set()
    for p in script_files:
        txt = cleaned[p]
        for m in call_re.finditer(txt):
            if m.start() == 0 or txt[m.start() - 1] not in " \t":
                # top-level definition line, or a prefixed identifier such as decision_sap_...
                continue
            name = m.group(1)
            val = m.group(2)
            line_no = txt.count("\n", 0, m.start()) + 1
            if name in effect_params:
                used_effects.add(name)
                if val == "{":
                    block, _ = parse_block(txt, txt.index("{", m.start()))
                    got = set(call_params(block))
                    exp = effect_params[name]
                    if got != exp:
                        err(f"{p.name}:{line_no}: call {name} params {sorted(got)} != expected {sorted(exp)}")
                else:
                    if effect_params[name]:
                        err(f"{p.name}:{line_no}: call {name} = {val} misses params {sorted(effect_params[name])}")
            elif name in trigger_params:
                used_triggers.add(name)
                if val not in ("yes", "no"):
                    err(f"{p.name}:{line_no}: trigger {name} called with {val}")
            else:
                err(f"{p.name}:{line_no}: undefined SAP effect/trigger call: {name}")

    for name in effect_params:
        if name not in used_effects:
            warn(f"scripted effect {name} is never called")
    for name in trigger_params:
        if name not in used_triggers:
            warn(f"scripted trigger {name} is never used")

    # 5. vanilla ids in mod script files
    def scan_ids(pattern, valid_set, label, skip_names=()):
        seen = set()
        for p in script_files:
            txt = cleaned[p]
            for m in re.finditer(pattern, txt):
                tok = m.group(1)
                if tok in seen or tok in skip_names:
                    continue
                seen.add(tok)
                if tok not in valid_set:
                    err(f"{p.name}: unknown {label} id: {tok}")

    scan_ids(r"\b(building_[A-Za-z0-9_]+)\b", buildings, "building")
    scan_ids(r"\b(district_[A-Za-z0-9_]+)\b", districts, "district")
    scan_ids(r"\b(zone_[A-Za-z0-9_]+)\b", zones, "zone")
    scan_ids(r"has_technology\s*=\s*([A-Za-z0-9_]+)", techs, "technology")

    # 6. validate global ship designs independently
    design_names = []
    for block in design_blocks:
        nm = re.search(r'^\s*name\s*=\s*"([^"]+)"', block, re.M)
        sz = re.search(r"^\s*ship_size\s*=\s*([A-Za-z0-9_]+)", block, re.M)
        if not nm or not sz:
            err("ship_design missing name or ship_size")
            continue
        name, ship_size = nm.group(1), sz.group(1)
        design_names.append(name)
        if name in design_names[:-1]:
            err(f"duplicate design name {name}")
        if ship_size not in data["hull_prereqs"]:
            err(f"{name}: unknown ship_size {ship_size}")
        # sections
        sec_blocks = []
        for sm in re.finditer(r"^\s*section\s*=\s*\{", block, re.M):
            sb, _ = parse_block(block, block.index("{", sm.start()))
            sec_blocks.append(sb)
        covered_slots = 0
        power = 0.0
        reactor_cap = None
        tech_needed = set(data["hull_prereqs"].get(ship_size, []))
        for sb in sec_blocks:
            tm = re.search(r'^\s*template\s*=\s*"([^"]+)"', sb, re.M)
            slm = re.search(r'^\s*slot\s*=\s*"?([A-Za-z0-9_]+)"?', sb, re.M)
            if not tm or not slm:
                err(f"{name}: section missing template/slot")
                continue
            tmpl, slot = tm.group(1), slm.group(1)
            sec = sections.get(tmpl)
            if not sec:
                err(f"{name}: unknown section template {tmpl}")
                continue
            if sec["ship_size"] != ship_size or sec["fits_on_slot"] != slot:
                err(f"{name}: section {tmpl} does not fit {ship_size}/{slot}")
            comps_in = {}
            for cm in re.finditer(r"^\s*component\s*=\s*\{", sb, re.M):
                cb, _ = parse_block(sb, sb.index("{", cm.start()))
                csm = re.search(r'^\s*slot\s*=\s*"([^"]+)"', cb, re.M)
                ctm = re.search(r'^\s*template\s*=\s*"([^"]+)"', cb, re.M)
                if not csm or not ctm:
                    err(f"{name}:{tmpl}: component missing slot/template")
                    continue
                comps_in[csm.group(1)] = ctm.group(1)
            expected = set(sec["all_slots"])
            if set(comps_in) != expected:
                err(f"{name}:{tmpl}: component slots {sorted(set(comps_in) ^ expected)} mismatch")
            weapon_map = dict(sec["weapons"])
            for sname, ckey in comps_in.items():
                comp = comps.get(ckey)
                if not comp:
                    err(f"{name}: unknown component template {ckey}")
                    continue
                if sname in weapon_map:
                    st = slot_templates.get(weapon_map[sname])
                    if not st:
                        err(f"{name}: unknown slot template {weapon_map[sname]}")
                        continue
                    if comp["size"] != st["size"]:
                        err(f"{name}: {ckey} size {comp['size']} != {weapon_map[sname]} size {st['size']}")
                    want_kind = "strike_craft" if st["component"] == "strike_craft" else "weapon"
                    if comp["kind"] != want_kind:
                        err(f"{name}: {ckey} kind {comp['kind']} != {want_kind} for {sname}")
                else:
                    prefix = sname.split("_")[0]
                    exp_size = {"SMALL": "small", "MEDIUM": "medium", "LARGE": "large", "AUX": "aux"}.get(prefix)
                    if exp_size is None:
                        err(f"{name}: unknown utility slot {sname}")
                    elif comp["kind"] != "utility" or comp["size"] != exp_size:
                        err(f"{name}: {ckey} ({comp['kind']}/{comp['size']}) invalid for {sname}")
                tech_needed.update(comp["prereq"])
                pw = comp["power"] if comp["power"] is not None else 0.0
                power += pw
            covered_slots += len(expected)
        reqs = re.findall(r'required_component\s*=\s*"([^"]+)"', block)
        if not reqs:
            err(f"{name}: no required components")
        for rkey in reqs:
            comp = comps.get(rkey)
            if not comp:
                err(f"{name}: unknown required component {rkey}")
                continue
            tech_needed.update(comp["prereq"])
            pw = comp["power"] if comp["power"] is not None else 0.0
            power += pw
            if rkey.endswith("_REACTOR"):
                reactor_cap = pw
        if reactor_cap is None:
            err(f"{name}: no reactor")
        elif power < 0:
            err(f"{name}: reactor power deficit {power}")
        missing_tech = sorted(t for t in tech_needed if t not in techs)
        if missing_tech:
            err(f"{name}: unknown technologies {missing_tech}")
        if len(tech_needed) < 2:
            warn(f"{name}: suspiciously few tech requirements {sorted(tech_needed)}")
    # every design in the design file has a loc name both languages
    loc_zh, loc_en = load_locs()
    for n in design_names:
        if n not in loc_zh:
            err(f"design {n} missing Chinese loc")
        if n not in loc_en:
            err(f"design {n} missing English loc")

    # 7. decisions / events / localisation
    for did, block in decisions.items():
        for field in ("potential", "allow", "effect"):
            if not re.search(r"^\s*" + field + r"\s*=\s*\{", block, re.M):
                err(f"decision {did} lacks {field}")
        if did not in loc_zh or did + "_desc" not in loc_zh:
            err(f"decision {did} missing zh loc name/desc")
        if did not in loc_en or did + "_desc" not in loc_en:
            err(f"decision {did} missing en loc name/desc")
        # referenced loc is only the decision id + _desc
    for eid, block in events.items():
        if re.search(r"^\s*hide_window\s*=\s*yes", block, re.M):
            continue  # hidden driver event
        if (eid + ".name") not in loc_zh:
            err(f"event {eid} missing zh loc name")
        if (eid + ".name") not in loc_en:
            err(f"event {eid} missing en loc name")
        # title
        for m in re.finditer(r"^\s*title\s*=\s*([^\s{]+)", block, re.M):
            key = m.group(1).strip('"')
            if key not in loc_zh:
                err(f"event {eid}: zh loc missing title key {key}")
            if key not in loc_en:
                err(f"event {eid}: en loc missing title key {key}")
        # plain desc / option name / text / option trigger names
        for m in re.finditer(r"\b(?:desc|text|name)\s*=\s*([A-Za-z0-9_.]+)(?=\s|$)", block, re.M):
            key = m.group(1)
            if key in ("yes", "no", "ROOT", "FROM"):
                continue
            if key not in loc_zh:
                err(f"event {eid}: zh loc missing key {key}")
            if key not in loc_en:
                err(f"event {eid}: en loc missing key {key}")
        # option name inline: option = { name = KEY ... }
        for m in re.finditer(r"\boption\s*=\s*\{", block):
            ob, _ = parse_block(block, block.index("{", m.start()))
            nm = re.search(r"\bname\s*=\s*([A-Za-z0-9_.]+)", ob)
            if not nm:
                err(f"event {eid}: option without name")
                continue
            key = nm.group(1)
            if key not in loc_zh:
                err(f"event {eid}: zh loc missing option name {key}")
            if key not in loc_en:
                err(f"event {eid}: en loc missing option name {key}")
    # loc sets symmetric
    only_zh = sorted(set(loc_zh) - set(loc_en))
    only_en = sorted(set(loc_en) - set(loc_zh))
    if only_zh:
        err(f"loc keys only in zh: {only_zh[:20]}")
    if only_en:
        err(f"loc keys only in en: {only_en[:20]}")

    # 8. event references from decisions/effects exist
    all_event_ids = set(events)
    for p in script_files:
        for m in re.finditer(r"(?:planet_event|country_event)\s*=\s*\{\s*id\s*=\s*([A-Za-z0-9_.]+)", cleaned[p]):
            if m.group(1) not in all_event_ids:
                err(f"{p.name}: fired event {m.group(1)} not defined")

    # 9. on_actions
    oa = cleaned[MOD / "common" / "on_actions" / "sap_on_actions.txt"]
    if "on_monthly_pulse_country" not in oa:
        err("on_actions does not hook on_monthly_pulse_country")
    for m in re.finditer(r"\bsap\.[A-Za-z0-9_.]+", oa):
        if m.group(0) not in all_event_ids:
            err(f"on_actions references undefined event {m.group(0)}")

    # 10. descriptors
    for path, want_path in ((MOD / "descriptor.mod", False), (ROOT / "mod" / "StellarisAutoPlanner.mod", True)):
        if not path.exists():
            err(f"missing descriptor {path}")
            continue
        txt = vd.read_text(path)
        if 'supported_version="v4.6.*"' not in txt:
            err(f"{path}: supported_version is not v4.6.*")
        if want_path and 'path="mod/StellarisAutoPlanner"' not in txt:
            err(f"{path}: missing relative path entry")

    # 11. event scope consistency for fired events
    for p in script_files:
        txt = cleaned[p]
        for m in re.finditer(r"planet_event\s*=\s*\{\s*id\s*=\s*([A-Za-z0-9_.]+)", txt):
            eid = m.group(1)
            if eid in event_scopes and event_scopes[eid] != "planet_event":
                err(f"{p.name}: planet_event fires {eid} which is a {event_scopes[eid]}")
        for m in re.finditer(r"country_event\s*=\s*\{\s*id\s*=\s*([A-Za-z0-9_.]+)", txt):
            eid = m.group(1)
            if eid in event_scopes and event_scopes[eid] != "country_event":
                err(f"{p.name}: country_event fires {eid} which is a {event_scopes[eid]}")

    # 12. design loc keys in event/decision files are not needed, just check count
    print(f"script files: {len(script_files)}")
    print(f"scripted effects: {len(effects)}, scripted triggers: {len(triggers)}, decisions: {len(decisions)}, events: {len(events)}")
    print(f"ship designs: {len(design_blocks)}")
    print(f"loc keys: zh={len(loc_zh)} en={len(loc_en)}")
    return finish()


def load_locs():
    def parse(path):
        out = {}
        raw = vd.read_text(path)
        for ln, line in enumerate(raw.splitlines(), 1):
            if not line.strip() or line.strip().startswith("l_") or line.strip().startswith("#"):
                continue
            m = re.match(r'^\s*([A-Za-z0-9_.]+):\d*\s*"(.*)"\s*$', line)
            if not m:
                err(f"{path.name}:{ln}: malformed loc line: {line[:80]}")
                continue
            key, val = m.group(1), m.group(2)
            if key in out:
                err(f"{path.name}: duplicate loc key {key}")
            # unescaped inner double quotes would have broken the regex above
            out[key] = val
        return out

    return parse(MOD / "localisation" / "simp_chinese" / "sap_l_simp_chinese.yml"), parse(
        MOD / "localisation" / "english" / "sap_l_english.yml"
    )


def finish():
    print()
    if WARNINGS:
        print(f"WARNINGS ({len(WARNINGS)}):")
        for w in WARNINGS[:40]:
            print("  -", w)
    if ERRORS:
        print(f"ERRORS ({len(ERRORS)}):")
        for e in ERRORS[:80]:
            print("  -", e)
        return 1
    print("VALIDATION PASSED - 0 errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
