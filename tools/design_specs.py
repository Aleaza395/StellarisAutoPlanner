#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ship design specifications for the Stellaris 4.5-meta-based fleet planner.

Every design is expressed in terms of Stellaris 4.6.2 template keys.  The build
script validates each tier against the vanilla files (ship size, section slot
names, component slot sizes, core components, tech prerequisites and reactor
power) before a single line is written.
"""
from __future__ import annotations

# --------------------------------------------------------------------------- #
# section builders
# --------------------------------------------------------------------------- #
def fill1(prefix, comps):
    return {f"{prefix}_{i + 1}": c for i, c in enumerate(comps)}


def fill2(prefix, comps):
    return {f"{prefix}_{i + 1:02d}": c for i, c in enumerate(comps)}


def corv(weapons, utils, aux):
    c = {}
    c.update(fill2("SMALL_GUN", weapons))
    c.update(fill1("SMALL_UTILITY", utils))
    c.update(fill1("AUX_UTILITY", aux))
    return [("CORVETTE_MID_S3", "mid", c)]


def frig(small_weapon, torp, utils, aux):
    c = {}
    c.update(fill2("SMALL_GUN", small_weapon))
    c["TORPEDO_01"] = torp
    c.update(fill1("SMALL_UTILITY", utils))
    c.update(fill1("AUX_UTILITY", aux))
    return [("CORVETTE_MID_M1S1", "mid", c)]


def cr_carrier(L, pds, hangar, stern_m, ub, um, aux):
    bow = {}
    bow.update(fill2("LARGE_GUN", [L]))
    bow.update(fill1("MEDIUM_UTILITY", ub))
    mid = {}
    mid.update(fill2("PD", pds))
    mid["STRIKE_CRAFT_01"] = hangar
    mid.update(fill1("MEDIUM_UTILITY", um))
    stern = {}
    stern.update(fill2("MEDIUM_GUN", [stern_m]))
    stern.update(fill1("AUX_UTILITY", aux))
    return [
        ("CRUISER_BOW_L1", "bow", bow),
        ("CRUISER_MID_S2HB", "mid", mid),
        ("CRUISER_STERN_M1", "stern", stern),
    ]


def cr_torpedo(torp, smalls, pds, hangar, stern_smalls, ub, um, aux):
    bow = {"TORPEDO_01": torp}
    bow.update(fill2("SMALL_GUN", smalls))
    bow.update(fill1("MEDIUM_UTILITY", ub))
    mid = {}
    mid.update(fill2("PD", pds))
    mid["STRIKE_CRAFT_01"] = hangar
    mid.update(fill1("MEDIUM_UTILITY", um))
    stern = {}
    stern.update(fill2("SMALL_GUN", stern_smalls))
    stern.update(fill1("AUX_UTILITY", aux))
    return [
        ("CRUISER_BOW_M1S2", "bow", bow),
        ("CRUISER_MID_S2HB", "mid", mid),
        ("CRUISER_STERN_S2", "stern", stern),
    ]


def bb_arc(X, swarmer, hangar, stern_l, utils, aux):
    bow = {"EXTRA_LARGE_01": X}
    bow.update(fill1("LARGE_UTILITY", utils[:3]))
    mid = {}
    mid.update(fill2("MEDIUM_GUN", swarmer))
    mid["STRIKE_CRAFT_01"] = hangar
    mid.update(fill1("LARGE_UTILITY", utils[3:6]))
    stern = {"LARGE_GUN_01": stern_l}
    stern.update(fill1("AUX_UTILITY", aux))
    return [
        ("BATTLESHIP_BOW_M2S4", "bow", bow),
        ("BATTLESHIP_MID_M4SHB", "mid", mid),
        ("BATTLESHIP_STERN_L1", "stern", stern),
    ]


def bb_ke(X, l_kin, l_energy, swarmer, stern_l, utils, aux):
    bow = {"EXTRA_LARGE_01": X}
    bow.update(fill1("LARGE_UTILITY", utils[:3]))
    mid = {"LARGE_GUN_01": l_kin, "LARGE_GUN_02": l_energy}
    mid.update(fill2("MEDIUM_GUN", swarmer))
    mid.update(fill1("LARGE_UTILITY", utils[3:6]))
    stern = {"LARGE_GUN_01": stern_l}
    stern.update(fill1("AUX_UTILITY", aux))
    return [
        ("BATTLESHIP_BOW_M2S4", "bow", bow),
        ("BATTLESHIP_MID_L2M2", "mid", mid),
        ("BATTLESHIP_STERN_L1", "stern", stern),
    ]


def titan(x, l_guns, utils12, aux):
    bow = {"TITANIC_01": x}
    bow.update(fill1("LARGE_UTILITY", utils12[:6]))
    mid = {}
    mid.update(fill2("LARGE_GUN", l_guns[:4]))
    mid.update(fill1("LARGE_UTILITY", utils12[6:12]))
    stern = {}
    stern.update(fill2("LARGE_GUN", l_guns[4:6]))
    stern.update(fill1("AUX_UTILITY", aux))
    return [
        ("TITAN_BOW", "bow", bow),
        ("TITAN_MID", "mid", mid),
        ("TITAN_STERN", "stern", stern),
    ]


def T(sections, required):
    return {"sections": sections, "required": required}


# --------------------------------------------------------------------------- #
# role / tier specifications
# --------------------------------------------------------------------------- #
DESIGNS = {
    "corvette_missile": {
        "label_zh": "炮击导弹护卫",
        "label_en": "Missile Corvette",
        "ship_size": "corvette",
        "desc_zh": (
            "对应4.5舰船设计图的“炮击导弹护卫”。三小型导弹槽加水晶甲，靠射程压制与骗点防御；"
            "4.5图注指出AI大量携带点防御后护卫舰已非主力，只适合前期打“冠军之锚”类竞赛、"
            "后期特定情况骗泰坦火力，不应与巡洋/战列混编。"
        ),
        "levels": {
            1: T(
                corv(["MISSILE_1"] * 3,
                     ["SMALL_SHIELD_1", "SMALL_ARMOR_1", "SMALL_ARMOR_1"],
                     ["REACTOR_BOOSTER_1"]),
                ["CORVETTE_FISSION_REACTOR", "SHIP_THRUSTER_1", "SENSOR_1",
                 "HYPER_DRIVE_1", "COMBAT_COMPUTER_ARTILLERY_BASIC"],
            ),
            2: T(
                corv(["MISSILE_3"] * 3,
                     ["SMALL_SHIELD_3", "SMALL_ARMOR_3", "SMALL_ARMOR_3"],
                     ["FIRE_CONTROL_1"]),
                ["CORVETTE_COLD_FUSION_REACTOR", "SHIP_THRUSTER_3", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_ARTILLERY_ADVANCED"],
            ),
            3: T(
                corv(["MISSILE_5"] * 3,
                     ["SMALL_CRYSTAL_ARMOR_2"] * 3,
                     ["FIRE_CONTROL_1"]),
                ["CORVETTE_ZERO_POINT_REACTOR", "SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_ARTILLERY_SAPIENT"],
            ),
        },
    },
    "frigate_stealth": {
        "label_zh": "隐身鱼雷雷击",
        "label_en": "Stealth Torpedo Frigate",
        "ship_size": "frigate",
        "desc_zh": (
            "对应4.5舰船设计图的“隐身鱼雷雷击”（雷击舰）。鱼雷核心+隐身装置+水晶甲，"
            "用于解决中期天灾和大部分利维坦/星神兽，靠隐身贴近打高爆发；不适合正面与AI主力对轰，"
            "后期可另行编队偷家或清理高价值目标。"
        ),
        "levels": {
            2: T(
                frig(["MISSILE_3"], "TORPEDO_2",
                     ["SMALL_CRYSTAL_ARMOR_1"] * 5,
                     ["CORVETTE_CLOAKING_2", "FIRE_CONTROL_1"]),
                ["CORVETTE_ANTIMATTER_REACTOR", "SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_TORPEDO_ADVANCED"],
            ),
            3: T(
                frig(["MISSILE_5"], "TORPEDO_3",
                     ["SMALL_CRYSTAL_ARMOR_2"] * 5,
                     ["CORVETTE_CLOAKING_3", "FIRE_CONTROL_1"]),
                ["CORVETTE_ZERO_POINT_REACTOR", "SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_TORPEDO_SAPIENT"],
            ),
        },
    },
    "cruiser_carrier": {
        "label_zh": "动能航母巡洋",
        "label_en": "Kinetic Carrier Cruiser",
        "ship_size": "cruiser",
        "desc_zh": (
            "对应4.5舰船设计图的“动能航母巡洋/动火航母巡洋”。巨炮舰艏装先进动能火炮，"
            "格纳库核心带先进型舰载机与双点防御，炮艇舰艉补旋风导弹；中后期核心主力，"
            "低损耗清理大部分AI与野怪。图注强调只需先进作战电脑（黄脑）与巡洋舰科技即可成型，"
            "无水晶甲时可用盾甲混搭；AI战列舰或虫灾较多时可改用“鱼雷航母巡洋”变体。"
        ),
        "levels": {
            1: T(
                cr_carrier(
                    "KINETIC_ARTILLERY_1",
                    ["POINT_DEFENCE_1", "POINT_DEFENCE_1"],
                    "STRIKE_CRAFT_HANGAR_1",
                    "SWARMER_MISSILE_1",
                    ["MEDIUM_ARMOR_2", "MEDIUM_ARMOR_2", "MEDIUM_SHIELD_2", "MEDIUM_SHIELD_2"],
                    ["MEDIUM_ARMOR_2", "MEDIUM_ARMOR_2", "MEDIUM_SHIELD_2", "MEDIUM_SHIELD_2"],
                    ["FIRE_CONTROL_1", "REACTOR_BOOSTER_1"],
                ),
                ["CRUISER_COLD_FUSION_REACTOR", "CRUISER_SHIP_THRUSTER_3", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_CARRIER_ADVANCED"],
            ),
            2: T(
                cr_carrier(
                    "KINETIC_ARTILLERY_2",
                    ["POINT_DEFENCE_2", "POINT_DEFENCE_2"],
                    "STRIKE_CRAFT_HANGAR_2",
                    "SWARMER_MISSILE_2",
                    ["MEDIUM_ARMOR_4", "MEDIUM_ARMOR_4", "MEDIUM_SHIELD_4", "MEDIUM_SHIELD_4"],
                    ["MEDIUM_ARMOR_4", "MEDIUM_ARMOR_4", "MEDIUM_SHIELD_4", "MEDIUM_SHIELD_4"],
                    ["FIRE_CONTROL_1", "AUTO_REPAIR"],
                ),
                ["CRUISER_ANTIMATTER_REACTOR", "CRUISER_SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_CARRIER_ADVANCED"],
            ),
            3: T(
                cr_carrier(
                    "KINETIC_ARTILLERY_2",
                    ["POINT_DEFENCE_3", "POINT_DEFENCE_3"],
                    "STRIKE_CRAFT_HANGAR_3",
                    "SWARMER_MISSILE_2",
                    ["MEDIUM_CRYSTAL_ARMOR_2"] * 4,
                    ["MEDIUM_CRYSTAL_ARMOR_2"] * 4,
                    ["FIRE_CONTROL_1", "AUTO_REPAIR"],
                ),
                ["CRUISER_ZERO_POINT_REACTOR", "CRUISER_SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_CARRIER_SAPIENT"],
            ),
        },
    },
    "cruiser_torpedo": {
        "label_zh": "鱼雷航母巡洋（对虫灾/战列）",
        "label_en": "Torpedo Carrier Cruiser",
        "ship_size": "cruiser",
        "desc_zh": (
            "对应4.5舰船设计图的动火航母巡洋备选：齐射舰艏换成鱼雷舰艏，装中子发射器（能量鱼雷）"
            "与小型导弹，保留格纳库核心和双点防御。图注说明打虫灾或AI战列舰较多时使用，"
            "利用鱼雷的高额船体/装甲伤害快速拆大船；不要与动能航母巡洋混编在同一舰队。"
        ),
        "levels": {
            2: T(
                cr_torpedo(
                    "ENERGY_TORPEDO_1",
                    ["MISSILE_3", "MISSILE_3"],
                    ["POINT_DEFENCE_2", "POINT_DEFENCE_2"],
                    "STRIKE_CRAFT_HANGAR_2",
                    ["MISSILE_3", "MISSILE_3"],
                    ["MEDIUM_ARMOR_4", "MEDIUM_ARMOR_4", "MEDIUM_SHIELD_4", "MEDIUM_SHIELD_4"],
                    ["MEDIUM_ARMOR_4", "MEDIUM_ARMOR_4", "MEDIUM_SHIELD_4", "MEDIUM_SHIELD_4"],
                    ["FIRE_CONTROL_1", "REACTOR_BOOSTER_2", "SHIELD_BOOSTER"],
                ),
                ["CRUISER_ANTIMATTER_REACTOR", "CRUISER_SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_CARRIER_ADVANCED"],
            ),
            3: T(
                cr_torpedo(
                    "ENERGY_TORPEDO_2",
                    ["MISSILE_5", "MISSILE_5"],
                    ["POINT_DEFENCE_3", "POINT_DEFENCE_3"],
                    "STRIKE_CRAFT_HANGAR_3",
                    ["MISSILE_5", "MISSILE_5"],
                    ["MEDIUM_CRYSTAL_ARMOR_2"] * 4,
                    ["MEDIUM_CRYSTAL_ARMOR_2"] * 4,
                    ["FIRE_CONTROL_1", "AUTO_REPAIR", "SHIELD_BOOSTER"],
                ),
                ["CRUISER_ZERO_POINT_REACTOR", "CRUISER_SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_CARRIER_SAPIENT"],
            ),
        },
    },
    "battleship_arc": {
        "label_zh": "电弧航母战列舰",
        "label_en": "Arc Carrier Battleship",
        "ship_size": "battleship",
        "desc_zh": (
            "对应4.5舰船设计图的“战列舰”：脊峰舰艏装聚能电弧发射器，航母核心带先进型舰载机，"
            "中部四门旋风导弹，舰艉大型伽马激光；终阶全水晶甲。对AI与野怪最通用的后排主力，"
            "电弧无视护盾并高概率绕过装甲直接打击船体；打堕落帝国时应改用护盾倾向的“动能能量战列舰”。"
        ),
        "levels": {
            2: T(
                bb_arc(
                    "ARC_EMITTER_1",
                    ["SWARMER_MISSILE_1"] * 4,
                    "STRIKE_CRAFT_HANGAR_2",
                    "LARGE_XRAY_LASER",
                    ["LARGE_SHIELD_4"] * 3 + ["LARGE_ARMOR_4"] * 3,
                    ["FIRE_CONTROL_1", "AUTO_REPAIR"],
                ),
                ["BATTLESHIP_ANTIMATTER_REACTOR", "BATTLESHIP_SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_ARTILLERY_ADVANCED"],
            ),
            3: T(
                bb_arc(
                    "ARC_EMITTER_2",
                    ["SWARMER_MISSILE_2"] * 4,
                    "STRIKE_CRAFT_HANGAR_3",
                    "LARGE_GAMMA_LASER",
                    ["LARGE_CRYSTAL_ARMOR_2"] * 6,
                    ["FIRE_CONTROL_1", "AUTO_REPAIR"],
                ),
                ["BATTLESHIP_ZERO_POINT_REACTOR", "BATTLESHIP_SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_ARTILLERY_SAPIENT"],
            ),
        },
    },
    "battleship_ke": {
        "label_zh": "动能能量战列舰（对堕落帝国）",
        "label_en": "Kinetic-Energy Battleship",
        "ship_size": "battleship",
        "desc_zh": (
            "对应4.5舰船设计图的“动能能量战列舰”。千兆级加农炮（X槽）+先进动能火炮+伽马激光"
            " +等离子加农炮，盾晶混搭且偏护盾，配护盾硬化器。图注定位为辅助型特化舰："
            "用于对抗堕落帝国、次元侵入者、合成女王和肃正协议等护盾/装甲均衡或偏高护盾的强敌，"
            "不用于对抗高倍天灾（天灾用全盾量子泰坦与电弧/鱼雷主力）。"
        ),
        "levels": {
            2: T(
                bb_ke(
                    "MASS_ACCELERATOR_1",
                    "KINETIC_ARTILLERY_1",
                    "LARGE_XRAY_LASER",
                    ["SWARMER_MISSILE_1", "SWARMER_MISSILE_1"],
                    "LARGE_PLASMA_2",
                    ["LARGE_SHIELD_4"] * 2 + ["LARGE_ARMOR_4"] + ["LARGE_SHIELD_4"] * 2 + ["LARGE_ARMOR_4"],
                    ["FIRE_CONTROL_1", "SHIELD_HARDENER_1"],
                ),
                ["BATTLESHIP_ANTIMATTER_REACTOR", "BATTLESHIP_SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_LINE_ADVANCED"],
            ),
            3: T(
                bb_ke(
                    "MASS_ACCELERATOR_2",
                    "KINETIC_ARTILLERY_2",
                    "LARGE_GAMMA_LASER",
                    ["SWARMER_MISSILE_2", "SWARMER_MISSILE_2"],
                    "LARGE_PLASMA_3",
                    ["LARGE_SHIELD_5"] * 2 + ["LARGE_CRYSTAL_ARMOR_2"] + ["LARGE_SHIELD_5"] * 2 + ["LARGE_CRYSTAL_ARMOR_2"],
                    ["FIRE_CONTROL_1", "SHIELD_HARDENER_2"],
                ),
                ["BATTLESHIP_ZERO_POINT_REACTOR", "BATTLESHIP_SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_LINE_SAPIENT"],
            ),
        },
    },
    "titan_shield": {
        "label_zh": "泰坦·全盾（量子去稳器）",
        "label_en": "Titan - Full Shield (Quantum Destabilizer)",
        "ship_size": "titan",
        "desc_zh": (
            "对应4.5舰船设计图的“泰坦（机械船）”战斗配置：只带泰坦光矛，副炮用低阶质量加速炮补位，"
            "全盾+护盾硬化+护盾电容，光环选量子去稳器（降低敌方射速）。图注建议打架/打天灾用全盾配置，"
            "光环在所在舰队生效；用于为电弧/航母主力提供减伤光环并补足泰坦级火力。"
        ),
        "levels": {
            2: T(
                titan(
                    "TITAN_LASER",
                    ["LARGE_MASS_DRIVER_3"] * 6,
                    ["LARGE_SHIELD_4"] * 12,
                    ["SHIELD_HARDENER_1", "SHIELD_BOOSTER", "AUTO_REPAIR"],
                ),
                ["TITAN_ANTIMATTER_REACTOR", "TITAN_SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_ARTILLERY_ADVANCED",
                 "SHIP_AURA_QUANTUM_DESTABILIZER"],
            ),
            3: T(
                titan(
                    "TITAN_LASER",
                    ["LARGE_MASS_DRIVER_1"] * 6,
                    ["LARGE_SHIELD_5"] * 12,
                    ["SHIELD_HARDENER_2", "SHIELD_BOOSTER", "AUTO_REPAIR"],
                ),
                ["TITAN_ZERO_POINT_REACTOR", "TITAN_SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_ARTILLERY_SAPIENT",
                 "SHIP_AURA_QUANTUM_DESTABILIZER"],
            ),
        },
    },
    "titan_crystal": {
        "label_zh": "泰坦·水晶甲（亚空间陷阱）",
        "label_en": "Titan - Crystal Armor (Subspace Snare)",
        "ship_size": "titan",
        "desc_zh": (
            "对应4.5舰船设计图的“泰坦（机械船）”常规配置：只带泰坦光矛，全水晶复合镀层，"
            "光环选亚空间陷阱（提高敌方紧急跃迁所需天数、降低脱战概率）。图注建议不打架时全水晶甲，"
            "成本低且无维护；亚空间陷阱用于留住敌方舰队，适合追击与围歼。"
        ),
        "levels": {
            2: T(
                titan(
                    "TITAN_LASER",
                    ["LARGE_MASS_DRIVER_3"] * 6,
                    ["LARGE_CRYSTAL_ARMOR_1"] * 12,
                    ["FIRE_CONTROL_1", "ARMOR_HARDENER_1", "AUTO_REPAIR"],
                ),
                ["TITAN_ANTIMATTER_REACTOR", "TITAN_SHIP_THRUSTER_4", "SENSOR_3",
                 "HYPER_DRIVE_2", "COMBAT_COMPUTER_ARTILLERY_ADVANCED",
                 "SHIP_AURA_SUBSPACE_SNARE"],
            ),
            3: T(
                titan(
                    "TITAN_LASER",
                    ["LARGE_MASS_DRIVER_1"] * 6,
                    ["LARGE_CRYSTAL_ARMOR_2"] * 12,
                    ["FIRE_CONTROL_1", "ARMOR_HARDENER_2", "AUTO_REPAIR"],
                ),
                ["TITAN_ZERO_POINT_REACTOR", "TITAN_SHIP_THRUSTER_4", "SENSOR_4",
                 "HYPER_DRIVE_3", "COMBAT_COMPUTER_ARTILLERY_SAPIENT",
                 "SHIP_AURA_SUBSPACE_SNARE"],
            ),
        },
    },
}

ROLE_ORDER = [
    "corvette_missile",
    "frigate_stealth",
    "cruiser_carrier",
    "cruiser_torpedo",
    "battleship_arc",
    "battleship_ke",
    "titan_shield",
    "titan_crystal",
]
