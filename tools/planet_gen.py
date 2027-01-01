"""Compile SAP plans into colony effects. Job IDs are stable across plan edits."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
import math
import re
import zlib

from planet_specs import (
    CHAINS, CHAIN_OF, PLAN_CODE, PLAN_ORDER, PLAN_RULES, UNITY_BASIC,
    UNITY_MONUMENT, ZONE_VARIANTS,
)

RESERVE = 500
VACANCIES = 500
FOOD = "owner = { is_machine_empire = no }"
GOODS = "owner = { country_uses_consumer_goods = yes }"
# A plan is only valid on ordinary, non-special colonies.  The explicit
# modifier checks keep an already-running plan from trying to build during the
# short window before the monthly reset notices a colony-type change.
STANDARD = (
    "uses_district_set = standard "
    "is_special_colony_type = no "
    "NOR = { has_modifier = resort_colony has_modifier = slave_colony has_modifier = penal_colony } "
    "owner = { is_wilderness_empire = no is_nomadic = no }"
)
PROTECT = "owner = { NOT = { has_country_flag = sap_no_safety } }"
DEPOSITS = {
    "building_mote_harvesters": "has_volatile_motes_deposit = yes",
    "building_crystal_mines": "has_rare_crystals_deposit = yes",
    "building_gas_extractors": "has_exotic_gases_deposit = yes",
}
AMENITIES = {
    "building_drone_storage": ("is_machine_empire = yes", "building_drone_megastorage"),
    "building_hive_warren": ("is_hive_empire = yes", "building_expanded_warren"),
    "building_communal_housing": ("is_regular_empire = yes has_valid_civic = civic_shared_burden", "building_communal_housing_large"),
    "building_luxury_residence": ("is_regular_empire = yes NOT = { has_valid_civic = civic_shared_burden }", "building_paradise_dome"),
}
VAULT = {
    "building_alpha_hub": "is_machine_empire = yes NOT = { has_valid_civic = civic_machine_servitor }",
    "building_citadel_of_faith": "OR = { is_spiritualist = yes AND = { is_gestalt = no has_make_spiritualist_perk = yes } }",
    "building_corporate_vault": "is_megacorp = yes is_spiritualist = no has_make_spiritualist_perk = no",
    "building_autocurating_vault": "is_machine_empire = no is_spiritualist = no is_megacorp = no OR = { is_hive_empire = yes has_make_spiritualist_perk = no }",
    "building_trophy_vault": "has_valid_civic = civic_machine_servitor",
}
MODIFIER_BLOCKS = {
    # Vanilla building potentials reject these colony modifiers.  Keep the
    # gates local to each building because the blocked modifier set differs by
    # building in Stellaris 4.6.2.
    "building_autochthon_monument": ("slave_colony", "penal_colony"),
    "building_biolab_1": ("resort_colony", "slave_colony", "penal_colony"),
    "building_bureaucratic_1": ("resort_colony", "slave_colony", "penal_colony"),
    "building_corporate_monument": ("slave_colony",),
    "building_energy_grid": ("resort_colony",),
    "building_engineering_facility_1": ("resort_colony", "slave_colony", "penal_colony"),
    "building_factory_1": ("resort_colony", "slave_colony"),
    "building_factory_efficiency_1": ("resort_colony", "slave_colony"),
    "building_factory_upkeep_1": ("resort_colony", "slave_colony"),
    "building_food_processing_facility": ("resort_colony",),
    "building_foundry_1": ("resort_colony", "slave_colony"),
    "building_foundry_efficiency_1": ("resort_colony", "slave_colony"),
    "building_foundry_upkeep_1": ("resort_colony",),
    "building_galactic_memorial_1": ("slave_colony",),
    "building_mineral_purification_plant": ("resort_colony",),
    "building_ministry_production": ("resort_colony", "slave_colony"),
    "building_physics_lab_1": ("resort_colony", "slave_colony", "penal_colony"),
    "building_research_efficiency_1": ("resort_colony",),
    "building_research_lab_1": ("resort_colony", "slave_colony", "penal_colony"),
    "building_research_upkeep_1": ("resort_colony",),
    "building_sensorium_1": ("slave_colony",),
    "building_simulation_1": ("slave_colony",),
    "building_stronghold": ("resort_colony",),
    "building_temple": ("slave_colony",),
    "building_trophy_vault": ("slave_colony",),
    "building_citadel_of_faith": ("slave_colony", "penal_colony"),
    "building_corporate_vault": ("slave_colony", "penal_colony"),
    "building_autocurating_vault": ("slave_colony", "penal_colony"),
    "building_institute": ("resort_colony", "slave_colony", "penal_colony"),
    "building_production_center": ("resort_colony", "slave_colony"),
    "building_military_academy": ("resort_colony", "penal_colony"),
    "building_luxury_residence": ("slave_colony", "penal_colony"),
    "building_paradise_dome": ("slave_colony", "penal_colony"),
    "building_communal_housing": ("slave_colony", "penal_colony"),
    "building_communal_housing_large": ("slave_colony", "penal_colony"),
}
CITY = [
    ("owner = { is_hive_empire = yes }", "district_hive"),
    ("owner = { is_machine_empire = yes }", "district_nexus"),
    (None, "district_city"),
]


def join(*args):
    return " ".join(a for a in args if a)


def block(key, *args):
    return key + " = { " + join(*args) + " }"


def neg(s):
    return block("NOT", s)


def guard(test, *body, kind="if"):
    return block(kind, block("limit", test), *body)


def var(name, value):
    return block("set_variable", f"which = sap_{name} value = {value}")


def check(name, value):
    return block("check_variable", f"which = sap_{name} value {value}")


def format_clause(s):
    """Break nested blocks without splitting atomic game expressions."""
    if len(s) <= 190:
        return s
    lines, prefix, depth = [], "", 0
    for part in re.findall(r"\{[^{}]*\}|[{}]|[^{}]+", s):
        if part == "}":
            if prefix:
                lines.append("\t"*depth + prefix)
                prefix = ""
            depth -= 1
            lines.append("\t"*depth + "}")
        elif part.startswith("{"):
            lines.append("\t"*depth + join(prefix, part))
            prefix = ""
            depth += int(part == "{")
        else:
            prefix = part.strip()
            if prefix.endswith("=") and len(prefix.split()) > 2:
                leading, key, op = prefix.rsplit(None, 2)
                lines.append("\t"*depth + leading)
                prefix = key + " " + op
    if prefix:
        lines.append("\t"*depth + prefix)
    assert depth == 0
    result = "\n\t".join(lines)
    assert result.split() == s.split()
    return result


def emit(name, *parts):
    return name + " = {\n" + "\n".join("\t" + format_clause(p) for p in parts if p) + "\n}\n"


def at_least(item, target):
    """Sum exact-tier counts without storing cached counts on the colony."""
    chain = CHAINS[CHAIN_OF[item]] if item in CHAIN_OF else [item]
    members = chain[chain.index(item):]
    if item in AMENITIES:
        members.append(AMENITIES[item][1])
    combos = []
    for counts in product(range(target + 1), repeat=len(members)):
        if sum(counts) == target:
            combos.append(block("AND", *(block("num_buildings", f"type = {b} value >= {n}")
                                         for b, n in zip(members, counts) if n)))
    return block("OR", *combos)


def building_gate(item):
    gates = [DEPOSITS.get(item)]
    if item == "building_gas_extractors":
        # Vanilla puts the extractor in the farming building set: it needs an
        # agriculture zone slot.  Without this gate a machine colony (which
        # never gets a farm zone) keeps this main goal unmet forever.
        gates.append("has_any_agriculture_zone = yes")
    if item.startswith(("building_farming_", "building_food_")):
        gates.append(FOOD)
    if item.startswith("building_factory"):
        gates.append(GOODS)
    if item in AMENITIES:
        gates.extend(["free_amenities < 0", block("owner", AMENITIES[item][0])])
    if item in VAULT:
        gates.append(block("owner", VAULT[item]))
    if item in MODIFIER_BLOCKS:
        gates.append("NOR = { " + " ".join(f"has_modifier = {m}" for m in MODIFIER_BLOCKS[item]) + " }")
    if item == "building_organic_sanctuary":
        gates.append("owner = { is_hospitality_servitor_empire = no }")
    if item == "building_military_academy":
        gates.append("owner = { NOT = { has_valid_civic = civic_reanimated_armies } }")
    if item == "building_luxury_residence":
        gates.append("NOT = { has_building = building_low_tech_capital }")
    if item in ("building_ministry_production", "building_institute"):
        gates.append("owner = { is_regular_empire = yes }")
    if item == "building_production_center":
        gates.append("owner = { is_gestalt = yes }")
    return join(*gates)


@dataclass(frozen=True)
class Job:
    kind: str
    item: str
    target: int = 1
    source: str = ""
    gate: str = ""

    @property
    def code(self):
        # Include the government branch so a government change invalidates the old job.
        return 1 + zlib.crc32(repr(self).encode()) % 900000

    @property
    def counter(self):
        return {"district": "num_districts", "fill": "num_districts",
                "housing": "num_districts", "zone": "num_zones"}.get(self.kind, "num_buildings")

    def needed(self):
        if self.kind == "upgrade":
            goal = f"has_building = {self.source}"
        elif self.kind == "fill":
            goal = block("num_free_districts", f"type = {self.item} value >= 1")
        elif self.kind == "housing":
            goal = "free_housing < 0"
        elif self.counter == "num_buildings":
            goal = neg(at_least(self.item, self.target))
        else:
            goal = block(self.counter, f"type = {self.item} value < {self.target}")
        return join(self.gate, goal)

    def details(self, data):
        if self.counter == "num_buildings":
            meta = data["buildings"][self.item]
            assert meta["cost"] and meta["buildtime"], self
            return meta["cost"], math.ceil(meta["buildtime"] / 30)
        if self.kind == "zone":
            return {"minerals": 1000}, 12
        if self.item in {c for _, c in CITY}:
            return {"minerals": 500}, 16
        return {"minerals": 300}, 8

    def checks(self, data):
        """Return failure conditions in priority order, reused at start and completion."""
        if self.counter == "num_buildings":
            meta = data["buildings"][self.item]
            for t in meta["prereq"]:
                yield neg(block("owner", f"has_technology = {t}")), t
            if self.item in ("building_ministry_production", "building_production_center", "building_alpha_hub"):
                yield "has_major_upgraded_capital = no", "capital"
            if self.item == "building_fortress":
                yield "has_upgraded_capital = no", "capital"
            if self.item == "building_military_academy":
                yield "has_major_upgraded_capital = no owner = { NOT = { has_valid_civic = civic_machine_tactical_algorithms } }", "capital"
            if self.kind != "upgrade":
                yield neg("has_free_slot_for_building = " + self.item), "building"
            yield "has_building_construction = " + self.item, "queued"
            if self.kind == "upgrade":
                yield "has_building_construction = " + self.source, "queued"
            for r, n in meta["rare_upkeep"].items():
                yield join(PROTECT, block("owner", block("resource_income_compare",
                            f"resource = {r} value < {n:g}"))), f"income_{r}_{n:g}"
        elif self.kind == "zone":
            yield neg("has_district = " + self.source), "district"
            yield block("num_unspecialized_districts", f"type = {self.source} value < 1"), "zone"
        else:
            yield block("num_free_districts", f"type = {self.item} value < 1"), "district"
        if self.kind == "fill":
            yield join(PROTECT, f"free_jobs >= {VACANCIES} num_unemployed = 0 free_housing >= 0"), "jobs"
        for resource, n in self.details(data)[0].items():
            def short(amount):
                return block("owner", block("resource_stockpile_compare",
                             f"resource = {resource} value < {amount}"))
            if resource == "minerals":
                yield join(PROTECT, short(n + RESERVE)), f"stock_{resource}_{n + RESERVE}"
            yield short(n), f"stock_{resource}_{n}"

    def commit(self, data):
        """Verify a delta for every add, even if copies of the new tier already exist."""
        cost, _ = self.details(data)
        spend = block("owner", block("add_resource", *(f"{r} = -{n}" for r,n in cost.items())))
        def snapshot(item, varname):
            return block("export_trigger_value_to_variable", "trigger = " + self.counter,
                         block("parameters", "type = " + item), "variable = " + varname)
        before = snapshot(self.item, "sap_before")
        success = block(self.counter, f"type = {self.item} value > sap_before")
        if self.kind == "zone":
            add = block("add_zone", f"district = {self.source} zone = {self.item}")
        elif self.counter == "num_districts":
            add = "add_district = " + self.item
        else:
            add = "add_building = " + self.item
        # At most one new strategic upkeep commitment per empire per pulse.
        if self.counter == "num_buildings" and data["buildings"][self.item]["rare_upkeep"]:
            spend += " owner = { set_country_flag = sap_rare_committed }"
        completed = join(spend, var("failure", 0))
        if self.kind != "upgrade":
            return join(before, guard(block(self.counter, f"type = {self.item} value = sap_before"), add, guard(success, completed)))
        removed = block("num_buildings", f"type = {self.source} value < sap_old_count")
        rollback = guard("has_free_slot_for_building = " + self.source, "add_building = " + self.source)
        before_ok = join(block(self.counter, f"type = {self.item} value = sap_before"),
                         block(self.counter, f"type = {self.source} value = sap_old_count"))
        return join(before, snapshot(self.source, "sap_old_count"), guard(before_ok, "remove_building = " + self.source,
                    guard(removed, guard("has_free_slot_for_building = " + self.item, add),
                          guard(success, completed), block("else", rollback))))


def choices(branches):
    previous = []
    for condition, *values in branches:
        yield join(*previous, condition), values
        if condition:
            previous.append(neg(condition))


def jobs(st):
    k, *args = st
    if k in ("city", "housing") or st == ("fill", "district_city"):
        for gate, (d,) in choices(CITY):
            yield Job("district" if k == "city" else k, d, gate=gate)
    elif k in ("district", "fill"):
        yield Job(k, args[0], gate=FOOD if args[0] == "district_farming" else "")
    elif k == "zone":
        family, target = args
        for gate, (zone, district) in choices(ZONE_VARIANTS[family]):
            if not zone:
                continue
            if family == "industrial":
                yield Job(k, "zone_foundry", target, district, join(gate, neg(GOODS)))
            if family in ("factory", "industrial"):
                gate = join(gate, GOODS)
            if family == "food":
                gate = join(gate, FOOD)
            if family == "unity" and zone == "zone_unity":
                gate = join(gate, "owner = { NOT = { has_valid_civic = civic_machine_servitor } }")
            yield Job(k, zone, target, district, gate)
    elif k in ("bld", "optional", "upgrade", "amenity"):
        item = args[-1] if k == "upgrade" else args[0]
        yield Job(k, item, args[1] if k == "bld" else 1,
                  args[0] if k == "upgrade" else "", building_gate(item))
    elif k == "vault":
        for item in VAULT:
            yield Job("optional", item, gate=building_gate(item))
    elif k in ("unity_basic", "unity_monument"):
        if k == "unity_basic":
            choices_by_owner = [
                ("is_hive_empire = yes", UNITY_BASIC["hive"][0]),
                ("has_valid_civic = civic_machine_servitor", "building_organic_sanctuary"),
                ("is_machine_empire = yes", UNITY_BASIC["machine"][0]),
                ("is_spiritualist = yes", UNITY_BASIC["spiritualist"][0]),
                ("has_make_spiritualist_perk = yes", "building_temple"),
                ("is_megacorp = yes", "building_corporate_monument"),
                (None, UNITY_BASIC["regular"][0]),
            ]
        else:
            m = UNITY_MONUMENT
            choices_by_owner = [
                ("has_valid_civic = civic_entropy_drinkers", m["entropy_drinkers"]),
                ("has_valid_civic = civic_entropy_drinkers_corporate", m["entropy_drinkers_corporate"]),
                ("has_valid_civic = civic_entropy_drinkers_hive_mind", m["entropy_drinkers_hive"]),
                ("has_valid_civic = civic_entropy_drinkers_machine", m["entropy_drinkers_machine"]),
                ("is_memorialist_empire = yes", m["memorialist"]),
                ("has_valid_civic = civic_machine_servitor", m["servitor"]),
                ("is_machine_empire = yes", m["machine"]),
                ("is_hive_empire = yes", m["hive"]),
                ("is_megacorp = yes", m["megacorp"]),
                (None, m["regular"]),
            ]
        for gate, (item,) in choices(choices_by_owner):
            target = args[0] if k == "unity_basic" and item != "building_corporate_monument" else 1
            if item == "building_uplink_node":
                gate = join(gate, "NOT = { has_valid_civic = civic_machine_servitor }")
            yield Job("bld", item, target, gate=block("owner", gate))
    else:
        raise ValueError(st)


SUPPORT = [("housing",)] + [("amenity", b) for b in AMENITIES]


def catalog():
    rules = SUPPORT + [s for p in PLAN_RULES.values() for group in p.values() for s in group]
    out = {}
    for st in rules:
        for job in jobs(st):
            assert out.setdefault(job.code, job) == job, "job ID collision"
    return out


def reasons(data):
    codes = sorted({r for j in catalog().values() for _, r in j.checks(data)} | {"busy"})
    return {r: i+1 for i, r in enumerate(codes)}


def emit_triggers():
    return "\n".join(emit(f"sap_need_{c}", j.needed()) for c,j in catalog().items())


def block_reason(code, reason):
    parts = [var("reason", code)]
    if reason.startswith("stock_"):
        resource, amount = reason[6:].rsplit("_", 1)
        parts.append(block("owner", block("export_resource_stockpile_to_variable",
                                          f"resource = {resource} variable = sap_stock")))
        # Effect description/prediction passes run the whole tree against the
        # state from before the effect executed, so the export above has not
        # happened yet in that pass and reading owner.sap_stock logs
        # "Variable sap_stock is not set" for every stock check.  Guard the
        # read with is_variable_set: false during prediction (skip), true
        # right after the export in real execution.
        body = [var("short", amount), block("subtract_variable", "which = sap_short value = owner.sap_stock"),
                "ceiling_variable = sap_short"]
        parts.append(guard(block("owner", "is_variable_set = sap_stock"), *body))
    return guard(check("reason", "= 0"), *parts)


def job_effects(data):
    codes = reasons(data)
    finish = []
    for c,j in catalog().items():
        tests = list(j.checks(data))
        if j.counter == "num_buildings" and data["buildings"][j.item]["rare_upkeep"]:
            tests.append(("owner = { has_country_flag = sap_rare_committed }", "busy"))
        _, wait = j.details(data)
        start, close = [], []
        for test, reason in tests:
            msg = block_reason(codes[reason], reason)
            hold = reason.startswith("stock_") and j.kind not in ("upgrade", "optional")
            start.append(guard(test, msg, var("hold", 1) if hold else "", kind="else_if" if start else "if"))
            # A lost slot, technology or government invalidates the project.
            # A transient budget shortfall preserves the accrued work.
            retry = reason.startswith(("stock_", "income_")) or reason == "busy"
            close.append(guard(test, msg, var("hold", 1) if retry else var("job", 0),
                               kind="else_if" if close else "if"))
        start.append(block("else", var("job", c), var("wait", wait), var("hold", 1)))
        yield emit(f"sap_start_{c}", *start)
        close.append(block("else", var("job", 0), var("failure", 1), j.commit(data)))
        finish.append(guard(check("job", f"= {c}"),
                            guard(f"sap_need_{c} = yes", *close),
                            block("else", var("job", 0)), kind="else_if" if finish else "if"))
    yield emit("sap_finish_job", *finish, block("else", var("job", 0)))


GOVERNOR_HELPER = """sap_try_assign_governor = {
\tif = {
\t\tlimit = {
\t\t\tNOT = { exists = leader }
\t\t\towner = { NOT = { has_country_flag = sap_no_governors } any_owned_leader = { leader_class = official is_idle = yes leader_can_govern = yes } }
\t\t}
\t\towner = {
\t\t\tif = {
\t\t\t\tlimit = {
\t\t\t\t\tany_owned_leader = { leader_class = official is_idle = yes leader_can_govern = yes has_governor_subclass = yes }
\t\t\t\t}
\t\t\t\tordered_owned_leader = {
\t\t\t\t\tlimit = { leader_class = official is_idle = yes leader_can_govern = yes has_governor_subclass = yes }
\t\t\t\t\tposition = 0
\t\t\t\t\torder_by = trigger:has_base_skill
\t\t\t\t\tsave_event_target_as = sap_gov_pick
\t\t\t\t}
\t\t\t}
\t\t\telse = {
\t\t\t\tordered_owned_leader = {
\t\t\t\t\tlimit = { leader_class = official is_idle = yes leader_can_govern = yes }
\t\t\t\t\tposition = 0
\t\t\t\t\torder_by = trigger:has_base_skill
\t\t\t\t\tsave_event_target_as = sap_gov_pick
\t\t\t\t}
\t\t\t}
\t\t}
\t\tassign_leader = event_target:sap_gov_pick
\t}
}"""


def plan_control_effects():
    L = [emit("sap_plan_reset", "remove_planet_flag = sap_plan_active",
              "remove_planet_flag = sap_plan_paused", "remove_planet_flag = sap_complete_announced",
              *(var(k, 0) for k in ("plan", "stage", "job", "wait", "hold", "failure", "reason")))]
    for quiet in (False, True):
        L.append(emit("sap_plan_begin" + ("_quiet" if quiet else ""),
                      guard(neg("has_planet_flag = sap_plan_active"), "sap_plan_reset = yes"),
                      "remove_planet_flag = sap_plan_paused", "remove_planet_flag = sap_complete_announced",
                      var("plan", "$PLAN$"), var("stage", 0), var("reason", 0), var("failure", 0),
                      "set_planet_flag = sap_plan_active", "owner = { set_country_flag = sap_has_plan }",
                      "" if quiet else "planet_event = { id = sap.10 }"))
    for key in PLAN_ORDER:
        code = PLAN_CODE[key]
        if key == "capital":
            L += [
                "sap_plan_start_capital = {",
                "\tif = {",
                "\t\tlimit = { is_capital = yes }",
                "\t\tsap_plan_begin = { PLAN = 1 }",
                "\t}",
                "\telse = {",
                "\t\tsap_plan_begin = { PLAN = 2 }",
                "\t}",
                "}",
                "",
            ]
        elif key == "farming":
            L.append(emit("sap_plan_start_farming", guard(FOOD, "sap_plan_begin = { PLAN = 9 }"),
                          block("else", "sap_plan_begin = { PLAN = 2 }")))
        elif key == "factory":
            L += [
                "sap_plan_start_factory = {",
                "\tif = {",
                "\t\tlimit = { owner = { country_uses_consumer_goods = yes } }",
                "\t\tsap_plan_begin = { PLAN = 5 }",
                "\t}",
                "\telse = {",
                "\t\tsap_plan_begin = { PLAN = 4 }",
                "\t}",
                "}",
                "",
            ]
        elif key == "industry":
            L += [
                "sap_plan_start_industry = {",
                "\tif = {",
                "\t\tlimit = { owner = { country_uses_consumer_goods = yes } }",
                "\t\tsap_plan_begin = { PLAN = 6 }",
                "\t}",
                "\telse = {",
                "\t\tsap_plan_begin = { PLAN = 4 }",
                "\t}",
                "}",
                "",
            ]
        else:
            L += [f"sap_plan_start_{key} = {{", f"\tsap_plan_begin = {{ PLAN = {code} }}", "}", ""]
    L += [
        "sap_cancel_plan = {",
        "\tif = {",
        "\t\tlimit = { has_planet_flag = sap_plan_active }",
        "\t\tsap_plan_reset = yes",
        "\t\tplanet_event = { id = sap.12 }",
        "\t}",
        "}",
        "",
        "sap_toggle_pause = {",
        "\tif = {",
        "\t\tlimit = { has_planet_flag = sap_plan_paused }",
        "\t\tremove_planet_flag = sap_plan_paused",
        "\t}",
        "\telse = {",
        "\t\tset_planet_flag = sap_plan_paused",
        "\t}",
        "}",
        "",
    ]
    return L


def plan_auto_effect(name, quiet=False):
    """Auto-detect the colony designation and start the matching plan."""
    L = [f"{name} = {{"]
    begin = "sap_plan_begin_quiet" if quiet else "sap_plan_begin"

    def call(key):
        code = PLAN_CODE[key]
        if quiet:
            return f"{begin} = {{ PLAN = {code} }}"
        return f"sap_plan_start_{key} = yes"

    L += [
        f"\tif = {{ limit = {{ is_capital = yes }} {call('capital')} }}",
        f"\telse_if = {{ limit = {{ has_foundry_designation = yes }} {call('foundry')} }}",
        f"\telse_if = {{ limit = {{ has_factory_designation = yes {GOODS} }} {call('factory')} }}",
        f"\telse_if = {{ limit = {{ has_generator_designation = yes }} {call('energy')} }}",
        f"\telse_if = {{ limit = {{ has_mining_designation = yes }} {call('mining')} }}",
        f"\telse_if = {{ limit = {{ has_farming_designation = yes {FOOD} }} {call('farming')} }}",
        f"\telse_if = {{ limit = {{ has_research_designation = yes }} {call('research')} }}",
        f"\telse_if = {{ limit = {{ has_unity_designation = yes }} {call('unity')} }}",
        f"\telse_if = {{ limit = {{ has_fortress_designation = yes }} {call('fortress')} }}",
        f"\telse_if = {{ limit = {{ has_industrial_designation = yes {GOODS} }} {call('industry')} }}",
        f"\telse = {{ {call('research')} }}",
        "}",
    ]
    return L



def emit_helpers(data):
    return "\n".join([GOVERNOR_HELPER, *plan_control_effects(),
                      *plan_auto_effect("sap_plan_auto"), *plan_auto_effect("sap_plan_auto_quiet", True),
                      *job_effects(data)])


def emit_steps():
    effects = []

    def schedule(steps):
        for st in steps:
            for j in jobs(st):
                yield guard(join(check("hold", "= 0"), f"sap_need_{j.code} = yes"), f"sap_start_{j.code} = yes")

    for key, rules in PLAN_RULES.items():
        stages = []
        for i, st in enumerate(rules["main"]):
            need = block("OR", *(f"sap_need_{j.code} = yes" for j in jobs(st)))
            stages.append(guard(need, var("stage", i), kind="else_if" if stages else "if"))
        effects.append(emit(f"sap_stage_{key}", *stages, block("else", var("stage", -1))))
        # Other useful work can proceed when a specialization slot is permanently occupied.
        effects.append(emit(f"sap_plan_{key}", *schedule(rules["main"]), *schedule(rules["maintenance"])))

    def dispatch(group):
        return [guard(check("plan", f"= {PLAN_CODE[k]}"), f"sap_{group}_{k} = yes",
                      kind="else_if" if i else "if") for i,k in enumerate(PLAN_ORDER)]

    effects.append(emit("sap_support", *schedule(SUPPORT)))
    effects.append(emit("sap_evaluate",
        var("hold", 0), var("failure", 0), var("reason", 0),
        guard(check("job", "> 0"), "sap_finish_job = yes"),
        *dispatch("stage"),
        guard(join(check("stage", "= -1"), neg("has_planet_flag = sap_complete_announced")),
              "set_planet_flag = sap_complete_announced", "planet = { planet_event = { id = sap.11 } }"),
        guard(join(check("hold", "= 0"), check("failure", "= 0")),
              guard(PROTECT, "sap_support = yes"), *dispatch("plan"))))
    # Legacy plans may already have paid for a completed item. Preserve their cooldown.
    effects.append(emit("sap_planet_tick",
        guard(neg(block("AND", STANDARD)), "sap_plan_reset = yes", "planet = { planet_event = { id = sap.12 } }"),
        guard(neg("has_planet_flag = sap_plan_paused"),
              guard(neg("has_planet_flag = sap_v21"), var("job", 0), var("reason", 0), var("failure", 0),
                    guard(neg(check("wait", "> 0")), var("wait", 0)), "set_planet_flag = sap_v21"),
              guard(join(check("plan", "= 9"), neg(FOOD)), var("plan", 2)),
              guard(join(block("OR",check("plan", "= 5"),check("plan", "= 6")),neg(GOODS)),var("plan",4)),
              "sap_try_assign_governor = yes",
              guard(check("wait", "> 0"), "change_variable = { which = sap_wait value = -1 }"),
              guard(check("wait", "<= 0"), "sap_evaluate = yes"), kind="else_if")))
    return "\n".join(effects)


def emit_on_actions():
    hooks = {"on_monthly_pulse_country":(20, 21), "on_tech_increased":22,
             "on_colonized":23, "on_colony_transfer":24, "on_colony_destroyed":24,
             "on_colony_ownerless":24}
    return "\n".join(
        emit(k, block("events", " ".join(f"sap.{n}" for n in (v if isinstance(v, tuple) else (v,)))))
        for k, v in hooks.items()
    )


def driver_events():
    active = "has_planet_flag = sap_plan_active"
    any_active = block("any_owned_colony", active)
    hidden = ["hide_window = yes", "is_triggered_only = yes"]
    return "\n".join([
        emit("country_event", "id = sap.20", *hidden,
             block("trigger", "is_ai = no", block("OR", "has_country_flag = sap_has_plan", any_active)),
             block("immediate", "set_country_flag = sap_has_plan", "remove_country_flag = sap_rare_committed",
                   block("every_owned_colony", block("limit", active), "sap_planet_tick = yes"),
                   "remove_country_flag = sap_rare_committed",
                   guard(neg(any_active), "remove_country_flag = sap_has_plan"))),
        emit("country_event", "id = sap.21", *hidden,
             block("trigger", "is_ai = no is_wilderness_empire = no country_uses_bio_ships = no",
                   neg("has_country_flag = sap_no_auto_design")),
             block("immediate", "sap_auto_refresh_designs = yes")),
        emit("carrier_event", "id = sap.23", *hidden,
             block("trigger", "exists = owner owner = { is_ai = no has_country_flag = sap_auto_colonies }"),
             block("immediate", block("colony", guard(join(STANDARD, "is_capital = no", neg(active)),
                                                      "sap_plan_auto_quiet = yes")))),
        emit("carrier_event", "id = sap.24", *hidden,
             block("immediate", block("colony", guard(active, "sap_plan_reset = yes"))))
    ])


def settings_options():
    for setting in ("governors", "safety"):
        flag = "sap_no_" + setting
        for mode, test, action in (("on", "has_country_flag = "+flag, "remove_country_flag"),
                                   ("off", neg("has_country_flag = "+flag), "set_country_flag")):
            yield "\t" + block("option", f"name = sap.4.{setting}.{mode}",
                               block("trigger", block("owner", test)), block("owner", f"{action} = {flag}"))


def reason_descriptions(data):
    active = neg("has_planet_flag = sap_plan_paused")
    for code in reasons(data).values():
        yield "\t" + block("desc", block("trigger", active, check("reason", f"= {code}")), f"text = sap.reason.{code}")
    yield "\t" + block("desc", block("trigger", active, check("failure", "= 1")), "text = sap.13.failed")


def extra_loc(data, zh):
    texts = {
        "decision_sap_open_menu_desc": ("为标准殖民地选择方案。每月评估一次，完工复核通过后扣费。", "Choose a plan for a standard colony. Monthly checks charge resources on successful completion."),
        "sap.1.desc": ("为[Root.GetName]选择建设方案。项目到期后复查空位、科技和库存，确认建成才扣费。切换方案保留在建项目，取消则放弃未完工项目。\n在行星决议中查看进度或暂停。在军事与辅助菜单中设置总督和经济保护。", "Choose a plan for [Root.GetName]. Projects are checked again at completion and charged only on success. Switching keeps the current project. Cancelling discards it. Use planet decisions to pause or view progress. Military / Utility contains governor and economy settings."),
        "sap.4.desc": ("总督与经济保护开关影响全国。自动指派仅使用空闲行政官。经济保护预留500矿物，检查战略资源月结余，优先补足住房和舒适度，空岗过多时暂缓扩区。", "Empire settings apply to all plans. Only idle officials may be assigned. Economic safeguards keep 500 minerals, check strategic resource surpluses, prioritize housing and amenities and slow expansion when jobs are vacant."),
        "sap.4.governors.on": ("开启自动指派行政官", "Enable automatic official assignment"),
        "sap.4.governors.off": ("关闭自动指派行政官", "Disable automatic official assignment"),
        "sap.4.safety.on": ("开启经济保护", "Enable economic safeguards"),
        "sap.4.safety.off": ("关闭经济保护", "Disable economic safeguards"),
        "sap.13.waiting": ("施工倒计时还剩[Root.sap_wait]个月。", "Months remaining on timer: [Root.sap_wait]."),
        "sap.13.failed": ("未确认建成，本次未扣费。下月重新评估。", "Completion could not be verified. No charge. Rechecking next month."),
        "sap.13.working": ("下月将重新评估建设需求。", "Needs will be reviewed next month."),
    }
    messages = {
        "capital": ("需要先升级殖民地首府。", "Upgrade the colony capital first."),
        "building": ("没有适用的空建筑槽。", "No compatible building slot."),
        "busy": ("本月已有项目新增战略资源维护费。", "Another project added strategic upkeep this month."),
        "queued": ("同类项目已在建造队列中。", "A matching project is already queued."),
        "jobs": ("空岗较多，暂缓扩区。", "Expansion deferred while jobs remain vacant."),
        "district": ("缺少对应区划或可用区划格。", "Required district or district capacity missing."),
        "zone": ("特化槽已满，请检查现有特化。方案会保留现有特化。", "Specialization slots are full. Review existing specializations manually."),
    }
    for reason, code in reasons(data).items():
        if reason.startswith("tech_"):
            msg = (f"缺少科技「${reason}$」。", f"Requires ${reason}$.")
        elif reason.startswith(("stock_", "income_")):
            resource, n = reason.split("_",1)[1].rsplit("_",1)
            icon = f"£{resource}£"
            if reason.startswith("stock_"):
                msg = (f"库存要求为{icon}{n}，尚缺{icon}[Root.sap_short]。", f"Needs {icon}{n} in stock. Short by {icon}[Root.sap_short].")
            else:
                msg = (f"需要每月净收入至少{icon}{n}。", f"Requires a monthly surplus of {icon}{n}.")
        else:
            msg = messages[reason]
        texts[f"sap.reason.{code}"] = ("上次评估遇到的首个限制：" + msg[0], "First constraint at last review: " + msg[1])
    return {k:v[0 if zh else 1] for k,v in texts.items()}

def emit_planet_decisions():
    return """############################################################
