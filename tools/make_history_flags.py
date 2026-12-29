#!/usr/bin/env python3
"""Adds to flag_mappings.txt which flags a country starts Victoria 2 with for what it did in EU4 (eu4h_...).

Vic2ToHoI4 (branch gfm-divided-colonies) gives focus branches for them. Input: the missions of Divided Colonies.
"""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".local/share/Paradox Interactive/Europa Universalis IV/mod/divided_colonies"
OUT = ROOT / "EU4ToVic2/Data_Files/configurables/flag_mappings.txt"
BEGIN, END = "# History - made by tools/make_history_flags.py", "# end of History"

FLAGS = {
    "congress": "dc_conf_congress_nation dc_conf_ratified dc_conf_stage_union dc_conf_stage_confederation dc_conf_heir dc_cong_seated dc_conf_exec_presidential dc_conf_exec_parliamentary",
    "american_crown": "dc_conf_exec_monarchy",
    "strongman": "dc_conf_exec_autocrat dc_conf_autocrat dc_army_seized dc_rev_leader",
    "continental_army": "dc_army_cinc dc_army_stood dc_army_fought dc_army_oath dc_army_rules",
    "revolution": "dc_rev_nation dc_rev_rebel usa_declaration_independence_flag",
    "exiled_court": "dc_rev_throne dc_rev_new_realm",
    "dixie": "dc_sec_dixie",
    "free_states": "dc_sec_free_nation",
    "house_divided": "dc_nat_civil_war dc_nat_won",
    "abolition": "dc_slav_abolished",
    "slavery_question": "dc_slav_begun",
    "great_houses": "dc_dod_houses dc_dod_league dc_dod_1 dc_dod_2 dc_dod_3 dc_dod_10",
    "national_convention": "dc_dod_committee dc_dod_martyr dc_dod_11 dc_dod_41",
    "storting": "dc_dod_storting dc_dod_43",
    "vinland": "dc_dod_44 dc_dod_45 dc_dod_46 dc_dod_49",
    "lusitania": "dc_dod_80 dc_dod_81 dc_dod_82 dc_dod_83",
    "awakening": "ga_awakened ga_f_ga_revival_2 ga_f_ga_revival_3 ga_f_ga_revival_4 ga_f_ga_revival_5 ga_f_ga_revival_8 ga_f_ga_second_2 ga_f_ga_second_3 ga_f_ga_second_4",
    "quaker": "ga_quaker_city",
    "company": "trade_company ned_voc_privilege_flag has_penal_colony",
    "enlightenment": "enlightenment_movement",
    "versailles": "versailles_court",
    "reformed_army": "army_reformer army_organiser",
    "navy": "naval_reformer navigator circumnavigation_done",
    "steam": "watt_steam_engine_flag",
}
# columns of missions: from which step on
MISSIONS = [(r"dc_m_area_\w+_([3-5])", "continent"), (r"dc_m_economy_mines_([2-5])", "mines"), (r"dc_m_economy_plantations_([2-5])", "plantations"),
    (r"dc_m_economy_furs_([2-5])", "furs"), (r"dc_m_economy_farms_([2-5])", "farms"), (r"dc_m_economy_herds_([2-5])", "herds"),
    (r"dc_m_economy_harbours_([2-5])", "harbours"), (r"dc_m_people_\w+_([2-5])", "peoples"), (r"dc_m_own_\w+", "own")]

rows, unknown = [], []
texts = "\n".join(f.read_text("cp1252", "replace") for f in MOD.rglob("*.txt"))
game = Path.home() / ".local/share/Steam/steamapps/common/Europa Universalis IV"
texts += "\n".join(f.read_text("cp1252", "replace") for d in ("events", "decisions", "missions", "common") for f in (game / d).rglob("*.txt"))
known = set(re.findall(r"set_country_flag\s*=\s*(\w+)", texts)) | set(re.findall(r"flag = (\w+)", texts))
for v2, names in FLAGS.items():
    for f in names.split():
        if f not in known: unknown.append(f)
        rows.append(f"link = {{ eu4 = {f} v2 = eu4h_{v2} }}")
missions = sorted({m for f in (MOD / "missions").glob("dc_*.txt") for m in re.findall(r"(?m)^\t(dc_m_\w+) = \{", f.read_text("cp1252", "replace"))})
for m in missions:
    for rx, v2 in MISSIONS:
        if re.fullmatch(rx, m): rows.append(f"link = {{ eu4 = mission_{m} v2 = eu4h_{v2} }}")
old = OUT.read_text("utf-8")
old = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END) + "\n?", "", old, flags=re.S).rstrip("\n")
OUT.write_text(old + "\n\n" + BEGIN + "\n" + "\n".join(rows) + "\n" + END + "\n", "utf-8")
print(len(rows), "links; flags nothing sets:", unknown)
