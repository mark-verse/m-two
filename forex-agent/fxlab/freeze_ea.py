"""Writes mt5/Include/FxAgent/Frozen.mqh from the frozen rule in data/LOCK_LOG.jsonl, so nobody types a setting by hand.

  python -m fxlab.freeze_ea "FULL LABEL FOR THE CHART AND THE DAILY REPORT" "Short label for the phone"
"""
import json, re, sys
from .market import LOCK_LOG, ROOT

ORDER = {"T": lambda g: (g["N"], g["stop"], int(g["exit"] == "time"), 0), "R": lambda g: (g["tf"], g["k"], int(g["adx_on"]), g["stop"]), "F": lambda g: (g["k"], g["stop"], int(g["exit"] == "evening"), 0),
         "B": lambda g: (g["k"], g["stop"], g["last"], 0), "C": lambda g: (int(g["legs"] == "second"), g["stop_pips"], 0, 0)}


def main(label, short):
    assert not set(label + short) & set('"\\%') and len(short) <= 60, "no quotes or percent signs; the phone label has at most 60 characters"
    f = next(json.loads(x) for x in LOCK_LOG.read_text().splitlines() if '"frozen"' in x); legs = []
    for l in f["legs"]:
        assert set(l["setting"]) <= {"N", "stop", "exit", "tf", "k", "adx_on", "last", "legs", "stop_pips"}, "this rule has a part that Signals.mqh does not know"
        legs.append((l["strategy"], ORDER[l["strategy"]](l["setting"])))
    ident = " + ".join(f"{l['strategy']} {json.dumps(l['setting'])}".replace('"', "'") for l in f["legs"]) + f" {f['code'][:10]}"
    p = ROOT / "mt5/Include/FxAgent/Frozen.mqh"; s = re.sub(r"(?s)void FrozenLegs.*(?=#endif)", "void FrozenLegs\n", p.read_text()).splitlines(); out = []   # the whole old function goes, however long it is
    for x in s:
        if x.startswith("#define FXA_FROZEN_ID"): x = f'#define FXA_FROZEN_ID     "{ident}"'
        if x.startswith("#define FXA_LABEL_SHORT"): x = f'#define FXA_LABEL_SHORT   "{short}"'
        elif x.startswith("#define FXA_LABEL"): x = f'#define FXA_LABEL         "{label}"'
        if x.startswith("#define FXA_TARGET_MODE"): x = f"#define FXA_TARGET_MODE   {f['target_mode']}         // 0 none, 1 close all at +1%, 2 no new trades after +1%"
        if x.startswith("#define FXA_LEGS"): x = f"#define FXA_LEGS          {len(legs)}"
        if x.startswith("void FrozenLegs"):
            x = "void FrozenLegs(SLeg &leg[])\n  {\n   ArrayResize(leg, FXA_LEGS);\n" + "".join(f'   leg[{i}].id = "{n}"; leg[{i}].a = {g[0]}; leg[{i}].b = {g[1]}; leg[{i}].c = {g[2]}; leg[{i}].d = {g[3]};\n' for i, (n, g) in enumerate(legs)) + "  }"
        out.append(x)
    p.write_text("\n".join(out) + "\n"); print(p.read_text())


if __name__ == "__main__": main(*sys.argv[1:3])