# Stellaris Auto Planner - planet decisions                #
############################################################

decision_sap_open_menu = {
\towned_planets_only = yes
\ticon = decision_resources
\tsound = event_administrative_work
\tpotential = {
\t\tuses_district_set = standard\n\t\tis_special_colony_type = no
\t\towner = {
\t\t\tis_ai = no
\t\t\tis_wilderness_empire = no\n\t\t\tis_nomadic = no
\t\t}
\t}
\tallow = { always = yes }
\teffect = {
\t\tplanet_event = { id = sap.1 }
\t}
\tai_weight = { weight = 0 }
}

decision_sap_progress = {
\towned_planets_only = yes
\ticon = decision_resources
\tsound = event_administrative_work
\tpotential = {
\t\thas_planet_flag = sap_plan_active
\t}
\tallow = { always = yes }
\teffect = {
\t\tplanet_event = { id = sap.13 }
\t}
\tai_weight = { weight = 0 }
}

decision_sap_pause = {
\towned_planets_only = yes
\ticon = decision_unity_symbol
\tsound = event_administrative_work
\tpotential = {
\t\thas_planet_flag = sap_plan_active
\t}
\tallow = { always = yes }
\teffect = {
\t\tsap_toggle_pause = yes
\t}
\tai_weight = { weight = 0 }
}

