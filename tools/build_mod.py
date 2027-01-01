#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the Stellaris Auto Planner (SAP) mod from the local specifications.

Usage:
    python tools/build_mod.py

It reads the installed Stellaris 4.6.2 data (read-only) to validate every id,
then writes the mod tree under mod/StellarisAutoPlanner.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
MOD = ROOT / "mod" / "StellarisAutoPlanner"
OUTER_MOD_DIR = ROOT / "mod"
sys.path.insert(0, str(TOOLS))

import vanilla_data
import fleet_gen
import planet_gen
import planet_specs
from design_specs import DESIGNS, ROLE_ORDER
from planet_specs import PLAN_CODE, PLAN_ORDER, PLAN_RULES, PLAN_TEXT


def write(path: Path, text: str, bom: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    enc = "utf-8-sig" if bom else "utf-8"
    # normalize to \n newlines; Stellaris accepts both LF and CRLF
    path.write_text(text.replace("\r\n", "\n"), encoding=enc, newline="\n")


def loc_escape(s: str) -> str:
    return s.replace('"', '\\"').replace("\n", "\\n")


def emit_loc(entries: list[tuple[str, str]]) -> str:
    lines = ["l_simp_chinese:"]
    for k, v in entries:
        lines.append(f' {k}: "{loc_escape(v)}"')
    return "\n".join(lines) + "\n"


def emit_loc_en(entries: list[tuple[str, str]]) -> str:
    lines = ["l_english:"]
    for k, v in entries:
        lines.append(f' {k}: "{loc_escape(v)}"')
    return "\n".join(lines) + "\n"


ROMAN = {1: "I", 2: "II", 3: "III", 4: "III (G)"}


def progress_stage_loc(lang: str, names: dict | None = None) -> list[tuple[str, str]]:
    """Loc keys for the progress event (one per main rule of each plan)."""
    names = names or {}
    E: list[tuple[str, str]] = []
    for key in PLAN_ORDER:
        main = PLAN_RULES[key]["main"]
        n = len(main)
        name = PLAN_TEXT[key]["name_zh" if lang == "zh" else "name_en"]
        for i, st in enumerate(main):
            txt = planet_gen.rule_text(st, names, lang)
            if lang == "zh":
                E.append((f"sap.pg.{key}.{i}", f"方案「{name}」主体目标 {i + 1}/{n}：{txt}"))
            else:
                E.append((f"sap.pg.{key}.{i}", f"{name} - main goal {i + 1}/{n}: {txt}"))
        if lang == "zh":
            E.append((f"sap.pg.{key}.done", f"方案「{name}」：主体目标已全部完成，正在自动维护（持续升级建筑链、补建可选建筑）。"))
        else:
            E.append((f"sap.pg.{key}.done", f"{name}: all main goals complete - maintaining automatically (upgrading chains, adding optional buildings)."))
    return E


def build_loc_zh(roles: dict, names: dict | None = None) -> list[tuple[str, str]]:
    E: list[tuple[str, str]] = []
    # ---------------- planet decisions ----------------
    E += [
        ("decision_sap_open_menu", "智能规划：选择殖民地建设方案"),
        ("decision_sap_progress", "智能规划：查看当前方案进度"),
        ("decision_sap_progress_desc",
         "查看当前方案、下一项优先目标、以及正在施工等待/已暂停/已转维护等状态。"),
        ("decision_sap_auto_design", "智能配装：自动跟随科技更新（开/关）"),
        ("decision_sap_auto_design_desc",
         "默认开启：每当解锁新科技，自动把 8 类舰船设计刷新到当前科技的最高可用档位，并在缺设计时补建。"
         "重新开启时会立即补建当前可用设计，再点一次可关闭。已建成的旧设计会先移除，同角色不会重复。"),
        ("decision_sap_pause", "智能规划：暂停/继续当前方案"),
        ("decision_sap_pause_desc", "暂停或恢复本殖民地的智能规划；暂停期间不推进、不扣资源，也暂停指派行政官。"),
        ("decision_sap_cancel", "智能规划：取消当前方案"),
        ("decision_sap_cancel_desc", "取消本殖民地的智能规划。已经建成的区划、城区和建筑保持不变。"),
    ]
    # ---------------- fleet decisions ----------------
    for role in ROLE_ORDER:
        spec = DESIGNS[role]
        E.append((f"decision_sap_design_{role}", f"智能配装：{spec['label_zh']}"))
        E.append((f"decision_sap_design_{role}_desc",
                  spec["desc_zh"] + " 点击后按当前科技自动选择最高可用档位（I/II/III）并生成或刷新该设计；"
                  "同角色的旧版设计会先被移除，不会重复堆积。按钮需要在首都行星的决议列表中点击。"))
    E += [
        ("decision_sap_refresh_all_designs", "智能配装：按当前科技刷新全部舰船设计"),
        ("decision_sap_refresh_all_designs_desc",
         "依次刷新本模组全部8个舰船设计角色：按当前已解锁科技选择每个角色可用的最高档位（I/II/III）。"
         "未解锁对应船体的角色会被跳过。建议每次解锁关键武器/装甲/作战电脑科技后点一次。"),
        ("decision_sap_fleet_advice", "智能配装：查看舰队编成建议"),
        ("decision_sap_fleet_advice_desc",
         "打开一份随当前科技阶段变化的舰队编成建议：前期护卫过渡、中期动能航母巡洋+隐身鱼雷雷击、"
         "后期电弧航母战列舰+泰坦、对堕落帝国用动能能量战列舰+全盾量子泰坦。"),
    ]
    # ---------------- events ----------------
    E += [
        ("sap.1.name", "智能规划：选择殖民地建设方案"),
        ("sap.1.a", "自动识别殖民地定位并启用方案（推荐）"),
        ("sap.1.b", "选择科研 / 凝聚力 / 首都方案"),
        ("sap.1.c", "选择工业 / 资源方案"),
        ("sap.1.d", "选择军事 / 辅助方案"),
        ("sap.1.e", "暂停 / 继续当前规划"),
        ("sap.1.f", "开启“自动接管新殖民地”（之后新殖民的星球自动套用自动识别方案）"),
        ("sap.1.g", "关闭“自动接管新殖民地”"),
        ("sap.2.name", "智能规划：科研 / 凝聚力 / 首都"),
        ("sap.2.desc", "选择本殖民地要采用的发展方案：\n• 首都综合：档案馆+混合工业+三资源，仅首都可用。\n• 科研星：双社会学研究特化区+三资源区划+研究建筑链。\n• 凝聚力星：双行政中心+三资源区划+凝聚力建筑。"),
        ("sap.2.a", "首都综合方案（仅首都可用）"),
        ("sap.2.b", "科研星方案"),
        ("sap.2.c", "凝聚力星方案"),
        ("sap.2.d", "返回主菜单"),
        ("sap.3.name", "智能规划：工业 / 资源"),
        ("sap.3.desc", "选择工业或资源方案：\n• 合金星：双重重工业区，主产合金。\n• 消费品星/混合工业星：需要消耗消费品。\n• 发电/采矿/农业星：双社会学研究特化区+主资源区划拉满+资源区建筑。"),
        ("sap.3.a", "合金星方案"),
        ("sap.3.b", "消费品星方案"),
        ("sap.3.c", "混合工业星方案"),
        ("sap.3.d", "发电星方案"),
        ("sap.3.e", "采矿星方案"),
        ("sap.3.f", "农业星方案"),
        ("sap.3.g", "返回主菜单"),
        ("sap.4.name", "智能规划：军事 / 辅助"),
        ("sap.4.a", "要塞星方案"),
        ("sap.4.b", "取消当前规划"),
        ("sap.4.c", "返回主菜单"),
    ]
    # plan started / complete descs
    for key in PLAN_ORDER:
        code = PLAN_CODE[key]
        t = PLAN_TEXT[key]
        E.append((f"sap.10.desc.{code}",
                  f"已为[Root.GetName]启用方案：{t['name_zh']}。\n\n{t['desc_zh']}\n\n"
                  "脚本从现在起每月按星球现状评估规则列表，自动建设并持续维护（升级建筑链、补建可选建筑）；"
                  "可随时在行星决议里查看进度、暂停、取消或重选方案。"))
        E.append((f"sap.11.desc.{code}",
                  f"[Root.GetName]的「{t['name_zh']}」主体目标已全部满足。方案继续保留，之后每月继续自动升级对应建筑链并补建可选建筑；"
                  "如需改建其他定位，直接在决议中重新选择方案即可。"))
    E += [
        ("sap.10.name", "智能规划：方案已启用"),
        ("sap.10.a", "开始执行"),
        ("sap.11.name", "智能规划：主体建设完成"),
        ("sap.11.a", "知道了"),
        ("sap.12.name", "智能规划：方案已取消"),
        ("sap.12.desc", "已取消[Root.GetName]的智能规划。已经建成的区划与建筑保持不变，可以随时重新选择方案。"),
        ("sap.12.a", "知道了"),
        ("sap.13.name", "智能规划：当前方案进度"),
        ("sap.13.paused", "状态：方案已暂停（暂停期间不推进、不扣资源；在行星决议里可继续）。"),
        ("sap.13.a", "知道了"),
        ("sap.31.name", "智能配装：自动跟随科技更新"),
        ("sap.31.desc.on", "已开启：每当解锁新科技，自动把 8 类舰船设计刷新到当前科技的最高可用档位，并在有空缺时自动补建设计。"),
        ("sap.31.desc.off", "已关闭：舰船设计只在你点「智能配装：…」或「按当前科技刷新全部舰船设计」时才会更新。"),
        ("sap.31.a", "知道了"),
    ]
    # design names
    for role in ROLE_ORDER:
        spec = DESIGNS[role]
        for level in sorted(roles[role]["levels"]):
            d = roles[role]["levels"][level]
            E.append((d["name"], f"SAP·{spec['label_zh']} {ROMAN[level]}"))
    # fleet advice
    E += [
        ("sap.30.name", "智能配装：舰队编成建议"),
        ("sap.30.desc",
         "按当前科技阶段给出的编成原则（源自4.5舰船设计图）：\n"
         "• 不要在同一支舰队里混编不同定位的舰船；不同速度、不同射程的船混编会互相拖累。\n"
         "• 屏卫（护卫/雷击舰）单独编队或只做诱饵；主力队由同类型的主力舰组成。\n"
         "• 泰坦单独一队跟主力走：量子去稳器给所在舰队提供敌方射速减益，亚空间陷阱拖住敌方跃迁。"),
        ("sap.30.desc.early",
         "当前阶段：尚未解锁巡洋舰。\n推荐：炮击导弹护卫10～20艘用于早期过渡与“冠军之锚”类竞赛；"
         "解锁定点防御的敌人变多后护卫舰正面战斗力有限，应尽快转向巡洋舰。"),
        ("sap.30.desc.mid",
         "当前阶段：已解锁巡洋舰，尚未解锁战列舰。\n"
         "推荐主力：动能航母巡洋（先进动能火炮+先进型舰载机+双点防御+旋风导弹）整队编成；"
         "单独编2～4艘隐身鱼雷雷击解决中期天灾、利维坦与高价值目标；"
         "AI战列舰或虫灾较多时可把部分巡洋换成鱼雷航母巡洋（中子鱼雷）。"),
        ("sap.30.desc.late",
         "当前阶段：已解锁战列舰，尚未解锁泰坦。\n"
         "推荐主力：电弧航母战列舰（聚能电弧发射器+先进型舰载机+旋风导弹，终阶全水晶甲）整队编成；"
         "巡洋舰转为辅助/清杂；隐身鱼雷雷击单独编队偷家或处理星神兽。"),
        ("sap.30.desc.end",
         "当前阶段：已解锁泰坦。\n"
         "推荐：每支主力队配1艘泰坦（不打架时用水晶甲+亚空间陷阱，打天灾时用全盾+量子去稳器），"
         "战列舰用全水晶甲电弧航母战列舰，巡洋舰补位，隐身鱼雷雷击单独编队。\n"
         "泰坦只带泰坦光矛，副炮仅作低阶补位，不要指望L副炮输出。"),
        ("sap.30.desc.crisis",
         "针对强敌：堕落帝国、次元侵入者、合成女王、肃正协议用动能能量战列舰（千兆级加农炮+先进动能火炮+伽马激光+等离子炮，偏护盾）并配全盾量子去稳泰坦；"
         "高倍天灾让全盾泰坦随主力行动；虫灾靠点防御/舰载机与鱼雷航母清理；不要用动能能量战列舰硬打天灾。"),
        ("sap.30.a", "明白了"),
        ("ADD_SHIP_DESIGN_EFFECT", "向帝国添加舰船设计"),
        ("REMOVE_SHIP_DESIGN_EFFECT", "从帝国移除舰船设计"),
    ]
    E += progress_stage_loc("zh", names)
    return E


def build_loc_en(roles: dict, names: dict | None = None) -> list[tuple[str, str]]:
    E: list[tuple[str, str]] = []
    E += [
        ("decision_sap_open_menu", "Smart Planner: Choose a Colony Plan"),
        ("decision_sap_progress", "Smart Planner: View Plan Progress"),
        ("decision_sap_progress_desc", "Shows the current plan, the next priority goal, and whether it is building, waiting, paused or in maintenance."),
        ("decision_sap_auto_design", "Smart Loadout: Auto-Follow Technology (on/off)"),
        ("decision_sap_auto_design_desc",
         "On by default: whenever a new technology is unlocked, all 8 SAP ship roles are refreshed to the highest available tier and missing roles are created. "
         "Re-enabling it also fills currently available designs immediately. Click again to turn it off. Older designs of the same role are removed first, so roles never stack up."),
        ("decision_sap_pause", "Smart Planner: Pause / Resume"),
        ("decision_sap_pause_desc", "Pauses or resumes the planner on this colony. Nothing is advanced or deducted and no governor is assigned while paused."),
        ("decision_sap_cancel", "Smart Planner: Cancel Current Plan"),
        ("decision_sap_cancel_desc", "Cancels the planner on this colony. Everything already built is kept."),
    ]
    for role in ROLE_ORDER:
        spec = DESIGNS[role]
        E.append((f"decision_sap_design_{role}", f"Smart Loadout: {spec['label_en']}"))
        E.append((f"decision_sap_design_{role}_desc",
                  "Generates or refreshes this fleet design using the highest tier (I/II/III) currently unlocked by technology. "
                  "An older design of the same role is removed first. Available on the capital planet."))
    E += [
        ("decision_sap_refresh_all_designs", "Smart Loadout: Refresh All Ship Designs"),
        ("decision_sap_refresh_all_designs_desc",
         "Refreshes all 8 SAP fleet roles to the highest tier currently unlocked. Roles whose hull is not yet researched are skipped."),
        ("decision_sap_fleet_advice", "Smart Loadout: Fleet Composition Advice"),
        ("decision_sap_fleet_advice_desc", "Opens a fleet composition advisory that changes with your current technology era."),
        ("sap.1.name", "Smart Planner: Choose a Colony Plan"),
        ("sap.1.a", "Auto-detect the colony role and start (recommended)"),
        ("sap.1.b", "Research / Unity / Capital plans"),
        ("sap.1.c", "Industry / Resource plans"),
        ("sap.1.d", "Military / Utility plans"),
        ("sap.1.e", "Pause / resume current plan"),
        ("sap.1.f", "Enable auto-plan for new colonies (future colonies use the auto-detect plan)"),
        ("sap.1.g", "Disable auto-plan for new colonies"),
        ("sap.2.name", "Smart Planner: Research / Unity / Capital"),
        ("sap.2.desc", "Choose a plan: Capital (archive + mixed industry + resources, capital only), Research (two society research zones + core resources + labs), Unity (two unity zones + core resources + unity buildings)."),
        ("sap.2.a", "Capital plan (capital only)"),
        ("sap.2.b", "Research plan"),
        ("sap.2.c", "Unity plan"),
        ("sap.2.d", "Back to main menu"),
        ("sap.3.name", "Smart Planner: Industry / Resources"),
        ("sap.3.desc", "Choose an industry or resource plan: foundry, factory, mixed industry, generator, mining or farming."),
        ("sap.3.a", "Foundry plan"),
        ("sap.3.b", "Factory plan"),
        ("sap.3.c", "Mixed industry plan"),
        ("sap.3.d", "Generator plan"),
        ("sap.3.e", "Mining plan"),
        ("sap.3.f", "Farming plan"),
        ("sap.3.g", "Back to main menu"),
        ("sap.4.name", "Smart Planner: Military / Utility"),
        ("sap.4.a", "Fortress plan"),
        ("sap.4.b", "Cancel current plan"),
        ("sap.4.c", "Back to main menu"),
    ]
    for key in PLAN_ORDER:
        code = PLAN_CODE[key]
        t = PLAN_TEXT[key]
        E.append((f"sap.10.desc.{code}",
                  f"Plan enabled on [Root.GetName]: {t['name_en']}.\n\n"
                  "The planner now re-evaluates its rules against the colony state every month, building and maintaining forever. "
                  "View progress, pause, cancel or pick another plan from the planet decisions."))
        E.append((f"sap.11.desc.{code}",
                  f"All main goals of {t['name_en']} on [Root.GetName] are met. The plan stays active for automatic upgrades and optional buildings."))
    E += [
        ("sap.10.name", "Smart Planner: Plan Enabled"),
        ("sap.10.a", "Begin"),
        ("sap.11.name", "Smart Planner: Main Construction Complete"),
        ("sap.11.a", "Acknowledged"),
        ("sap.12.name", "Smart Planner: Plan Cancelled"),
        ("sap.12.desc", "The smart plan on [Root.GetName] was cancelled. Existing districts and buildings are kept."),
        ("sap.12.a", "Acknowledged"),
        ("sap.13.name", "Smart Planner: Current Plan Progress"),
        ("sap.13.paused", "Status: plan is paused (nothing advances or is deducted; resume from the planet decisions)."),
        ("sap.13.a", "Acknowledged"),
        ("sap.31.name", "Smart Loadout: Auto-Follow Technology"),
        ("sap.31.desc.on", "Enabled: whenever a new technology is unlocked, all 8 SAP ship roles are refreshed to the highest available tier and missing roles are created."),
        ("sap.31.desc.off", "Disabled: ship designs are only refreshed when you click a Smart Loadout decision or Refresh All."),
        ("sap.31.a", "Acknowledged"),
    ]
    for role in ROLE_ORDER:
        spec = DESIGNS[role]
        for level in sorted(roles[role]["levels"]):
            d = roles[role]["levels"][level]
            E.append((d["name"], f"SAP {spec['label_en']} {ROMAN[level]}"))
    E += [
        ("sap.30.name", "Smart Loadout: Fleet Composition Advice"),
        ("sap.30.desc",
         "Composition principles taken from the 4.5 fleet-design chart:\n"
         "• Do not mix different roles in one fleet; ships of different speeds and ranges drag each other down.\n"
         "• Keep escorts (corvettes/frigates) in separate fleets; main fleets should be homogeneous.\n"
         "• Attach a Titan to the main fleet: Quantum Destabilizer debuffs enemy fire rate fleet-wide; Subspace Snare stops enemies from disengaging."),
        ("sap.30.desc.early",
         "Era: no cruisers yet. Use 10-20 missile corvettes as an early stopgap and for competitions; switch to cruisers as soon as possible."),
        ("sap.30.desc.mid",
         "Era: cruisers, no battleships yet. Main line: Kinetic Carrier Cruisers (kinetic artillery, strike craft, point defence, swarmer missiles). "
         "Keep 2-4 Stealth Torpedo Frigates in a separate fleet for leviathans and mid-game crises. Switch some cruisers to the torpedo variant against Prethoryn or battleship-heavy AI."),
        ("sap.30.desc.late",
         "Era: battleships, no titans yet. Main line: Arc Carrier Battleships with full crystal armor; cruisers become support; stealth torpedo frigates stay in their own fleet."),
        ("sap.30.desc.end",
         "Era: titans unlocked. One Titan per main fleet (crystal armor + Subspace Snare in peacetime, full shields + Quantum Destabilizer against crises), Arc Carrier Battleships as the line, cruisers as filler."),
        ("sap.30.desc.crisis",
         "Against Fallen Empires, Extradimensionals, the Synthetic Queen and the Contingency use Kinetic-Energy Battleships with shield-leaning defences plus a full-shield Quantum Titan. Do not use Kinetic-Energy Battleships against high-multiplier crises; use the full-shield Titan and torpedo/arc lines instead."),
        ("sap.30.a", "Understood"),
        ("ADD_SHIP_DESIGN_EFFECT", "Add a ship design to the empire"),
        ("REMOVE_SHIP_DESIGN_EFFECT", "Remove a ship design from the empire"),
    ]
    E += progress_stage_loc("en", names)
    return E


def emit_event_file(data) -> str:
    lines = []
    lines.append("namespace = sap")
    lines.append("")
    # main menu
    lines += [
        "planet_event = {",
        "\tid = sap.1",
        "\ttitle = sap.1.name",
        "\tdesc = sap.1.desc",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.1.a sap_plan_auto = yes }",
        "\toption = { name = sap.1.b planet_event = { id = sap.2 } }",
        "\toption = { name = sap.1.c planet_event = { id = sap.3 } }",
        "\toption = { name = sap.1.d planet_event = { id = sap.4 } }",
        "\toption = { name = sap.1.e trigger = { has_planet_flag = sap_plan_active } sap_toggle_pause = yes }",
        "\toption = {",
        "\t\tname = sap.1.f",
        "\t\ttrigger = { owner = { NOT = { has_country_flag = sap_auto_colonies } } }",
        "\t\towner = {",
        "\t\t\tset_country_flag = sap_auto_colonies",
        "\t\t}",
        "\t}",
        "\toption = {",
        "\t\tname = sap.1.g",
        "\t\ttrigger = { owner = { has_country_flag = sap_auto_colonies } }",
        "\t\towner = { remove_country_flag = sap_auto_colonies }",
        "\t}",
        "}",
        "",
        "planet_event = {",
        "\tid = sap.2",
        "\ttitle = sap.2.name",
        "\tdesc = sap.2.desc",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.2.a trigger = { is_capital = yes } sap_plan_start_capital = yes }",
        "\toption = { name = sap.2.b sap_plan_start_research = yes }",
        "\toption = { name = sap.2.c sap_plan_start_unity = yes }",
        "\toption = { name = sap.2.d planet_event = { id = sap.1 } }",
        "}",
        "",
        "planet_event = {",
        "\tid = sap.3",
        "\ttitle = sap.3.name",
        "\tdesc = sap.3.desc",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.3.a sap_plan_start_foundry = yes }",
        "\toption = { name = sap.3.b trigger = { owner = { country_uses_consumer_goods = yes } } sap_plan_start_factory = yes }",
        "\toption = { name = sap.3.c trigger = { owner = { country_uses_consumer_goods = yes } } sap_plan_start_industry = yes }",
        "\toption = { name = sap.3.d sap_plan_start_energy = yes }",
        "\toption = { name = sap.3.e sap_plan_start_mining = yes }",
        "\toption = { name = sap.3.f trigger = { owner = { is_machine_empire = no } } sap_plan_start_farming = yes }",
        "\toption = { name = sap.3.g planet_event = { id = sap.1 } }",
        "}",
        "",
        "planet_event = {",
        "\tid = sap.4",
        "\ttitle = sap.4.name",
        "\tdesc = sap.4.desc",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.4.a sap_plan_start_fortress = yes }",
        "\toption = { name = sap.4.b trigger = { has_planet_flag = sap_plan_active } sap_cancel_plan = yes }",
        *planet_gen.settings_options(),
        "\toption = { name = sap.4.c planet_event = { id = sap.1 } }",
        "}",
        "",
    ]
    # plan started
    lines += [
        "planet_event = {",
        "\tid = sap.10",
        "\ttitle = sap.10.name",
    ]
    for key in PLAN_ORDER:
        code = PLAN_CODE[key]
        lines += [
            "\tdesc = {",
            f"\t\ttrigger = {{ check_variable = {{ which = sap_plan value = {code} }} }}",
            f"\t\ttext = sap.10.desc.{code}",
            "\t}",
        ]
    lines += [
        "\tis_triggered_only = yes",
        "\toption = { name = sap.10.a }",
        "}",
        "",
        "planet_event = {",
        "\tid = sap.11",
        "\ttitle = sap.11.name",
    ]
    for key in PLAN_ORDER:
        code = PLAN_CODE[key]
        lines += [
            "\tdesc = {",
            f"\t\ttrigger = {{ check_variable = {{ which = sap_plan value = {code} }} }}",
            f"\t\ttext = sap.11.desc.{code}",
            "\t}",
        ]
    lines += [
        "\tis_triggered_only = yes",
        "\toption = { name = sap.11.a }",
        "}",
        "",
        "planet_event = {",
        "\tid = sap.12",
        "\ttitle = sap.12.name",
        "\tdesc = sap.12.desc",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.12.a }",
        "}",
        "",
        planet_gen.driver_events(),
        "# Hidden technology hook: keeps the SAP fleet designs at the best tier.",
        "country_event = {",
        "\tid = sap.22",
        "\thide_window = yes",
        "\tis_triggered_only = yes",
        "\ttrigger = {",
        "\t\tis_ai = no",
        "\t\tis_wilderness_empire = no country_uses_bio_ships = no",
        "\t\tNOT = { has_country_flag = sap_no_auto_design }",
        "\t}",
        "\timmediate = {",
        "\t\tsap_auto_refresh_designs = yes",
        "\t}",
        "}",
        "",
    ]
    lines += [
        "planet_event = {",
        "\tid = sap.13",
        "\tpicture = GFX_evt_colony_settlement",
        "\ttitle = sap.13.name",
    ]
    for key in PLAN_ORDER:
        code = PLAN_CODE[key]
        main = PLAN_RULES[key]["main"]
        for i in range(len(main)):
            lines += [
                "\tdesc = {",
                f"\t\ttrigger = {{ check_variable = {{ which = sap_plan value = {code} }} check_variable = {{ which = sap_stage value = {i} }} }}",
                f"\t\ttext = sap.pg.{key}.{i}",
                "\t}",
            ]
        lines += [
            "\tdesc = {",
            f"\t\ttrigger = {{ check_variable = {{ which = sap_plan value = {code} }} check_variable = {{ which = sap_stage value = -1 }} }}",
            f"\t\ttext = sap.pg.{key}.done",
            "\t}",
        ]
    lines += [
        *planet_gen.reason_descriptions(data),
        "\tdesc = { trigger = { has_planet_flag = sap_plan_paused } text = sap.13.paused }",
        "\tdesc = { trigger = { NOT = { has_planet_flag = sap_plan_paused } check_variable = { which = sap_wait value >= 1 } } text = sap.13.waiting }",
        "\tdesc = { trigger = { NOT = { has_planet_flag = sap_plan_paused } check_variable = { which = sap_wait value = 0 } check_variable = { which = sap_reason value = 0 } check_variable = { which = sap_failure value = 0 } } text = sap.13.working }",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.13.a }",
        "}",
        "",
        "country_event = {",
        "\tid = sap.31",
        "\tpicture = GFX_evt_star_chart",
        "\ttitle = sap.31.name",
        "\tdesc = { trigger = { has_country_flag = sap_no_auto_design } text = sap.31.desc.off }",
        "\tdesc = { trigger = { NOT = { has_country_flag = sap_no_auto_design } } text = sap.31.desc.on }",
        "\tis_triggered_only = yes",
        "\toption = { name = sap.31.a }",
        "}",
        "",
    ]
    lines.append(fleet_gen.FLEET_ADVICE_EVENT.strip())
    lines.append("")
    text = "\n".join(lines)
    # 4.6.2 logs "Event ... has no pictures" for every visible event without one.
    for eid in ("sap.1", "sap.2", "sap.3", "sap.4", "sap.10", "sap.11", "sap.12"):
        needle = f"\tid = {eid}\n\ttitle = "
        assert needle in text, eid
        text = text.replace(needle, f"\tid = {eid}\n\tpicture = GFX_evt_colony_settlement\n\ttitle = ", 1)
    return text


