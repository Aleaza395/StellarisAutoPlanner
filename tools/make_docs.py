#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate data-derived Markdown tables for the SAP documentation."""
from __future__ import annotations

import re
import math
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import vanilla_data as vd
import fleet_gen
import planet_specs as ps
from design_specs import DESIGNS, ROLE_ORDER


def load_zh_loc():
    out = {}
    for f in (vd.VANILLA / "localisation" / "simp_chinese").glob("*.yml"):
        for line in vd.read_text(f).splitlines():
            m = re.match(r'^\s*([A-Za-z0-9_.]+):\d*\s*"(.*)"\s*$', line)
            if m:
                out.setdefault(m.group(1), m.group(2))
    return out


def cn_name(loc, key):
    v = loc.get(key, "")
    if not v or "$" in v:
        return key
    return v


def tidy(lines):
    text = "\n".join(lines)
    text = re.sub(r"(?<=[一-鿿]) +(?=[A-Za-z0-9])|(?<=[A-Za-z0-9]) +(?=[一-鿿])", "", text)
    assert not re.search(r"[□■]",text)
    return text


def esc(s):
    return str(s).replace("|", "\\|")


def main():
    data = vd.load_all()
    report = fleet_gen.validate_designs(data)
    assert not report["errors"], report["errors"]
    roles = report["roles"]
    loc = load_zh_loc()
    comps = data["components"]

    # ---------------- ship design matrix ----------------
    L = ["# 舰船设计对照表（生成文件）", ""]
    L.append("本表由 `tools/make_docs.py` 从 `tools/design_specs.py` 与本地4.6.2原版数据生成，与模组脚本中的 `sap_ship_designs.txt` 一一对应。")
    L.append("")
    L.append("- 档位：I=前期过渡，II=中期，III=终阶（需要该档位全部组件前置科技才会生成）。")
    L.append("- “余电”= 当前档位反应堆供电扣除所有组件能耗后的剩余电量。")
    L.append("- 先按科技和政体选定可用档位，再替换同角色的旧设计。III（格式塔）使用自律作战电脑。")
    L.append("")
    for role in ROLE_ORDER:
        spec = DESIGNS[role]
        L.append(f"## {spec['label_zh']}（`{role}`）")
        L.append("")
        L.append(spec["desc_zh"])
        L.append("")
        for level in sorted(roles[role]["levels"]):
            d = roles[role]["levels"][level]
            tier = {1:"I", 2:"II", 3:"III", 4:"III（格式塔）"}[level]
            L.append(f"### 档位{tier} · `{d['name']}`")
            L.append("")
            L.append(f"- 舰体：`{d['ship_size']}`")
            L.append(f"- 余电：{d['power']:.0f} / {d['reactor_cap']:.0f}")
            L.append(f"- 科技门槛数：{len(d['techs'])}")
            L.append("")
            L.append("| 区段 | 槽位 | 组件ID | 组件中文名 |")
            L.append("|---|---|---|---|")
            for tmpl, slot, ordered in d["sections"]:
                for sname, ckey in ordered:
                    L.append(f"| {tmpl} | {sname} | `{ckey}` | {esc(cn_name(loc, ckey))} |")
            for rkey in d["required"]:
                L.append(f"| 核心（required） | — | `{rkey}` | {esc(cn_name(loc, rkey))} |")
            L.append("")
            L.append("<details><summary>该档位要求的全部科技（" + str(len(d["techs"])) + "）</summary>")
            L.append("")
            L.append("、".join(f"`{t}`" for t in d["techs"]))
            L.append("")
            L.append("</details>")
            L.append("")
    (ROOT / "docs" / "舰船设计对照表.md").write_text(tidy(L) + "\n", encoding="utf-8")

    # ---------------- plan rules ----------------
    import planet_gen
    names_zh = vd.load_localisation("simp_chinese")
    P = ["# 星球方案规则表（生成文件）", ""]
    P.append("每月检查当前项目，完工后按下面的优先级选择下一项。")
    P.append("")
    P.append("- 同档与更高档建筑合计达标才跳过。特化槽被占时保留已有特化，继续尝试其他目标。")
    P.append("- 主体项目预算不足时等待。完工复查通过并确认数量增加后扣费，切换方案保留在建项目。")
    P.append("- 经济保护默认预留500矿物，优先补住房和舒适度。空岗达到500且无失业和住房缺口时，缓建填充区划。")
    P.append("- 建筑有战略资源维护费时，经济保护要求月结余覆盖新建筑的基础消耗。每个帝国每月最多完成一项此类工程。")
    P.append("")
    P.append("建筑成本与工期取自本地4.6.2原版定义（含矿物与战略资源）。")
    P.append("")
    P.append("## 方案代码与规则数")
    P.append("")
    P.append("| 代码 | 方案 | 主体规则 | 维护规则 |")
    P.append("|---|---|---|---|")
    for key in ps.PLAN_ORDER:
        P.append(
            f"| {ps.PLAN_CODE[key]} | {ps.PLAN_TEXT[key]['name_zh']} | "
            f"{len(ps.PLAN_RULES[key]['main'])} | {len(ps.PLAN_RULES[key]['maintenance'])} |"
        )
    P.append("")
    for key in ps.PLAN_ORDER:
        P.append(f"## {ps.PLAN_TEXT[key]['name_zh']}（`{key}`，代码 {ps.PLAN_CODE[key]}）")
        P.append("")
        P.append("### 主体目标（按优先级）")
        P.append("")
        P.append("| 序号 | 目标 | 说明 |")
        P.append("|---|---|---|")
        for i, st in enumerate(ps.PLAN_RULES[key]["main"]):
            act = planet_gen.rule_text(st, names_zh, "zh")
            kind = st[0]
            if kind == "city":
                desc = "已有任意城市区划（普通=district_city/蜂巢=district_hive/机械=district_nexus）视为满足；否则有空余区划格且满足预算时花500矿物建1座（16月）"
            elif kind == "district":
                desc = "至少1座；300矿物、8月；已有则满足；无空余区划格或机械帝国农业区划则跳过"
            elif kind == "fill":
                desc = "还有对应空余区划格时再建1座；城市=500矿物/16月（蜂巢/机械自动换城区），乡村=300矿物/8月；无空位即视为满足"
            elif kind == "zone":
                desc = "1000矿物、12月；已有目标数量则满足；缺对应区划或无空闲区划特化格则跳过；加不进去不扣费"
            elif kind == "bld":
                b = data["buildings"][st[1]]
                cost = "、".join(f"{k} {v}" for k, v in b["cost"].items())
                months = math.ceil(b["buildtime"] / 30)
                desc = f"成本 {cost}；工期 {months} 月；缺科技、无空闲建筑位则跳过；按同档与更高档合计数量判断"
            elif kind == "unity_basic":
                desc = "按政体自动选择：行政办公楼/寺庙/突触节点/上行链路节点（企业=企业文化馆）；400矿物、12月"
            elif kind == "unity_monument":
                desc = "按原版 add_memorial_1 分支：普通=先驱者纪念碑，企业=企业文化馆，蜂巢=感知站点，机械=模拟站点；纪念主义=长眠庇护所；熵饮者=对应抽提/虹吸建筑；400矿物、12月"
            else:
                desc = ""
            P.append(f"| {i} | {esc(act)} | {esc(desc)} |")
        P.append("")
        m = ps.PLAN_MAINTENANCE[key]
        P.append("### 维护规则（主体项目未能开工时按序尝试）")
        P.append("")
        P.append("- 每月按顺序评估：建筑链升级（到期复查旧档、科技和预算后替换，未确认增加时尝试恢复旧档）、补建可选建筑、凝聚力典藏库类建筑。")
        if m["upgrades"]:
            chains = "；".join(" → ".join(f"`{x}`" for x in ps.CHAINS[c]) for c in m["upgrades"])
            P.append(f"- 自动升级链：{chains}")
        else:
            P.append("- 自动升级链：无")
        if m["optional"]:
            P.append("- 可选补建：" + "、".join(f"`{x}`" for x in m["optional"]))
        if m.get("vault"):
            P.append("- 可选补建：凝聚力vault类建筑（普通=自新博物馆，唯心=信念堡垒，机械=阿尔法枢纽，企业=收藏宝库）")
        if not m["upgrades"] and not m["optional"] and not m.get("vault"):
            P.append("- 无后续自动维护")
        P.append("")
    (ROOT / "docs" / "星球方案步骤表.md").write_text(tidy(P) + "\n", encoding="utf-8")
    print("docs generated")


if __name__ == "__main__":
    main()
