"""Exercise the actual report resources through the library and CLI."""
import json

import pytest

from tradebot import cli, research_catalog


def test_catalog_gate_thresholds_and_complete_archive(capsys):
    assert cli.main(["research-catalog"]) == 0
    catalog = json.loads(capsys.readouterr().out)
    assert catalog["schema"] == "tradebot.research-catalog.v1"
    assert catalog["gate"]["status"] == "no_approved_candidate"
    assert catalog["gate"]["win_rate_target"] == 0.90
    assert catalog["gate"]["historical_audit"] == {"passed": 0, "blocked": 234}
    assert catalog["gate"]["paper_only"] and catalog["gate"]["independent_review_required"]
    assert not catalog["gate"]["auto_promotion"] and not catalog["gate"]["exchange_orders"]
    assert catalog["gate"]["thresholds"]["min_nonterminal_closed_both_costs"] == 100
    assert catalog["gate"]["thresholds"]["cost_multipliers"] == [1, 2]
    availability = catalog["data_availability"]
    assert availability["archived_historical_holdout_available"]
    assert not availability["prospective_data_available"]

    expected_csv_rows = {
        "stability": [90, 90],
        "exit-policy": [16],
        "winrate-validation": [99, 99],
        "regime-ensemble": [20],
        "prospective-audit": [234],
    }
    assert len(catalog["reports"]) == 8
    for report in catalog["reports"]:
        ident = report["id"]
        assert cli.main(["research-catalog", "--report", ident]) == 0
        detail = json.loads(capsys.readouterr().out)
        assert detail["schema"] == "tradebot.research-report.v1"
        assert detail["report"] == report
        assert len(report["revision"]) == 40
        assert report["revision"] in report["source_url"]
        counts = []
        for artifact, full in zip(report["artifacts"], detail["artifacts"], strict=True):
            data = full.pop("data")
            assert full == artifact and report["revision"] in artifact["source_url"]
            if artifact["format"] == "csv":
                counts.append(len(data["rows"]))
                assert all(len(row) == len(data["columns"]) for row in data["rows"])
        assert counts == expected_csv_rows.get(ident, [])

    assert cli.main(["research-catalog", "--report", "../../catalog.json"]) == 2
    assert capsys.readouterr().err == "tradebot: unknown research report\n"


def test_checksum_mismatch_is_unavailable(tmp_path, monkeypatch):
    source = research_catalog._resources()
    manifest, _ = research_catalog._manifest()
    report = manifest["reports"][0]
    artifact = report["artifacts"][0]
    name = f"{report['id']}--{artifact['id']}.{artifact['format']}"
    (tmp_path / name).write_bytes(source.joinpath(name).read_bytes() + b"corruption")
    (tmp_path / "catalog.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(research_catalog, "_resources", lambda: tmp_path)
    with pytest.raises(research_catalog.ResearchArchiveError, match="checksum mismatch"):
        research_catalog.read_research_catalog()


@pytest.mark.parametrize("change", [
    lambda manifest: manifest.pop("reports"),
    lambda manifest: manifest["gate"].clear(),
    lambda manifest: manifest["data_availability"].update(prospective_data_available="false"),
    lambda manifest: manifest["reports"].append(manifest["reports"][0]),
    lambda manifest: manifest["reports"].pop(),
    lambda manifest: manifest["reports"][0].pop("title"),
    lambda manifest: manifest["reports"][0].update(id="../stability"),
    lambda manifest: manifest["reports"][0].update(source_url="https://other.test/docs/readme"),
    lambda manifest: manifest["reports"][0]["artifacts"][0].update(id="../outside"),
    lambda manifest: manifest["reports"][0]["artifacts"][0].update(format="html"),
    lambda manifest: manifest["reports"][0]["artifacts"][0].update(sha256="invalid"),
    lambda manifest: manifest["reports"][-1]["artifacts"].pop(0),
])
def test_structurally_invalid_manifest_fails_closed(change, tmp_path, monkeypatch):
    manifest, _ = research_catalog._manifest()
    change(manifest)
    (tmp_path / "catalog.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(research_catalog, "_resources", lambda: tmp_path)
    with pytest.raises(research_catalog.ResearchArchiveError):
        research_catalog.read_research_catalog()


def test_cli_other_commands_survive_missing_research_archive(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(research_catalog, "_resources", lambda: tmp_path)
    assert cli.main(["research-catalog"]) == 2
    assert capsys.readouterr().err == "tradebot: unreadable research archive manifest\n"
    assert cli.main(["demo", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "backtest"



@pytest.mark.parametrize(("raw", "format_name"), [
    (b"{", "json"),
    (b'"unclosed', "csv"),
    (b"", "csv"),
])
def test_invalid_source_content_raises_archive_error(raw, format_name):
    with pytest.raises(research_catalog.ResearchArchiveError, match="invalid research artifact content"):
        research_catalog._decode_artifact(raw, format_name)


def test_valid_manifest_with_missing_artifact(tmp_path, monkeypatch):
    source = research_catalog._resources()
    (tmp_path / "catalog.json").write_bytes(source.joinpath("catalog.json").read_bytes())
    monkeypatch.setattr(research_catalog, "_resources", lambda: tmp_path)
    with pytest.raises(research_catalog.ResearchArchiveError, match="unreadable research artifact"):
        research_catalog.read_research_catalog("exit-policy")