def main():
    print("Loading vanilla Stellaris data from:", vanilla_data.VANILLA)
    data = vanilla_data.load_all()
    report = fleet_gen.validate_designs(data)
    if report["errors"]:
        print("DESIGN VALIDATION FAILED:")
        for e in report["errors"]:
            print("  -", e)
        raise SystemExit(1)
    print(f"Design validation passed for {len(report['roles'])} roles / "
          f"{sum(len(r['levels']) for r in report['roles'].values())} designs; warnings: {len(report['warnings'])}")
    for w in report["warnings"]:
        print("  warn:", w)
    roles = report["roles"]
    names_zh = vanilla_data.load_localisation("simp_chinese")
    names_en = vanilla_data.load_localisation("english")

    # ---------- validate planet ids against vanilla ----------
    problems = []
    for fam, variants in planet_specs.ZONE_VARIANTS.items():
        for cond, zone, district in variants:
            if zone is not None and zone not in data["zones"]:
                problems.append(f"zone helper {fam}: unknown zone {zone}")
            if district not in data["districts"]:
                problems.append(f"zone helper {fam}: unknown district {district}")
    for key, steps in planet_specs.PLAN_STEPS.items():
        for st in steps:
            if st[0] == "district" and st[1] not in data["districts"]:
                problems.append(f"plan {key}: unknown district {st[1]}")
            if st[0] == "fill" and st[1] not in data["districts"]:
                problems.append(f"plan {key}: unknown fill district {st[1]}")
            if st[0] == "zone" and st[1] not in planet_specs.ZONE_VARIANTS:
                problems.append(f"plan {key}: unknown zone family {st[1]}")
            if st[0] == "bld" and st[1] not in data["buildings"]:
                problems.append(f"plan {key}: unknown building {st[1]}")
    for b in planet_specs.all_used_buildings():
        if b not in data["buildings"]:
            problems.append(f"used building missing: {b}")
    for b in planet_specs.optional_buildings():
        if b not in data["buildings"]:
            problems.append(f"optional building missing: {b}")
    for b in list(planet_specs.UNITY_BASIC.values()) + list(planet_specs.UNITY_MONUMENT.values()) + list(planet_specs.UNITY_VAULT.values()):
        bb = b[0] if isinstance(b, tuple) else b
        if bb not in data["buildings"]:
            problems.append(f"unity helper building missing: {bb}")
    for members in planet_specs.CHAINS.values():
        for b in members:
            if b not in data["buildings"]:
                problems.append(f"chain building missing: {b}")
    if problems:
        print("PLAN ID VALIDATION FAILED:")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)
    print("Plan id validation passed.")

    # ---------- write files ----------
    write(MOD / "common" / "global_ship_designs" / "sap_ship_designs.txt", fleet_gen.emit_global_designs(roles))
    write(MOD / "common" / "scripted_triggers" / "sap_triggers.txt", fleet_gen.emit_fleet_triggers(roles) + "\n" + planet_gen.emit_triggers())
    write(MOD / "common" / "scripted_effects" / "sap_fleet_effects.txt", fleet_gen.emit_fleet_effects(roles))
    write(MOD / "common" / "scripted_effects" / "sap_planet_helpers.txt", planet_gen.emit_helpers(data))
    write(MOD / "common" / "scripted_effects" / "sap_planet_steps.txt", planet_gen.emit_steps())
    write(MOD / "common" / "decisions" / "sap_planet_decisions.txt", planet_gen.emit_planet_decisions())
    write(MOD / "common" / "decisions" / "sap_fleet_decisions.txt", fleet_gen.emit_fleet_decisions(roles))
    write(MOD / "common" / "on_actions" / "sap_on_actions.txt", planet_gen.emit_on_actions())
    write(MOD / "events" / "sap_events.txt", emit_event_file(data))
    write(MOD / "localisation" / "simp_chinese" / "sap_l_simp_chinese.yml", emit_loc(list((dict(build_loc_zh(roles, names_zh)) | planet_gen.extra_loc(data, True)).items())), bom=True)
    write(MOD / "localisation" / "english" / "sap_l_english.yml", emit_loc_en(list((dict(build_loc_en(roles, names_en)) | planet_gen.extra_loc(data, False)).items())), bom=True)

    # descriptors
    descriptor_lines = [
        'version="2.1.3"',
        "tags={",
        '\t"Gameplay"',
        '\t"Economy"',
        '\t"Spaceships"',
        "}",
        'name="Stellaris Auto Planner (SAP)"',
        'supported_version="v4.6.*"',
    ]
    write(MOD / "descriptor.mod", "\n".join(descriptor_lines) + "\n")
    outer_lines = descriptor_lines + ['path="mod/StellarisAutoPlanner"']
    write(OUTER_MOD_DIR / "StellarisAutoPlanner.mod", "\n".join(outer_lines) + "\n")

    # report
    rep = {
        "vanilla": "4.6.2",
        "designs": {
            role: {
                ("3_gestalt" if level == 4 else str(level)): {
                    "name": d["name"],
                    "tech_count": len(d["techs"]),
                    "techs": d["techs"],
                    "power": d["power"],
                    "reactor_cap": d["reactor_cap"],
                }
                for level, d in sorted(roles[role]["levels"].items())
            }
            for role in ROLE_ORDER if role in roles
        },
        "design_warnings": report["warnings"],
        "plans": {
            k: {
                "steps": len(planet_specs.PLAN_STEPS[k]),
                "main_rules": len(planet_specs.PLAN_RULES[k]["main"]),
                "maintenance_rules": len(planet_specs.PLAN_RULES[k]["maintenance"]),
            }
            for k in planet_specs.PLAN_ORDER
        },
        "files_written": sorted(str(p.relative_to(ROOT)) for p in MOD.rglob("*") if p.is_file()),
    }
    (ROOT / "dist").mkdir(exist_ok=True)
    write(ROOT / "dist" / "build_report.json", json.dumps(rep, ensure_ascii=False, indent=2))
    print("Mod written to", MOD)


if __name__ == "__main__":
    main()
