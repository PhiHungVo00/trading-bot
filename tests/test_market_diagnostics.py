from copy import deepcopy
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

import pytest

from tradebot import market_diagnostics as m


@pytest.fixture()
def packet():
    return json.loads((Path(__file__).parents[1]/"examples/market_conditions_synthetic.json").read_text())


def test_synthetic_exact_costs_and_units(packet):
    out = m.diagnose(packet)
    assert out["money"] == "simulated" and not out["exchange_orders"] and not out["input_authenticated"]
    assert out["declared_source"] == "synthetic"
    b = out["book"]
    assert b["spread_bps"] == 10 and b["mid"] == 10000
    assert b["visible_bid_base_25bps"] == b["visible_ask_base_25bps"] == D(".09")
    assert b["visible_imbalance_25bps"] == 0
    assert b["buy_estimate"]["notional_quote"] == D("300.20")
    assert b["sell_estimate"]["notional_quote"] == D("299.80")
    assert b["same_snapshot_roundtrip_cost_quote"] == D(".70")
    assert abs(b["same_snapshot_roundtrip_cost_bps"] - D("23.333333")) < D(".000001")
    r = out["metrics"]
    assert r["one_funding_scenario_long_outflow_quote"] == D(".03")
    assert r["one_funding_scenario_short_outflow_quote"] == D("-.03")
    assert r["funding_last_observed_bps"] == 1
    assert r["last_mark_basis_bps"] == 5
    assert r["usdt_peg_deviation_bps"] == -20
    assert r["open_interest_base"] == 1000
    assert abs(r["change_open_interest_base_pct"] - D("2.040816326")) < D(".000001")
    amm = out["amm_v2_scenario"]
    assert abs(amm["amount_out"] - D(".987158034")) < D(".000001")
    assert amm["fee_in"] == 3 and amm["reference_out"] == 1
    assert 0 < amm["curve_only_output_shortfall_bps"] < amm["fee_and_impact_shortfall_bps"] < amm["fee_impact_gas_shortfall_bps"]
    assert m.diagnose(deepcopy(packet)) == out


@pytest.mark.parametrize("qty,haircut,expected", [("1","1",".09"),("0.03","0","0"),("1","0.5",".045")])
def test_no_invented_partial_depth(packet, qty, haircut, expected):
    packet.update(quantity_base=qty, liquidity_fraction=haircut)
    b = m.diagnose(packet)["book"]
    assert b["buy_estimate"]["filled"] == D(expected)
    assert not b["buy_estimate"]["complete"] and not b["sell_estimate"]["complete"]
    assert b["same_snapshot_roundtrip_cost_quote"] is None
    assert b["same_snapshot_roundtrip_cost_bps"] is None


def test_funding_negative_oi_zero_and_missing_gas(packet):
    packet["observations"]["funding"]["value"] = "-0.0002"
    packet["observations"]["previous_open_interest"]["value"] = "0"
    del packet["amm_v2_scenario"]["gas_in"]
    r = m.diagnose(packet)
    assert r["metrics"]["one_funding_scenario_long_outflow_quote"] == D("-.06")
    assert r["metrics"]["one_funding_scenario_short_outflow_quote"] == D(".06")
    assert r["metrics"]["change_open_interest_base_pct"] is None
    assert r["amm_v2_scenario"]["fee_impact_gas_shortfall_bps"] is None


def test_wide_spread_no_visible_depth_within_band(packet):
    packet["book"]["asks"] = [["11000","0.1"]]
    packet["book"]["bids"] = [["9000","0.1"]]
    b = m.diagnose(packet)["book"]
    assert b["visible_bid_base_25bps"] == b["visible_ask_base_25bps"] == 0
    assert b["visible_imbalance_25bps"] is None


def test_missing_not_zero_or_fake_good(packet):
    for k in ("book","observations","amm_v2_scenario"):
        del packet[k]
    r = m.diagnose(packet)
    assert r["book_state"] == r["amm_v2_state"] == "missing"
    assert r["book"] is r["amm_v2_scenario"] is None
    assert set(r["metrics"].values()) == {None}
    assert all(o["state"] == "missing" for o in r["observations"].values())


def test_age_and_no_future(packet):
    packet["decision_ms"] += 86401000
    r = m.diagnose(packet)
    assert r["book_state"] == r["amm_v2_state"] == "stale"
    assert all(o["state"] == "stale" for o in r["observations"].values())
    assert all(v is None for v in r["metrics"].values())


@pytest.mark.parametrize("path,value", [
    (("schema",), "wrong"), (("data_source",), "real-exchange-account"),
    (("symbol",), "../USDT"), (("quantity_base",), "0"), (("fee_bps",), "-1"),
    (("quantity_base",), "NaN"), (("quantity_base",), 1.2),
    (("liquidity_fraction",), "1.1"), (("max_age_ms",), 60001), (("max_age_ms",), True),
    (("decision_ms",), 1), (("book","received_ms"), 1704067201001),
    (("observations","mark","received_ms"), 1704067201001),
    (("observations","funding","value"), "2"), (("observations","last","value"), "0"),
    (("observations","previous_open_interest","observed_ms"), 1704067200000),
    (("book","bids"), [["11000","1"]]), (("book","bids"), [["9990","1"],["9990","2"]]),
    (("amm_v2_scenario","reserve_in"), "0"), (("amm_v2_scenario","gas_in"), "-1"),
    (("amm_v2_scenario","received_ms"), 1704067199000),
    (("unknown",), "extra"), (("observations","unknown"), None),
    (("book","unknown"), None), (("amm_v2_scenario","unknown"), None)])
def test_malformed_data_rejected(packet, path, value):
    obj = packet
    for k in path[:-1]:
        obj = obj[k]
    obj[path[-1]] = value
    with pytest.raises(ValueError):
        m.diagnose(packet)


def test_causality_prefix_partial_observations(packet):
    packet["data_source"] = "submitted_public"
    # A market input from one second later cannot accidentally affect the present.
    later = deepcopy(packet)
    later["observations"]["index"]["received_ms"] = packet["decision_ms"]+1
    with pytest.raises(ValueError):
        m.diagnose(later)
    del packet["observations"]["index"]
    del packet["observations"]["mark"]
    del packet["observations"]["funding"]
    r = m.diagnose(packet)
    assert r["metrics"]["last_index_basis_bps"] is None
    assert r["metrics"]["last_mark_basis_bps"] is None
    assert r["metrics"]["one_funding_scenario_long_outflow_quote"] is None
    assert r["book_state"] == "available"


def test_cli_packet_digest_no_input_rewrite(tmp_path, packet, capsys):
    f = tmp_path/"market.json"
    raw = json.dumps(packet).encode("utf-8")
    f.write_bytes(raw)
    assert m.main([str(f)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["input_sha256"] == hashlib.sha256(raw).hexdigest()
    assert f.read_bytes() == raw
    for bad in (b'{"schema":0,"schema":1}', b'\xff', b' '* (m._MAX_FILE+1)):
        f.write_bytes(bad)
        assert m.main([str(f)]) == 2
        assert not capsys.readouterr().out
    assert m.main([str(tmp_path/"missing")]) == 2
