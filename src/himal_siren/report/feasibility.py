"""Turn report/feasibility_estimates.yaml (all values estimates, to verify) into results/feasibility.json."""

from __future__ import annotations

import json

import yaml

from himal_siren import config as C


def main() -> dict:
    e = yaml.safe_load((C.REPORT / "feasibility_estimates.yaml").read_text())
    node = sum(i["usd"] for i in e["river_node"])
    node_no_siren = sum(i["usd"] for i in e["river_node"] if "siren" not in i["item"])
    gw = sum(i["usd"] for i in e["village_gateway"])
    p = e["pilot"]
    pw = e["power"]
    readings, pings = 96, 24 * 60 - 96
    mah = (pw["sleep_current_ma"] * 24
           + readings * (pw["wake_per_reading_s"] * pw["wake_current_ma"] + pw["lora_tx_s"] * pw["lora_tx_current_ma"]) / 3600
           + pings * pw["burst_ping_s"] * pw["burst_ping_current_ma"] / 3600)
    out = {"status": e["status"], "node_usd": node, "node_without_siren_usd": node_no_siren, "gateway_usd": gw,
           "pilot": p, "pilot_hardware_usd": p["river_nodes"] * node + p["gateways"] * gw,
           "node_mah_per_day": round(mah, 1),
           "battery_days_without_sun": round(pw["battery_mah"] * pw["usable_fraction"] / mah, 0),
           "items": {"river_node": e["river_node"], "village_gateway": e["village_gateway"]}, "power_inputs": pw}
    (C.RESULTS / "feasibility.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps({k: v for k, v in main().items() if k != "items"}, indent=1))
