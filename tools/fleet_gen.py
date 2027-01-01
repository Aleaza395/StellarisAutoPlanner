#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate and emit the fleet-design half of the SAP mod."""
from __future__ import annotations

import math

from design_specs import DESIGNS, ROLE_ORDER


def _safe_div(a, b):
    return a / b if b else 0.0


def validate_designs(data: dict) -> dict:
    comps = data["components"]
    sections = data["sections"]
    slot_templates = data["slot_templates"]
    techs = data["techs"]
    hulls = data["hull_prereqs"]

    errors: list[str] = []
    warnings: list[str] = []
    out: dict[str, dict] = {}

    for role in ROLE_ORDER:
        spec = DESIGNS[role]
        hull = spec["ship_size"]
        if hull not in hulls:
            errors.append(f"{role}: unknown hull {hull}")
            continue
        hull_techs = hulls[hull]
        out[role] = {"levels": {}}
        tiers = dict(spec["levels"])
        # Internal key 4 is the alternative tier III, never a higher tier.
        tiers[4] = {**tiers[3], "required": [
            k.replace("_SAPIENT", "_AUTONOMOUS") for k in tiers[3]["required"]
        ]}
        for level, tier in sorted(tiers.items()):
            name = f"SAP_{role.upper()}_T" + ("3_GESTALT" if level == 4 else str(level))
            techset = set(hull_techs)
            power = 0.0
            reactor_cap = None
            used_sections = []
            for tmpl, slot, cmap in tier["sections"]:
                sec = sections.get(tmpl)
                if not sec:
                    errors.append(f"{name}: section {tmpl} not found")
                    continue
                if sec["ship_size"] != hull:
                    errors.append(f"{name}: section {tmpl} is for {sec['ship_size']}, not {hull}")
                if sec["fits_on_slot"] != slot:
                    errors.append(f"{name}: section {tmpl} fits {sec['fits_on_slot']}, not {slot}")
                expected = set(sec["all_slots"])
                got = set(cmap)
                if expected - got:
                    errors.append(f"{name}: section {tmpl} missing slots {sorted(expected - got)}")
                if got - expected:
                    errors.append(f"{name}: section {tmpl} has unknown slots {sorted(got - expected)}")
                ordered = []
                for wname, stmpl in sec["weapons"]:
                    if wname not in cmap:
                        continue
                    ckey = cmap[wname]
                    comp = comps.get(ckey)
                    if not comp:
                        errors.append(f"{name}: component {ckey} not found ({wname})")
                        continue
                    st = slot_templates.get(stmpl)
                    if not st:
                        errors.append(f"{name}: slot template {stmpl} not found ({tmpl}.{wname})")
                        continue
                    if comp["size"] != st["size"]:
                        errors.append(
                            f"{name}: {ckey} size {comp['size']} != slot {wname}({stmpl}) size {st['size']}"
                        )
                    ok_kind = (
                        comp["kind"] == "strike_craft"
                        if st["component"] == "strike_craft"
                        else comp["kind"] == "weapon"
                    )
                    if not ok_kind:
                        errors.append(
                            f"{name}: {ckey} kind {comp['kind']} invalid for {wname}({stmpl}, {st['component']})"
                        )
                    ordered.append((wname, ckey))
                    techset.update(comp["prereq"])
                    pw = comp["power"]
                    if pw is None:
                        if comp["kind"] == "weapon":
                            pw = 0.0
                        else:
                            errors.append(f"{name}: no power value for {ckey}")
                            pw = 0.0
                    power += pw
                for sname in sec["utility"]:
                    if sname not in cmap:
                        continue
                    ckey = cmap[sname]
                    comp = comps.get(ckey)
                    if not comp:
                        errors.append(f"{name}: component {ckey} not found ({sname})")
                        continue
                    prefix = sname.split("_")[0]
                    exp_size = {"SMALL": "small", "MEDIUM": "medium", "LARGE": "large", "AUX": "aux"}[prefix]
                    if comp["kind"] != "utility" or comp["size"] != exp_size:
                        errors.append(
                            f"{name}: {ckey} kind/size {comp['kind']}/{comp['size']} invalid for {sname} ({exp_size})"
                        )
                    ordered.append((sname, ckey))
                    techset.update(comp["prereq"])
                    pw = comp["power"]
                    if pw is None:
                        pw = 0.0
                    power += pw
                used_sections.append((tmpl, slot, ordered))
            # required core components
            for rkey in tier["required"]:
                comp = comps.get(rkey)
                if not comp:
                    errors.append(f"{name}: required component {rkey} not found")
                    continue
                techset.update(comp["prereq"])
                pw = comp["power"]
                if pw is None:
                    pw = 0.0
                power += pw
                if rkey.endswith("_REACTOR"):
                    reactor_cap = pw
            if reactor_cap is None:
                errors.append(f"{name}: no reactor in required components")
            elif power < 0:
                errors.append(f"{name}: power deficit {power:.0f} (reactor {reactor_cap:.0f})")
            elif reactor_cap and power < reactor_cap * 0.02:
                warnings.append(f"{name}: power margin under 2% (left {power:.0f} of {reactor_cap:.0f})")
            bad_techs = sorted(t for t in techset if t not in techs)
            if bad_techs:
                errors.append(f"{name}: unknown tech ids {bad_techs}")
            out[role]["levels"][level] = {
                "name": name,
                "ship_size": hull,
                "sections": used_sections,
                "required": list(tier["required"]),
                "techs": sorted(techset),
                "power": power,
                "reactor_cap": reactor_cap,
            }
    return {"roles": out, "errors": errors, "warnings": warnings}


