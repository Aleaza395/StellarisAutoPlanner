"""Offline regression checks. Interpret only the emitted SAP subset, with stub engine operations."""
import operator
import re
import unittest
from collections import Counter
from pathlib import Path

import planet_gen as pg
import vanilla_data
from design_specs import ROLE_ORDER

MOD = Path(__file__).resolve().parents[1] / "mod/StellarisAutoPlanner"
OPS = {"=":operator.eq, "<":operator.lt, ">":operator.gt, ">=":operator.ge, "<=":operator.le}


def parse(s):
    # Preserve repeated keys and order, including if/else_if/else chains.
    tokens = iter(re.findall(r"[{}]|[^\s{}]+", re.sub(r"(?m)#.*$", "", s)))

    def group():
        result = []
        for key in tokens:
            if key == "}":
                break
            op, val = next(tokens), next(tokens)
            assert op in OPS, (key, op)
            result.append((key, op, group() if val == "{" else val))
        return result
    return group()


def field(lst, name):
    return next(v for k, _, v in lst if k == name)


def read(path):
    return (MOD/path).read_text(encoding="utf-8-sig")


SCRIPTS = {}
for path in ("scripted_effects/sap_planet_helpers", "scripted_effects/sap_planet_steps", "scripted_triggers/sap_triggers"):
    SCRIPTS.update({k:v for k, _, v in parse(read("common/"+path+".txt"))})
EVENTS = {field(v, "id"):v for k, _, v in parse(read("events/sap_events.txt")) if k.endswith("_event")}
DATA = vanilla_data.load_all()


class Colony:
    """One owned standard colony. A failed add is simulated independently of slot checks."""
    def __init__(self):
        self.flags = {"sap_plan_active"}
        self.v = Counter(sap_plan=2)
        self.n = Counter()
        self.resources = Counter(minerals=5000, exotic_gases=1000)
        self.income = Counter(exotic_gases=10)
        self.facts = {"uses_district_set":"standard", "is_regular_empire":"yes",
                      "exists":"leader", "country_uses_consumer_goods":"yes"}
        self.slots = Counter()
        self.refuse = set()
        self.queued = set()
        self.tech = set()
        self.denied = set()

    def number(self, val):
        return int(val) if re.fullmatch(r"-?\d+", val) else self.v[val.removeprefix("owner.")]

    def test(self, cond):
        return all(self.one(*t) for t in cond)

    def one(self, k, op, v):
        if k == "NOT": return not self.test(v)
        if k == "OR": return any(self.one(*t) for t in v)
        if k == "NOR": return not any(self.one(*t) for t in v)
        if k in ("owner", "AND", "any_owned_colony"): return self.test(v)
        if k.startswith("sap_"): return self.test(SCRIPTS[k])
        if k in ("has_country_flag","has_planet_flag"): return v in self.flags
        if k == "is_variable_set": return v in self.v
        if k in ("has_district","has_building"): return self.n[v] > 0
        if k == "has_free_slot_for_building": return v not in self.denied
        if k == "has_building_construction": return v in self.queued
        if k == "has_technology": return v in self.tech
        if isinstance(v, list):
            _, how, threshold = next(t for t in v if t[0] == "value")
            store, attr = {
                "check_variable":(self.v,"which"), "num_buildings":(self.n,"type"),
                "num_districts":(self.n,"type"), "num_zones":(self.n,"type"),
                "num_free_districts":(self.slots,"type"), "num_unspecialized_districts":(self.slots,"type"),
                "resource_income_compare":(self.income,"resource"), "resource_stockpile_compare":(self.resources,"resource")
            }[k]
            return OPS[how](store[field(v,attr)], self.number(threshold))
        if k in ("free_amenities","free_jobs","free_housing","num_unemployed"):
            return OPS[op](self.facts.get(k,0),int(v))
        return self.facts.get(k,"no") == v

    def run(self, steps, plan=None):
        taken = False
        for k, _, v in steps:
            if k in ("if","else_if","else"):
                if k == "if": taken = False
                if not taken and (k == "else" or self.test(field(v,"limit"))):
                    taken = True
                    self.run(v if k=="else" else v[1:],plan)
            elif k.startswith("sap_"):
                self.run(SCRIPTS[k],field(v,"PLAN") if isinstance(v,list) else None)
            elif k in ("owner","planet","colony"): self.run(v)
            elif k == "every_owned_colony":
                if self.test(field(v,"limit")): self.run(v[1:])
            elif k in ("set_country_flag","set_planet_flag"): self.flags.add(v)
            elif k in ("remove_country_flag","remove_planet_flag"): self.flags.discard(v)
            elif k in ("set_variable","change_variable","subtract_variable"):
                key, value = field(v,"which"), field(v,"value")
                x = self.number(plan if value == "$PLAN$" else value)
                self.v[key] = x if k=="set_variable" else self.v[key] + (-x if k=="subtract_variable" else x)
            elif k == "export_resource_stockpile_to_variable":
                self.v[field(v,"variable")] = self.resources[field(v,"resource")]
            elif k == "export_trigger_value_to_variable":
                self.v[field(v,"variable")] = self.n[field(field(v,"parameters"),"type")]
            elif k == "remove_building": self.n[v] -= 1
            elif k in ("add_district","add_building","add_zone"):
                item = field(v,"zone") if k=="add_zone" else v
                if item not in self.refuse: self.n[item] += 1
            elif k == "add_resource":
                for resource, _, amount in v: self.resources[resource] += int(amount)
            elif k not in ("planet_event","ceiling_variable"): raise AssertionError(k)

    def pulse(self):
        event = EVENTS["sap.20"]
        if self.test(field(event,"trigger")): self.run(field(event,"immediate"))


