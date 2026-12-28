import hashlib
import io
import json
import stat
import struct
import warnings
import zipfile

import pytest

from tradebot import independent_data_audit as a

START=1775001600  # 2026-04-01 UTC; synthetic fixtures only.
END=START+4*3600
P=a.Plan("BTC/USD",3600,START,END)


def candles(times):
    return b"".join(f"{t},12.30,13,11,12.5,0.75,4\r\n".encode() for t in times)


def source(tmp_path,data,name="XBTUSD_60.csv"):
    p=tmp_path/name;p.write_bytes(data);return p


def archive(tmp_path,data,name="history/XBTUSD_60.csv"):
    p=tmp_path/"quarter.zip"
    with zipfile.ZipFile(p,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(name,data)
    return p,name


def test_exact_rows_hash_and_no_price_exposure(tmp_path):
    raw=candles([START-3600,*range(START,END,3600),END])
    out=a.audit_local(P,csv_path=source(tmp_path,raw),expected_member_sha256=hashlib.sha256(raw).hexdigest())
    assert out["archive_sha256"] is None and out["complete_window"]
    assert out["member_sha256"]==hashlib.sha256(raw).hexdigest()
    assert out["file_rows"]==6 and out["window_rows"]==4 and out["missing_window_rows"]==0
    assert out["first_window_bucket_open_utc"]=="2026-04-01T00:00:00Z"
    assert out["source_authenticated"] is False and out["prices_exported"] is False
    assert "12.30" not in json.dumps(out) and "returns" not in out and out["exchange_orders"]==0


def test_gap_no_fill(tmp_path):
    out=a.audit_local(P,csv_path=source(tmp_path,candles([START+3600,START+3*3600])))
    assert out["window_rows"]==2 and out["missing_window_rows"]==2 and out["missing_runs"]==2
    assert out["longest_missing_run"]==1 and not out["complete_window"]
    assert out["first_missing_bucket_utc"]=="2026-04-01T00:00:00Z"
    out=a.audit_local(P,csv_path=source(tmp_path,candles([START-3600])))
    assert out["missing_window_rows"]==4 and out["longest_missing_run"]==4
    assert out["first_window_bucket_open_utc"] is None


@pytest.mark.parametrize("data",[
    b"timestamp,open,high,low,close,volume,trades\n", b"",
    f"{START},1,2,3,1,1,1\n".encode(),
    f"{START},NaN,2,1,1,1,1\n".encode(),
    f"{START},1,2,1,1,0,1\n".encode(),
    f"{START},1,2,1,1,1,0\n".encode(),
    f"{START+1},1,2,1,1,1,1\n".encode(),
    f"{START},1,2,1,1,1,1,extra\n".encode(),
    candles([START,START]), candles([START+3600,START]),
    b"x"*513,
])
def test_invalid_rows_are_rejected_no_raw(tmp_path,data):
    with pytest.raises(a.AuditError) as e:
        a.audit_local(P,csv_path=source(tmp_path,data))
    assert "NaN" not in str(e.value) and "extra" not in str(e.value)


def test_zip_hash_and_member(tmp_path):
    raw=candles(range(START,END,3600)); p,name=archive(tmp_path,raw)
    h=hashlib.sha256(p.read_bytes()).hexdigest()
    out=a.audit_local(P,archive_path=p,member=name,expected_archive_sha256=h)
    assert out["archive_sha256"]==h and out["member_sha256"]==hashlib.sha256(raw).hexdigest()
    assert out["member_bytes"]==len(raw) and out["archive_bytes"]==p.stat().st_size
    assert out["complete_window"]
    with pytest.raises(a.AuditError): a.audit_local(P,archive_path=p,member=name,expected_archive_sha256="0"*64)
    with pytest.raises(a.AuditError): a.audit_local(P,archive_path=p,member=name,expected_member_sha256="0"*64)


@pytest.mark.parametrize("name",["../XBTUSD_60.csv","/XBTUSD_60.csv","C:/XBTUSD_60.csv","root\\XBTUSD_60.csv","ETHUSD_60.csv","XBTUSD_240.csv","other.bin"])
def test_bad_member_path_or_market(name,tmp_path):
    p,_=archive(tmp_path,candles([START]))
    with pytest.raises(a.AuditError):a.audit_local(P,archive_path=p,member=name)


def test_zip_duplicate_link_limits(tmp_path,monkeypatch):
    p=tmp_path/"x.zip"
    with warnings.catch_warnings(),zipfile.ZipFile(p,"w") as z:
        warnings.simplefilter("ignore")
        z.writestr("XBTUSD_60.csv",candles([START]))
        z.writestr("XBTUSD_60.csv",candles([START]))
    with pytest.raises(a.AuditError,match="exactly one"):a.audit_local(P,archive_path=p,member="XBTUSD_60.csv")
    with zipfile.ZipFile(p,"w") as z:
        info=zipfile.ZipInfo("XBTUSD_60.csv");info.create_system=3
        info.external_attr=(stat.S_IFLNK|0o777)<<16
        z.writestr(info,b"some-file")
    with pytest.raises(a.AuditError,match="unsafe"):a.audit_local(P,archive_path=p,member="XBTUSD_60.csv")
    p,name=archive(tmp_path,candles([START]))
    monkeypatch.setattr(a,"_MAX_CSV",4)
    with pytest.raises(a.AuditError,match="oversized"):a.audit_local(P,archive_path=p,member=name)


def test_zip64_and_directory_bounds(tmp_path,monkeypatch):
    raw=candles(range(START,END,3600))
    with monkeypatch.context() as m:
        m.setattr(zipfile,"ZIP64_LIMIT",1)
        p,name=archive(tmp_path,raw)
    assert a.audit_local(P,archive_path=p,member=name)["complete_window"]
    with monkeypatch.context() as m:
        m.setattr(a,"_MAX_DIRECTORY",8)
        with pytest.raises(a.AuditError,match="central directory"):a.audit_local(P,archive_path=p,member=name)
    with monkeypatch.context() as m:
        m.setattr(a,"_MAX_ARCHIVE",8)
        with pytest.raises(a.AuditError,match="size"):a.audit_local(P,archive_path=p,member=name)
    p.write_bytes(b"not a zip")
    with pytest.raises(a.AuditError,match="end record"):a.audit_local(P,archive_path=p,member=name)


def test_invalid_zip_eocd_multi_volume():
    end=struct.pack("<4s4H2IH",b"PK\x05\x06",1,0,1,1,0,0,0)
    with pytest.raises(a.AuditError,match="multi-volume"):a._zip_directory_guard(io.BytesIO(end),len(end))


@pytest.mark.parametrize("args",[
    ("DOGE/USD",3600,START,END),("BTC/USD",37,START,END),
    ("BTC/USD",3600,START+1,END),("BTC/USD",3600,END,START),
    ("BTC/USD",3600,START,253402300800)])
def test_invalid_reservation(args):
    with pytest.raises(a.AuditError):a.Plan(*args)


def test_cli_and_paths(tmp_path,capsys):
    p=source(tmp_path,candles(range(START,END,3600)))
    args=["--csv",str(p),"--pair","BTC/USD","--interval","3600","--start-utc",a._iso(START),"--end-utc",a._iso(END)]
    assert a.main(args)==0 and json.loads(capsys.readouterr().out)["complete_window"]
    p.write_bytes(candles([START]))
    assert a.main(args)==2 and json.loads(capsys.readouterr().out)["missing_window_rows"]==3
    p.unlink()
    assert a.main(args)==2 and json.loads(capsys.readouterr().out)["reason"]=="local file unavailable"
    p=source(tmp_path,candles(range(START,END,3600)))
    assert a.main(args+["--expected-member-sha256","nothex"])==2
    assert "invalid"==json.loads(capsys.readouterr().out)["status"]
    assert a.main(args[:-1]+["2026-04-01T04:00:00"])==2
    capsys.readouterr()
    with pytest.raises(a.AuditError):a.audit_local(P)
    with pytest.raises(a.AuditError):a.audit_local(P,csv_path=p,member="XBTUSD_60.csv")
    z,name=archive(tmp_path,candles([START]))
    with pytest.raises(a.AuditError):a.audit_local(P,archive_path=z)
    with pytest.raises(a.AuditError):a.audit_local(P,archive_path=z,member="notfound/XBTUSD_60.csv")