def emit_global_designs(roles: dict) -> str:
    lines = [
        "############################################################",
        "# Stellaris Auto Planner - fleet designs (generated file)  #",
        "# Every design below is validated against vanilla 4.6.2.   #",
        "############################################################",
        "",
    ]
    for role in ROLE_ORDER:
        if role not in roles:
            continue
        spec = DESIGNS[role]
        lines.append("# " + "-" * 72)
        lines.append(f"# {spec['label_en']} / {spec['label_zh']}")
        lines.append("# " + "-" * 72)
        for level in sorted(roles[role]["levels"]):
            d = roles[role]["levels"][level]
            lines.append("ship_design = {")
            lines.append(f'\tname = "{d["name"]}"')
            lines.append(f"\tship_size = {d['ship_size']}")
            for tmpl, slot, ordered in d["sections"]:
                lines.append("\tsection = {")
                lines.append(f'\t\ttemplate = "{tmpl}"')
                lines.append(f'\t\tslot = "{slot}"')
                for sname, ckey in ordered:
                    lines.append("\t\tcomponent = {")
                    lines.append(f'\t\t\tslot = "{sname}"')
                    lines.append(f'\t\t\ttemplate = "{ckey}"')
                    lines.append("\t\t}")
                lines.append("\t}")
            for rkey in d["required"]:
                lines.append(f'\trequired_component = "{rkey}"')
            lines.append("}")
            lines.append("")
    return "\n".join(lines)