decision_sap_cancel = {
\towned_planets_only = yes
\ticon = decision_resources
\tsound = event_administrative_work
\tpotential = {
\t\thas_planet_flag = sap_plan_active
\t}
\tallow = { always = yes }
\teffect = {
\t\tsap_cancel_plan = yes
\t}
\tai_weight = { weight = 0 }
}
"""


def _clean_name(v: str) -> str:
    if not v:
        return ""
    v = re.sub(r"§.", "", v)
    v = re.sub(r"£[^£]*£", "", v)
    return v.strip()


def rule_text(st, names, lang, data=None):
    """One short human-readable line describing a rule (for progress/docs)."""
    zh = lang == "zh"

    def nm(key):
        return _clean_name(names.get(key, "")) or key

    kind = st[0]
    if kind == "city":
        return "建成 1 座城市区划（普通/蜂巢/机械自动适配）" if zh else "Build 1 city district (regular/hive/machine auto)"
    if kind == "district":
        return (f"建成 1 座{nm(st[1])}" if zh else f"Build 1 {nm(st[1])}")
    if kind == "fill":
        if zh:
            return f"把剩余区划格全部建成{nm(st[1])}"
        return f"Fill all remaining district slots with {nm(st[1])}"
    if kind == "zone":
        fam, t = st[1], st[2]
        zone = next((z for _, z, _ in ZONE_VARIANTS[fam] if z), None)
        zn = nm(zone) if zone else fam
        if zh:
            return f"建成 {t} 个「{zn}」区划特化"
        return f"Build {t} x {zn} zone upgrade"
    if kind == "bld":
        b, t = st[1], st[2]
        if zh:
            return f"建成 {t} 座{nm(b)}"
        return f"Build {t} x {nm(b)}"
    if kind == "unity_basic":
        t = st[1]
        if zh:
            return f"建成 {t} 座凝聚力基础建筑（行政办公楼/寺庙/突触节点/上行链路节点）"
        return f"Build {t} unity building(s) (bureaucratic office / temple / synaptic node / uplink node)"
    if kind == "unity_monument":
        return ("建成 1 座纪念碑类建筑（按政体/公民自动选型）" if zh else "Build 1 monument building (auto-picked by government/civic)")
    if kind == "upgrade":
        if zh:
            return f"升级 {nm(st[1])} → {nm(st[2])}"
        return f"Upgrade {nm(st[1])} -> {nm(st[2])}"
    if kind == "optional":
        if zh:
            return f"补建可选建筑 {nm(st[1])}"
        return f"Optional building: {nm(st[1])}"
    if kind == "vault":
        return ("补建凝聚力典藏库类建筑（按政体自动选型）" if zh else "Optional unity vault building (auto-picked by government)")
    return str(st)
