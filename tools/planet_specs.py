#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Planet development plans and Stellaris script generation for the SAP mod.

The generated engine works like a small production queue implemented in script:
once a plan is selected on a planet, a monthly pulse pays the normal resource
cost of the next step, simulates its build time as a wait counter, then applies
the district / zone / building with the vanilla script effect.  No resource is
deducted unless the add effect actually produced the object.
"""
from __future__ import annotations

import math

# --------------------------------------------------------------------------- #
# plan codes and human readable text
# --------------------------------------------------------------------------- #
PLAN_ORDER = [
    "capital",
    "research",
    "unity",
    "foundry",
    "factory",
    "industry",
    "energy",
    "mining",
    "farming",
    "fortress",
]
PLAN_CODE = {key: i + 1 for i, key in enumerate(PLAN_ORDER)}

PLAN_TEXT = {
    "capital": {
        "name_zh": "首都综合（前期凝聚力+工业+三资源）",
        "name_en": "Capital - Early Unity, Industry and Resources",
        "desc_zh": (
            "按4.5殖民地规划图的前期首都方案：1座主区划+档案馆（zone_research_unity）+混合工业"
            "（zone_industrial），随后补齐发电/采矿/农业区划与各自区划特化，再用城市区划填满剩余格；"
            "每个城区放满凝聚力基础建筑（行政办公楼/寺庙/突触节点/上行链路节点）与先驱者纪念碑，"
            "工业区放合金厂与民用工业，资源区按4.6.2原版解锁顺序放能量网格/区划扩建等建筑。"
            "仅首都可用；完成主体后转入自动升级维护。"
        ),
        "desc_en": (
            "Early-game capital blueprint: one city district with an archive zone and mixed industry, "
            "one generator/mining/farming district with their specialisations, then city districts in "
            "all remaining slots. Unity buildings, monument, foundry and factory fill the urban zones; "
            "resource-zone buildings are added as technologies unlock. Capital only."
        ),
    },
    "research": {
        "name_zh": "科研星（双社会研究特化+全基础区划）",
        "name_en": "Research World",
        "desc_zh": (
            "按4.5殖民地规划图的通用科研模板：1座主区划内放2个社会学研究特化区（zone_research_society），"
            "保留1发电、1采矿、1农业区划及其资源特化，剩余区划格全部补城市区划。"
            "第一个研究区放生物学实验室、工程学设施、物理学实验室；第二个研究区放3座通用研究实验室；"
            "随后自动升级四类研究建筑，并补研究效率/维护/研究所建筑。"
        ),
        "desc_en": (
            "Two society research zones in the city district, one generator/mining/farming district "
            "with their zones, and city districts in every remaining slot. Zone A gets biolab, "
            "engineering facility and physics lab; zone B gets 3 general research labs. Automatic "
            "upgrades and optional research efficiency buildings follow."
        ),
    },
    "unity": {
        "name_zh": "凝聚力星（双行政中心）",
        "name_en": "Unity World",
        "desc_zh": (
            "按4.5图的中期凝聚力模板：2个行政中心区（zone_unity；唯心政体自动改用 zone_unity_spiritualist，"
            "蜂巢/机械自动改用对应蜂巢/机械变体），配1发电、1采矿、1农业区划及其资源特化，剩余补城市区划；"
            "每个城区依次放满凝聚力基础建筑（行政办公楼/寺庙/突触节点/上行链路节点）与纪念碑。"
        ),
        "desc_en": (
            "Two unity zones (spiritualist, hive and machine variants are selected automatically), "
            "core generator/mining/farming districts and zones, remaining slots as city districts, "
            "then basic unity buildings and the unity monument."
        ),
    },
    "foundry": {
        "name_zh": "合金星（重工业×2）",
        "name_en": "Foundry World",
        "desc_zh": (
            "按4.5图的铸造星球模板：主城区放2个重工业区（zone_foundry），保留1发电、1采矿、1农业区划，"
            "剩余格全部补城市区划；重工业区放2座合金厂和1座合金维护建筑，后续自动升级合金厂并补"
            "合金效率建筑、生产部与生产中心。"
        ),
        "desc_en": (
            "Two foundry zones in the city district, one generator/mining/farming district, "
            "city districts in remaining slots, two foundries plus the upkeep building, then "
            "automatic foundry upgrades and optional efficiency buildings."
        ),
    },
    "factory": {
        "name_zh": "消费品星（民用工业×2）",
        "name_en": "Factory World",
        "desc_zh": (
            "按4.5图的工厂星球模板（仅消耗消费品的政体可用）：主城区放2个民用工业区（zone_factory），"
            "保留1发电、1采矿、1农业区划，剩余格补城市区划；放2座民用工业体与1座维护建筑，"
            "后续自动升级并补民用工业效率建筑。"
        ),
        "desc_en": (
            "Two factory zones, one generator/mining/farming district, city districts in remaining "
            "slots, two factories plus the upkeep building; automatic upgrades and efficiency "
            "buildings follow."
        ),
    },
    "industry": {
        "name_zh": "混合工业星（zone_industrial×2）",
        "name_en": "Mixed Industry World",
        "desc_zh": (
            "按4.5图早期首都的混合工业思路推广：主城区放2个混合工业区（zone_industrial，同时产合金与消费品），"
            "保留1发电、1采矿、1农业区划，剩余格补城市区划；每个城区放合金厂与民用工业，"
            "后续自动升级两条建筑链并补效率建筑。"
        ),
        "desc_en": (
            "Two mixed industry zones, core resource districts, city districts in remaining slots, "
            "foundries and factories in both zones; both chains upgrade automatically."
        ),
    },
    "energy": {
        "name_zh": "发电星（量子场操控+双研究特化）",
        "name_en": "Generator World",
        "desc_zh": (
            "按4.5图的能量币殖民地模板：主城区放2个社会学研究特化区，保留1采矿、1农业区划，"
            "发电区划建到剩余格上限并放能源发电区（zone_energy）；能量网格、区划扩建建筑、"
            "挥发微粒采集器按科技依次补齐，研究区按通用研究建筑填充并自动升级。"
        ),
        "desc_en": (
            "Two society research zones, one mining and one farming district, generator districts "
            "filling every remaining slot, the energy zone and its buildings, plus research "
            "buildings in the two city zones."
        ),
    },
    "mining": {
        "name_zh": "采矿星（矿物分离开采站+双研究特化）",
        "name_en": "Mining World",
        "desc_zh": (
            "按4.5图的矿产殖民地模板：主城区放2个社会学研究特化区，保留1发电、1农业区划，"
            "采矿区划建到剩余格上限并放矿物提取区（zone_minerals）；稀有水晶矿、矿物处理厂、"
            "区划扩建建筑按科技补齐，研究区按通用研究建筑填充并自动升级。"
        ),
        "desc_en": (
            "Two society research zones, one generator and one farming district, mining districts "
            "filling remaining slots, the minerals zone and its buildings, plus research buildings."
        ),
    },
    "farming": {
        "name_zh": "农业星（纳米活性作物+双研究特化）",
        "name_en": "Farming World",
        "desc_zh": (
            "按4.5图的农业殖民地模板：主城区放2个社会学研究特化区，保留1发电、1采矿，"
            "农业区划建到剩余格上限并放食物聚焦区（zone_food）；食物加工厂、异星天然气采集器、"
            "区划扩建建筑按科技补齐，研究区按通用研究建筑填充并自动升级。"
        ),
        "desc_en": (
            "Two society research zones, one generator and one mining district, farming districts "
            "filling remaining slots, the food zone and its buildings, plus research buildings."
        ),
    },
    "fortress": {
        "name_zh": "要塞星（军事防御工事×2）",
        "name_en": "Fortress World",
        "desc_zh": (
            "主城区放2个军事防御工事区（zone_fortress），保留1发电、1采矿、1农业区划，"
            "剩余格全部补城市区划；依次放2座要塞（building_stronghold）、1座堡垒"
            "（building_fortress，需全球防御网）和1座军事学院（需中央指挥）。"
        ),
        "desc_en": (
            "Two fortress zones, core resource districts, city districts in remaining slots, "
            "two strongholds, one fortress and one military academy."
        ),
    },
}

# --------------------------------------------------------------------------- #
# step constructors
# --------------------------------------------------------------------------- #
def city():
    return ("city",)


def dist(d):
    return ("district", d)


def fill(d):
    return ("fill", d)


def zone(fam, target):
    return ("zone", fam, target)


def bld(b, target=1):
    return ("bld", b, target)


def rep(b, n):
    return [("bld", b, i) for i in range(1, n + 1)]


UNITY_BASIC_SEQ = [("unity_basic", i) for i in range(1, 5)]
CORE_RES = [
    dist("district_generator"), zone("energy", 1),
    dist("district_mining"), zone("minerals", 1),
    dist("district_farming"), zone("food", 1),
]

PLAN_STEPS = {
    "capital": [
        city(), zone("research_unity", 1), zone("industrial", 1),
        *CORE_RES, fill("district_city"),
        ("unity_basic", 1), ("unity_basic", 2), ("unity_monument",),
        bld("building_foundry_1", 1), bld("building_factory_1", 1),
        bld("building_energy_grid", 1), bld("building_generator_districts_1", 1), bld("building_mote_harvesters", 1),
        bld("building_mineral_purification_plant", 1), bld("building_mining_districts_1", 1), bld("building_crystal_mines", 1),
        bld("building_food_processing_facility", 1), bld("building_farming_districts_1", 1), bld("building_gas_extractors", 1),
    ],
    "research": [
        city(), zone("research_society", 1), zone("research_society", 2),
        *CORE_RES, fill("district_city"),
        bld("building_biolab_1", 1), bld("building_engineering_facility_1", 1), bld("building_physics_lab_1", 1),
        *rep("building_research_lab_1", 3),
    ],
    "unity": [
        city(), zone("unity", 1), zone("unity", 2),
        *CORE_RES, fill("district_city"),
        *UNITY_BASIC_SEQ, ("unity_monument",),
    ],
    "foundry": [
        city(), zone("foundry", 1), zone("foundry", 2),
        *CORE_RES, fill("district_city"),
        *rep("building_foundry_1", 2), bld("building_foundry_upkeep_1", 1),
    ],
    "factory": [
        city(), zone("factory", 1), zone("factory", 2),
        *CORE_RES, fill("district_city"),
        *rep("building_factory_1", 2), bld("building_factory_upkeep_1", 1),
    ],
    "industry": [
        city(), zone("industrial", 1), zone("industrial", 2),
        *CORE_RES, fill("district_city"),
        *rep("building_foundry_1", 2), *rep("building_factory_1", 2),
        bld("building_foundry_upkeep_1", 1), bld("building_factory_upkeep_1", 1),
    ],
    "energy": [
        city(), zone("research_society", 1), zone("research_society", 2),
        *CORE_RES, fill("district_generator"),
        bld("building_energy_grid", 1), bld("building_generator_districts_1", 1), bld("building_mote_harvesters", 1),
        bld("building_biolab_1", 1), bld("building_engineering_facility_1", 1), bld("building_physics_lab_1", 1),
        *rep("building_research_lab_1", 3),
    ],
    "mining": [
        city(), zone("research_society", 1), zone("research_society", 2),
        *CORE_RES, fill("district_mining"),
        bld("building_crystal_mines", 1), bld("building_mineral_purification_plant", 1), bld("building_mining_districts_1", 1),
        bld("building_biolab_1", 1), bld("building_engineering_facility_1", 1), bld("building_physics_lab_1", 1),
        *rep("building_research_lab_1", 3),
    ],
    "farming": [
        city(), zone("research_society", 1), zone("research_society", 2),
        *CORE_RES, fill("district_farming"),
        bld("building_food_processing_facility", 1), bld("building_gas_extractors", 1), bld("building_farming_districts_1", 1),
        bld("building_biolab_1", 1), bld("building_engineering_facility_1", 1), bld("building_physics_lab_1", 1),
        *rep("building_research_lab_1", 3),
    ],
    "fortress": [
        city(), zone("fortress", 1), zone("fortress", 2),
        *CORE_RES, fill("district_city"),
        *rep("building_stronghold", 2), bld("building_fortress", 1), bld("building_military_academy", 1),
    ],
}

RESEARCH_CHAINS = ["research_lab", "biolab", "physics_lab", "engineering_lab"]
PLAN_MAINTENANCE = {
    "capital": {
        "upgrades": RESEARCH_CHAINS + ["foundry", "factory", "gen_dist", "min_dist", "farm_dist"],
        "optional": [
            "building_research_efficiency_1", "building_research_upkeep_1", "building_institute",
            "building_foundry_efficiency_1", "building_factory_efficiency_1",
            "building_ministry_production", "building_production_center",
        ],
        "vault": True,
    },
    "research": {
        "upgrades": RESEARCH_CHAINS,
        "optional": [
            "building_research_efficiency_1", "building_research_upkeep_1", "building_institute",
        ],
        "vault": False,
    },
    "unity": {"upgrades": [], "optional": [], "vault": True},
    "foundry": {
        "upgrades": ["foundry"],
        "optional": [
            "building_foundry_efficiency_1", "building_ministry_production", "building_production_center",
        ],
        "vault": False,
    },
    "factory": {
        "upgrades": ["factory"],
        "optional": [
            "building_factory_efficiency_1", "building_ministry_production", "building_production_center",
        ],
        "vault": False,
    },
    "industry": {
        "upgrades": ["foundry", "factory"],
        "optional": [
            "building_foundry_efficiency_1", "building_factory_efficiency_1",
            "building_ministry_production", "building_production_center",
        ],
        "vault": False,
    },
    "energy": {
        "upgrades": ["gen_dist"] + RESEARCH_CHAINS,
        "optional": [
            "building_mineral_purification_plant", "building_crystal_mines",
            "building_food_processing_facility", "building_gas_extractors",
            "building_research_efficiency_1", "building_research_upkeep_1",
        ],
        "vault": False,
    },
    "mining": {
        "upgrades": ["min_dist"] + RESEARCH_CHAINS,
        "optional": [
            "building_energy_grid", "building_mote_harvesters", "building_generator_districts_1",
            "building_food_processing_facility", "building_gas_extractors", "building_farming_districts_1",
            "building_research_efficiency_1", "building_research_upkeep_1",
        ],
        "vault": False,
    },
    "farming": {
        "upgrades": ["farm_dist"] + RESEARCH_CHAINS,
        "optional": [
            "building_energy_grid", "building_mote_harvesters", "building_generator_districts_1",
            "building_mineral_purification_plant", "building_crystal_mines", "building_mining_districts_1",
            "building_research_efficiency_1", "building_research_upkeep_1",
        ],
        "vault": False,
    },
    "fortress": {"upgrades": [], "optional": [], "vault": False},
}

# --------------------------------------------------------------------------- #
# chains
# --------------------------------------------------------------------------- #
CHAINS = {
    "research_lab": ["building_research_lab_1", "building_research_lab_2", "building_research_lab_3"],
    "biolab": ["building_biolab_1", "building_biolab_2", "building_biolab_3"],
    "physics_lab": ["building_physics_lab_1", "building_physics_lab_2", "building_physics_lab_3"],
    "engineering_lab": [
        "building_engineering_facility_1", "building_engineering_facility_2", "building_engineering_facility_3",
    ],
    "foundry": ["building_foundry_1", "building_foundry_2", "building_foundry_3"],
    "factory": ["building_factory_1", "building_factory_2", "building_factory_3"],
    "gen_dist": [
        "building_generator_districts_1", "building_generator_districts_2",
        "building_generator_districts_3", "building_generator_districts_4",
    ],
    "min_dist": [
        "building_mining_districts_1", "building_mining_districts_2",
        "building_mining_districts_3", "building_mining_districts_4",
    ],
    "farm_dist": [
        "building_farming_districts_1", "building_farming_districts_2",
        "building_farming_districts_3", "building_farming_districts_4",
    ],
    # Unity tier buildings (bureaucratic_2/3, holotemple) are separate buildings
    # in 4.6.2 rather than upgrades of the tier-1 ones, so they are not chains.
    "heritage": ["building_autochthon_monument", "building_heritage_site"],
}
CHAIN_OF: dict[str, str] = {}
for _cname, _members in CHAINS.items():
    for _m in _members:
        CHAIN_OF[_m] = _cname
CHAIN_HEAD = {members[0]: members for members in CHAINS.values()}

# buildings that appear in custom unity helpers
UNITY_BASIC = {
    "spiritualist": ("building_temple", "tech_planetary_government"),
    "hive": ("building_hive_node", "tech_hive_node"),
    "machine": ("building_uplink_node", "tech_planetary_government"),
    "regular": ("building_bureaucratic_1", "tech_planetary_government"),
}
# Mirrors vanilla add_memorial_1 / has_free_slot_for_memorial_1
# (common/scripted_effects/forceofwill_scripted_effects.txt):
# entropy-drinker and memorialist civics replace the default memorial building,
# so simulation_1 / sensorium_1 are NOT buildable for those empires.
UNITY_MONUMENT = {
    "entropy_drinkers": "building_lifecrypt_1",
    "entropy_drinkers_corporate": "building_lifecrypt_corporate_1",
    "entropy_drinkers_hive": "building_lifecrypt_hive_mind_1",
    "entropy_drinkers_machine": "building_lifecrypt_machine_1",
    "memorialist": "building_galactic_memorial_1",
    "servitor": "building_trophy_vault",
    "hive": "building_sensorium_1",
    "machine": "building_simulation_1",
    "megacorp": "building_corporate_monument",
    "regular": "building_autochthon_monument",
}
UNITY_VAULT = {
    "spiritualist": "building_citadel_of_faith",
    "machine": "building_alpha_hub",
    "servitor": "building_trophy_vault",
    "megacorp": "building_corporate_vault",
    "regular": "building_autocurating_vault",
}


def all_used_buildings(plans=PLAN_STEPS):
    used = set()
    for steps in plans.values():
        for st in steps:
            if st[0] == "bld":
                used.add(st[1])
    used.update(v[0] for v in UNITY_BASIC.values())
    used.add("building_organic_sanctuary")
    used.update(UNITY_MONUMENT.values())
    return sorted(used)


def optional_buildings():
    opt = set()
    for m in PLAN_MAINTENANCE.values():
        opt.update(m["optional"])
        if m.get("vault"):
            opt.update(UNITY_VAULT.values())
    return sorted(opt)


def zone_families(plans=PLAN_STEPS):
    fams = []
    for steps in plans.values():
        for st in steps:
            if st[0] == "zone" and st[1] not in fams:
                fams.append(st[1])
    return fams


# zone family -> list of (branch_condition, zone_id, district_id)
# branch_condition None = else branch (regular non-spiritualist)
ZONE_VARIANTS = {
    # Standard district sets only.  On a standard planet, hive and machine
    # empires use district_hive / district_nexus as their "city" district, but
    # its zone slots belong to the "urban" zone set, so the standard zone ids
    # (zone_foundry, zone_research_society, zone_unity, ...) are the correct
    # ones.  The *_hive / *_nexus zones only fit hive-world / machine-world
    # special districts, which this planner intentionally does not touch.
    "research_unity": [
        ("owner = { is_hive_empire = yes }", "zone_research_unity", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_research_unity", "district_nexus"),
        (None, "zone_research_unity", "district_city"),
    ],
    "research_society": [
        ("owner = { is_hive_empire = yes }", "zone_research_society", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_research_society", "district_nexus"),
        (None, "zone_research_society", "district_city"),
    ],
    "unity": [
        ("owner = { is_hive_empire = yes }", "zone_unity", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_unity", "district_nexus"),
        ("owner = { is_spiritualist = yes }", "zone_unity_spiritualist", "district_city"),
        (None, "zone_unity", "district_city"),
    ],
    "foundry": [
        ("owner = { is_hive_empire = yes }", "zone_foundry", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_foundry", "district_nexus"),
        (None, "zone_foundry", "district_city"),
    ],
    "factory": [
        ("owner = { is_hive_empire = yes }", "zone_factory", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_factory", "district_nexus"),
        (None, "zone_factory", "district_city"),
    ],
    "industrial": [
        ("owner = { is_hive_empire = yes }", "zone_industrial", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_industrial", "district_nexus"),
        (None, "zone_industrial", "district_city"),
    ],
    "fortress": [
        ("owner = { is_hive_empire = yes }", "zone_fortress", "district_hive"),
        ("owner = { is_machine_empire = yes }", "zone_fortress", "district_nexus"),
        (None, "zone_fortress", "district_city"),
    ],
    "energy": [
        ("owner = { is_hive_empire = yes }", "zone_energy", "district_generator"),
        ("owner = { is_machine_empire = yes }", "zone_energy", "district_generator"),
        (None, "zone_energy", "district_generator"),
    ],
    "minerals": [
        ("owner = { is_hive_empire = yes }", "zone_minerals", "district_mining"),
        ("owner = { is_machine_empire = yes }", "zone_minerals", "district_mining"),
        (None, "zone_minerals", "district_mining"),
    ],
    "food": [
        ("owner = { is_hive_empire = yes }", "zone_food", "district_farming"),
        # Machine empires do not use food; skip the food zone on standard planets.
        ("owner = { is_machine_empire = yes }", None, "district_farming"),
        (None, "zone_food", "district_farming"),
    ],
}


# --------------------------------------------------------------------------- #
# v2 dynamic rule lists
# --------------------------------------------------------------------------- #
# The v2 engine does not walk a step counter.  Every month it re-evaluates the
# ordered rule list below against the colony's actual state: main goals first,
# then building-chain upgrades and optional buildings.  A rule that is blocked
# (no free slot, missing technology) is skipped for this month only and is
# retried automatically as soon as the state changes; a rule that is merely
# unaffordable holds the month so resources are saved for it (main rules only).
#
# Rules with the same building are merged into one target-count rule (e.g.
# "3 general research labs" is one rule with TARGET = 3).
def _merge_steps(steps):
    out = []
    for st in steps:
        if st[0] == "bld":
            if out and out[-1][0] == "bld" and out[-1][1] == st[1]:
                out[-1] = ("bld", st[1], max(out[-1][2], st[2]))
            else:
                out.append(st)
        elif st[0] == "unity_basic":
            if out and out[-1][0] == "unity_basic":
                out[-1] = ("unity_basic", max(out[-1][1], st[1]))
            else:
                out.append(st)
        else:
            out.append(st)
    return out


def _maintenance_rules(m):
    rules = []
    for cname in m["upgrades"]:
        members = CHAINS[cname]
        for old, new in reversed(list(zip(members, members[1:]))):
            rules.append(("upgrade", old, new))
    for b in m["optional"]:
        rules.append(("optional", b))
    if m.get("vault"):
        rules.append(("vault",))
    return rules


PLAN_RULES = {
    key: {
        "main": _merge_steps(PLAN_STEPS[key]),
        "maintenance": _maintenance_rules(PLAN_MAINTENANCE[key]),
    }
    for key in PLAN_ORDER
}