class Regression(unittest.TestCase):
    def setUp(self):
        self.c = Colony()
        self.c.slots["district_city"] = 3

    def test_legacy_recovery_and_pause(self):
        c = self.c
        c.v["sap_wait"] = 2
        c.flags.add("sap_plan_paused")
        c.pulse()
        self.assertIn("sap_has_plan",c.flags)
        self.assertEqual(c.v["sap_wait"],2)
        c.run(SCRIPTS["sap_toggle_pause"])
        c.pulse()
        self.assertEqual(c.v["sap_wait"],1)
        c.pulse()
        self.assertEqual((c.v["sap_wait"],c.resources["minerals"]),(16,5000))

    def test_switch_keeps_project_and_charges_on_exact_month(self):
        c = self.c
        c.pulse()
        for i in range(15): c.pulse()
        self.assertEqual((c.v["sap_wait"],c.n["district_city"],c.resources["minerals"]),(1,0,5000))
        c.run(SCRIPTS["sap_plan_start_foundry"])
        self.assertEqual((c.v["sap_wait"],c.v["sap_plan"]),(1,4))
        c.pulse()
        self.assertEqual((c.n["district_city"],c.resources["minerals"]),(1,4500))

    def test_cancel_and_transfer(self):
        for op in (SCRIPTS["sap_cancel_plan"],field(EVENTS["sap.24"],"immediate")):
            c = Colony()
            c.slots["district_city"] = 3
            c.pulse()
            c.flags.add("sap_auto_colonies")
            c.run(op)
            c.pulse()
            self.assertNotIn("sap_plan_active",c.flags)
            self.assertEqual((c.v["sap_wait"],c.v["sap_job"],c.resources["minerals"]),(0,0,5000))

    def test_budget_retry(self):
        c = self.c
        c.pulse()
        c.resources["minerals"] = 999
        for i in range(16): c.pulse()
        self.assertEqual((c.v["sap_wait"],c.v["sap_short"],c.resources["minerals"]),(0,1,999))
        self.assertGreater(c.v["sap_job"],0)
        c.resources["minerals"] += 1
        c.pulse()
        self.assertEqual(c.resources["minerals"],500)

    def test_slot_and_queue_recheck(self):
        c = self.c
        c.pulse()
        c.slots.clear()
        for i in range(16): c.pulse()
        self.assertEqual((c.n["district_city"],c.resources["minerals"]),(0,5000))
        j = next(pg.jobs(("bld","building_research_lab_1",3)))
        c.tech.update(DATA["buildings"][j.item]["prereq"])
        c.queued.add(j.item)
        c.run(SCRIPTS["sap_start_"+str(j.code)])
        self.assertEqual(c.v["sap_job"],0)

    def test_mixed_tier_counts(self):
        for j in pg.catalog().values():
            if j.target <= 1 or j.item not in pg.CHAIN_OF: continue
            chain = pg.CHAINS[pg.CHAIN_OF[j.item]]
            c = Colony()
            c.n[chain[-1]] = 1
            cond = parse(pg.at_least(j.item,j.target))
            self.assertFalse(c.test(cond),j)
            c.n[j.item] += j.target-1
            self.assertTrue(c.test(cond),j)

    def test_upgrade_failure_and_success(self):
        j = next(pg.jobs(("upgrade","building_research_lab_1","building_research_lab_2")))
        cost, _ = j.details(DATA)
        for fail in (True,False):
            c = Colony()
            c.tech.update(DATA["buildings"][j.item]["prereq"])
            c.n[j.source] = c.n[j.item] = 1
            if fail: c.refuse.add(j.item)
            c.v["sap_job"] = j.code
            c.run(SCRIPTS["sap_finish_job"])
            self.assertEqual((c.n[j.source],c.n[j.item],c.v["sap_failure"]),(1,1,1) if fail else (0,2,0))
            self.assertEqual(c.resources["minerals"],5000 if fail else 5000-cost["minerals"])

    def test_economy_and_support(self):
        c = self.c
        fill = next(j for j in pg.jobs(("fill","district_city")) if j.item=="district_city")
        c.facts["free_jobs"] = 500
        c.run(SCRIPTS["sap_start_"+str(fill.code)])
        self.assertEqual(c.v["sap_job"],0)
        c.facts["free_housing"] = -1
        c.pulse()
        self.assertEqual(pg.catalog()[c.v["sap_job"]].kind,"housing")
        c = Colony()
        c.facts["free_amenities"] = -1
        c.tech.update(DATA["buildings"]["building_luxury_residence"]["prereq"])
        c.pulse()
        self.assertEqual(pg.catalog()[c.v["sap_job"]].kind,"amenity")
        c = Colony()
        j = next(pg.jobs(("upgrade","building_research_lab_1","building_research_lab_2")))
        c.tech.update(DATA["buildings"][j.item]["prereq"])
        c.income.clear()
        c.run(SCRIPTS["sap_start_"+str(j.code)])
        self.assertEqual(c.v["sap_job"],0)
        c.flags.add("sap_no_safety")
        c.run(SCRIPTS["sap_start_"+str(j.code)])
        self.assertEqual(c.v["sap_job"],j.code)

    def test_machine_and_auto_colony(self):
        for designation in ("factory","industrial","farming"):
            c = Colony()
            c.flags = {"sap_auto_colonies"}
            c.facts.update({"is_machine_empire":"yes","country_uses_consumer_goods":"no",
                            "has_"+designation+"_designation":"yes"})
            c.run(field(EVENTS["sap.23"],"immediate"))
            self.assertEqual(c.v["sap_plan"],2)
            for j in pg.catalog().values():
                if j.item.startswith(("building_factory","building_farming","district_farming","zone_food","zone_factory")):
                    self.assertFalse(c.test(SCRIPTS["sap_need_"+str(j.code)]),j)

    def test_deposits_and_governor(self):
        for item, gate in pg.DEPOSITS.items():
            j = next(pg.jobs(("optional",item)))
            cond = SCRIPTS[f"sap_need_{j.code}"]
            self.assertFalse(self.c.test(cond))
            self.c.facts[gate.split()[0]] = "yes"
            if item == "building_gas_extractors":
                # vanilla puts it in the farming building set: an agriculture
                # zone slot is also required
                self.assertFalse(self.c.test(cond))
                self.c.facts["has_any_agriculture_zone"] = "yes"
            self.assertTrue(self.c.test(cond))
        gov = str(SCRIPTS["sap_try_assign_governor"])
        self.assertEqual(gov.count("is_idle"),gov.count("official"))
        self.assertIn("sap_no_governors",gov)

    def test_machine_empire_can_use_gas_extractor(self):
        c = Colony()
        c.facts.update({"is_machine_empire": "yes", "has_exotic_gases_deposit": "yes"})
        j = next(pg.jobs(("optional", "building_gas_extractors")))
        # A machine colony never gets an agriculture zone; the goal must not
        # stay applicable forever (stage 22 / sap.11 never fires otherwise).
        self.assertFalse(c.test(SCRIPTS[f"sap_need_{j.code}"]))
        c.facts["has_any_agriculture_zone"] = "yes"
        self.assertTrue(c.test(SCRIPTS[f"sap_need_{j.code}"]))

    def test_make_spiritualist_uses_temple_for_basic_unity(self):
        choices = list(pg.jobs(("unity_basic", 1)))
        self.assertIn("building_temple", [j.item for j in choices])
        temple = next(j for j in choices if "has_make_spiritualist_perk = yes" in j.gate)
        self.assertEqual(temple.item, "building_temple")
        regular = next(j for j in choices if j.item == "building_bureaucratic_1")
        self.assertIn("NOT = { has_make_spiritualist_perk = yes }", regular.gate)

    def test_special_colony_guards_cover_planned_buildings(self):
        expected = {
            "building_biolab_1", "building_bureaucratic_1", "building_energy_grid",
            "building_factory_1", "building_foundry_1", "building_physics_lab_1",
            "building_research_lab_1", "building_temple", "building_trophy_vault",
        }
        self.assertTrue(expected.issubset(pg.MODIFIER_BLOCKS))
        self.assertIn("is_special_colony_type = no", pg.STANDARD)
        self.assertIn("has_modifier = resort_colony", pg.STANDARD)

    def test_fleet_sync_and_cleanup_wiring(self):
        actions = read("common/on_actions/sap_on_actions.txt")
        self.assertIn("events = { sap.20 sap.21 }", actions)
        self.assertIn("on_colony_ownerless", actions)
        fleet = read("common/scripted_effects/sap_fleet_effects.txt")
        # 4.6.2 set_design_flag is global and matches every design; the mod
        # must not use it for role cleanup.  Roles are tracked by a global
        # event target (design) + a country variable holding the built tier.
        self.assertNotIn("set_design_flag", fleet)
        self.assertNotIn("has_design_flag", fleet)
        self.assertEqual(fleet.count("save_global_event_target_as"), 26)
        self.assertEqual(fleet.count("clear_global_event_target"), len(ROLE_ORDER))
        self.assertIn("sap_design_level_", fleet)

    def test_zone_conflict(self):
        c = self.c
        j = next(j for j in pg.jobs(("zone","research_society",1)) if j.source=="district_city")
        c.n[j.source] = 1
        c.slots.clear()
        c.run(SCRIPTS[f"sap_start_{j.code}"])
        self.assertEqual(c.v["sap_reason"],pg.reasons(DATA)["zone"])
        self.assertEqual(c.v["sap_job"],0)
        c.slots[j.source] = 1
        c.run(SCRIPTS[f"sap_start_{j.code}"])
        c.slots.clear()
        c.run(SCRIPTS["sap_finish_job"])
        self.assertEqual((c.n[j.item],c.resources["minerals"]),(0,5000))

    def test_capital_and_technology_recheck(self):
        c = self.c
        j = next(pg.jobs(("bld","building_fortress",1)))
        start = SCRIPTS[f"sap_start_{j.code}"]
        c.run(start)
        self.assertEqual(c.v["sap_job"],0)
        c.tech.update(DATA["buildings"][j.item]["prereq"])
        c.v["sap_reason"] = 0
        c.run(start)
        self.assertEqual(c.v["sap_reason"],pg.reasons(DATA)["capital"])
        c.facts["has_upgraded_capital"] = "yes"
        c.resources["volatile_motes"] = 50
        c.income["volatile_motes"] = 1
        c.run(start)
        self.assertEqual(c.v["sap_job"],j.code)
        c.facts["has_upgraded_capital"] = "no"
        c.run(SCRIPTS["sap_finish_job"])
        self.assertEqual((c.n[j.item],c.resources["minerals"]),(0,5000))

    def test_all_jobs_and_tech_references(self):
        for code,j in pg.catalog().items():
            self.assertIn(f"sap_need_{code}", SCRIPTS)
            self.assertIn(f"sap_start_{code}", SCRIPTS)
            self.assertEqual(SCRIPTS[f"sap_need_{code}"],parse(j.needed()))
            self.assertGreater(j.details(DATA)[1],0)
            if j.counter == "num_buildings":
                self.assertFalse(set(DATA["buildings"][j.item]["prereq"])-set(DATA["techs"]))
        for b,(_,higher) in pg.AMENITIES.items():
            self.assertIn(higher,DATA["buildings"])

    def test_all_designs(self):
        for role in ROLE_ORDER:
            for level, gestalt, tech in [(3,"no","tech_combat_computers_3"),(4,"yes","tech_combat_computers_autonomous")]:
                gate = SCRIPTS[f"sap_design_{role}_t{level}_ok"]
                self.assertEqual(field(gate,"is_gestalt"),gestalt)
                computers = [v for k,_,v in gate if k=="has_technology" and v.startswith("tech_combat_computers")]
                self.assertEqual(computers,[tech])
        designs = read("common/global_ship_designs/sap_ship_designs.txt")
        self.assertNotIn("COMBAT_COMPUTER_SWARM_",designs)
        self.assertIn("COMBAT_COMPUTER_ARTILLERY_BASIC",designs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