def emit_fleet_triggers(roles: dict) -> str:
    lines = [
        "############################################################",
        "# Stellaris Auto Planner - fleet design tech gates         #",
        "############################################################",
        "",
    ]
    for role in ROLE_ORDER:
        if role not in roles:
            continue
        levels = roles[role]["levels"]
        for level in sorted(levels):
            d = levels[level]
            lines.append(f"sap_design_{role}_t{level}_ok = {{")
            if level in (3, 4):
                lines.append("\tis_gestalt = " + ("yes" if level == 4 else "no"))
            for t in d["techs"]:
                lines.append(f"\thas_technology = {t}")
            lines.append("}")
            lines.append("")
        lines.append(f"sap_design_{role}_available = {{")
        lines.append("\tOR = {")
        for level in sorted(levels):
            lines.append(f"\t\tsap_design_{role}_t{level}_ok = yes")
        lines.append("\t}")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def emit_fleet_effects(roles: dict) -> str:
    lines = [
        "############################################################",
        "# Stellaris Auto Planner - fleet design creation           #",
        "############################################################",
        "",
    ]
    # Design identity: 4.6.2 `set_design_flag` does not stay on the created
    # design (the flag ends up as a global flag and matches every design), so
    # the role is tracked with (a) a country variable holding the tier that
    # was built and (b) a global event target saved from `last_created_design`
    # right after the design is created.  The target is the only handle used
    # for removal, so rebuilding never touches other designs.
    for role in ROLE_ORDER:
        if role not in roles:
            continue
        levels = sorted(roles[role]["levels"], reverse=True)
        tgt = f"sap_design_tgt_{role}"
        lines.append(f"# Remove the design previously built for role: {role}")
        lines.append(f"sap_remove_design_{role} = {{")
        lines.append("\tif = {")
        lines.append(f"\t\tlimit = {{ exists = event_target:{tgt} }}")
        lines.append("\t\tif = {")
        lines.append(
            f"\t\t\tlimit = {{ any_owned_design = {{ is_same_value = event_target:{tgt} }} }}"
        )
        lines.append(f"\t\t\tremove_ship_design = event_target:{tgt}")
        lines.append("\t\t}")
        lines.append(f"\t\tclear_global_event_target = {tgt}")
        lines.append("\t}")
        lines.append("}")
        lines.append("")
        for level in sorted(roles[role]["levels"]):
            d = roles[role]["levels"][level]
            lines.append(f"sap_add_design_{role}_t{level} = {{")
            lines.append(f'\tcreate_ship_design = {{ design = "{d["name"]}" }}')
            lines.append("\tlast_created_design = {")
            lines.append("\t\tset_auto_upgrade_components = yes")
            lines.append("\t}")
            lines.append("\tadd_ship_design = last_created_design")
            lines.append("\tlast_created_design = {")
            lines.append(f"\t\tsave_global_event_target_as = {tgt}")
            lines.append("\t}")
            lines.append(f"\tset_variable = {{ which = sap_design_level_{role} value = {level} }}")
            lines.append("}")
            lines.append("")
        lines.append("# Refresh the best tier currently unlocked by technology")
        lines.append(f"sap_build_design_{role} = {{")
        first = True
        for level in levels:
            kw = "if" if first else "else_if"
            first = False
            lines.append(f"\t{kw} = {{")
            lines.append(f"\t\tlimit = {{ sap_design_{role}_t{level}_ok = yes }}")
            lines.append(f"\t\tsap_remove_design_{role} = yes")
            lines.append(f"\t\tsap_add_design_{role}_t{level} = yes")
            lines.append("\t}")
        lines.append("}")
        lines.append("")
    # refresh all
    lines.append("sap_refresh_all_designs = {")
    for role in ROLE_ORDER:
        if role in roles:
            lines.append(f"\tsap_build_design_{role} = yes")
    lines.append("}")
    lines.append("")
    # Auto-follow technology: rebuild a role only when the best tier it can
    # get differs from the tier recorded when its design was built, or when
    # the recorded design target no longer points at an owned design.
    lines.append("sap_auto_refresh_designs = {")
    for role in ROLE_ORDER:
        if role not in roles:
            continue
        levels = sorted(roles[role]["levels"], reverse=True)
        tgt = f"sap_design_tgt_{role}"
        for i, level in enumerate(levels):
            kw = "if" if i == 0 else "else_if"
            lines.append(f"\t{kw} = {{")
            lines.append(f"\t\tlimit = {{ sap_design_{role}_t{level}_ok = yes }}")
            lines.append("\t\tif = {")
            lines.append(
                f"\t\t\tlimit = {{ OR = {{ NOT = {{ check_variable = {{ which = sap_design_level_{role} value = {level} }} }} NOT = {{ exists = event_target:{tgt} }} }} }}"
            )
            lines.append(f"\t\t\t\tsap_build_design_{role} = yes")
            lines.append("\t\t}")
            lines.append("\t\telse_if = {")
            lines.append(
                f"\t\t\tlimit = {{ NOT = {{ any_owned_design = {{ is_same_value = event_target:{tgt} }} }} }}"
            )
            lines.append(f"\t\t\tsap_build_design_{role} = yes")
            lines.append("\t\t}")
            lines.append("\t}")
    lines.append("}")
    lines.append("")
    lines.append("sap_toggle_auto_design = {")
    lines.append("\tif = {")
    lines.append("\t\tlimit = { has_country_flag = sap_no_auto_design }")
    lines.append("\t\tremove_country_flag = sap_no_auto_design")
    # Turning automatic updates back on should also fill missing designs now.
    # Previously the toggle only changed the flag, so the player had to wait
    # for the next technology event before any design was created.
    lines.append("\t\tsap_auto_refresh_designs = yes")
    lines.append("\t}")
    lines.append("\telse = {")
    lines.append("\t\tset_country_flag = sap_no_auto_design")
    lines.append("\t}")
    lines.append("\tcountry_event = { id = sap.31 }")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def emit_fleet_decisions(roles: dict) -> str:
    lines = [
        "############################################################",
        "# Stellaris Auto Planner - fleet design decisions          #",
        "# Shown on the capital planet only (planet decisions).     #",
        "############################################################",
        "",
    ]
    for role in ROLE_ORDER:
        if role not in roles:
            continue
        did = f"decision_sap_design_{role}"
        lines.append(f"{did} = {{")
        lines.append("\towned_planets_only = yes")
        lines.append("\ticon = decision_federation_fleet")
        lines.append("\tsound = event_administrative_work")
        lines.append("\tpotential = {")
        lines.append("\t\tis_capital = yes")
        lines.append("\t\towner = {")
        lines.append("\t\t\tis_ai = no")
        lines.append("\t\t\tis_wilderness_empire = no")
        lines.append("\t\t\tcountry_uses_bio_ships = no")
        lines.append("\t\t}")
        lines.append("\t}")
        lines.append("\tallow = {")
        lines.append(f"\t\towner = {{ sap_design_{role}_available = yes }}")
        lines.append("\t}")
        lines.append("\teffect = {")
        lines.append(f"\t\towner = {{ sap_build_design_{role} = yes }}")
        lines.append("\t}")
        lines.append("\tai_weight = {")
        lines.append("\t\tweight = 0")
        lines.append("\t}")
        lines.append("}")
        lines.append("")
    # refresh all
    lines += [
        "decision_sap_refresh_all_designs = {",
        "\towned_planets_only = yes",
        "\ticon = decision_ship_in_orbit",
        "\tsound = event_administrative_work",
        "\timportant = yes",
        "\tpotential = {",
        "\t\tis_capital = yes",
        "\t\towner = {",
        "\t\t\tis_ai = no",
        "\t\t\tis_wilderness_empire = no",
        "\t\t\tcountry_uses_bio_ships = no",
        "\t\t}",
        "\t}",
        "\tallow = { always = yes }",
        "\teffect = {",
        "\t\towner = { sap_refresh_all_designs = yes }",
        "\t}",
        "\tai_weight = { weight = 0 }",
        "}",
        "",
        "decision_sap_fleet_advice = {",
        "\towned_planets_only = yes",
        "\ticon = decision_federation_fleet",
        "\tsound = event_administrative_work",
        "\tpotential = {",
        "\t\tis_capital = yes",
        "\t\towner = {",
        "\t\t\tis_ai = no",
        "\t\t\tis_wilderness_empire = no",
        "\t\t\tcountry_uses_bio_ships = no",
        "\t\t}",
        "\t}",
        "\tallow = { always = yes }",
        "\teffect = {",
        "\t\towner = { country_event = { id = sap.30 } }",
        "\t}",
        "\tai_weight = { weight = 0 }",
        "}",
        "",
        "decision_sap_auto_design = {",
        "\towned_planets_only = yes",
        "\ticon = decision_ship_in_orbit",
        "\tsound = event_administrative_work",
        "\tpotential = {",
        "\t\tis_capital = yes",
        "\t\towner = {",
        "\t\t\tis_ai = no",
        "\t\t\tis_wilderness_empire = no",
        "\t\t\tcountry_uses_bio_ships = no",
        "\t\t}",
        "\t}",
        "\tallow = { always = yes }",
        "\teffect = {",
        "\t\towner = { sap_toggle_auto_design = yes }",
        "\t}",
        "\tai_weight = { weight = 0 }",
        "}",
        "",
    ]
    return "\n".join(lines)


FLEET_ADVICE_EVENT = """
# Fleet composition advisor (triggered by decision_sap_fleet_advice)
country_event = {
	id = sap.30
	picture = GFX_evt_star_chart
	title = sap.30.name
	desc = sap.30.desc
	desc = {
		trigger = { NOT = { has_technology = tech_cruisers } }
		text = sap.30.desc.early
	}
	desc = {
		trigger = {
			has_technology = tech_cruisers
			NOT = { has_technology = tech_battleships }
		}
		text = sap.30.desc.mid
	}
	desc = {
		trigger = {
			has_technology = tech_battleships
			NOT = { has_technology = tech_titans }
		}
		text = sap.30.desc.late
	}
	desc = {
		trigger = { has_technology = tech_titans }
		text = sap.30.desc.end
	}
	desc = {
		trigger = { OR = { has_technology = tech_arc_emitter_2 has_technology = tech_zero_point_power } }
		text = sap.30.desc.crisis
	}
	is_triggered_only = yes
	option = {
		name = sap.30.a
	}
}
"""
