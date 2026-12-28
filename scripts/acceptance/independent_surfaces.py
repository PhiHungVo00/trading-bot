"""Independent exact-wheel asset integrity and research truthfulness/authorization."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

import pytest
from playwright.sync_api import expect
from acceptance import pair, activate, token_headers, axe, measure
from conftest import SIZES


@pytest.mark.parametrize("size",SIZES)
def test_catalog_and_packaged_asset_truth(size, launch, open_page, tmp_path, pytestconfig):
    root=tmp_path/"paper"
    with launch("tradebot.paper_control","--root",str(root)) as (origin,log,_), open_page(origin,size) as page, ZipFile(pytestconfig.getoption("--wheel")) as wheel:
        page.goto(origin)
        for name in ("suong-mai-hero.webp","suong-mai-avatar.webp"):
            data=wheel.read("tradebot/resources/"+name)
            uri="/art/"+name
            response=page.request.get(origin+uri)
            assert response.status==200 and response.body()==data
            assert response.headers["content-type"]=="image/webp"
            assert response.headers["x-content-type-options"]=="nosniff"
            head=page.request.head(origin+uri)
            assert head.status==200 and head.body()==b"" and int(head.headers["content-length"])==len(data)
        assert page.request.get(origin+"/api/research").status==401
        assert page.request.get(origin+"/api/research/prospective-audit").status==401
        pair(page,origin,log)
        headers=token_headers(page)
        before={p.name:sha256(p.read_bytes()).hexdigest() for p in root.glob("*.sqlite")}
        cat=page.request.get(origin+"/api/research",headers=headers)
        assert cat.status==200 and cat.headers["cache-control"]=="no-store"
        catalog=cat.json()
        assert len(catalog["reports"])==8 and catalog["gate"]["status"]=="no_approved_candidate"
        assert catalog["gate"]["win_rate_target"]==.9 and catalog["gate"]["historical_audit"]=={"passed":0,"blocked":234}
        assert catalog["data_availability"]["prospective_data_available"] is False
        for report in catalog["reports"]:
            uri=origin+"/api/research/"+report["id"]
            response=page.request.get(uri,headers=headers)
            assert response.status==200
            head=page.request.head(uri,headers=headers)
            assert head.status==200 and not head.body() and int(head.headers["content-length"])==len(response.body())
            detail=response.json()
            safe_response = headers["Authorization"].split("Bearer ")[1] not in response.text() and str(root) not in response.text()
            assert safe_response, "private fixture value exposed"
            assert detail["report"]==report
            for artifact in detail["artifacts"]:
                data=wheel.read("tradebot/resources/research/"+report["id"]+"--"+artifact["id"]+"."+artifact["format"])
                assert sha256(data).hexdigest()==artifact["sha256"]
                if artifact["format"]=="json":
                    assert artifact["data"]==json.loads(data)
                else:
                    cols,*rows=csv.reader(StringIO(data.decode(),newline=""))
                    assert artifact["data"]=={"columns":cols,"rows":rows}
        for bad in ("/api/research/../../catalog.json","/api/research/%2e%2e/catalog.json","/api/research?file=x","/art/suong-mai-hero.webp?path=x","/art/unknown.webp"):
            assert page.request.get(origin+bad,headers=headers).status in (401,404)
        assert page.request.get(origin+"/api/research",headers={**headers,"Origin":"https://fixture.invalid"}).status==403
        assert page.request.get(origin+"/api/research",headers={**headers,"Host":"fixture.invalid"}).status==403
        assert page.request.post(origin+"/api/research",headers={**headers,"Origin":origin},data={}).status==405
        assert before=={p.name:sha256(p.read_bytes()).hexdigest() for p in root.glob("*.sqlite")}
        activate(page,'#nav [data-app-tab="lab"]')
        expect(page.locator("#run")).to_be_enabled()
        # Force the real local research endpoint to fail, verify that absence
        # remains visible and no successful result/target is fabricated.
        def unavailable(route):
            route.fulfill(status=503,json={"error":"synthetic unavailable catalog"})
        page.route("**/api/research",unavailable)
        with page.expect_response("**/api/research") as failed:
            activate(page,"#research > summary")
        assert failed.value.status==503
        expect(page.locator("#researchStatus")).to_contain_text("chưa khả dụng")
        expect(page.locator("#researchContent")).to_be_hidden()
        page.unroute("**/api/research",unavailable)
        activate(page,"#research > summary")
        with page.expect_response("**/api/research") as loaded:
            activate(page,"#research > summary")
        assert loaded.value.status==200
        expect(page.locator("#researchStatus")).to_contain_text("Chưa có ứng viên được phê duyệt")
        expect(page.locator("#researchLimit")).to_contain_text(re.compile(r"90.*234"))
        expect(page.locator("#researchLimit")).to_contain_text("Chưa có dữ liệu triển vọng đủ điều kiện")
        expect(page.locator("#researchCriteria")).to_contain_text("100")
        expect(page.locator("#researchReport option")).to_have_count(9)
        measure(page,size[0],["#researchReport","#lang"])
        axe(page,pytestconfig)
        with page.expect_response("**/api/research/prospective-audit") as selected:
            page.locator("#researchReport").select_option("prospective-audit")
        assert selected.value.status==200
        expect(page.locator("#researchDetail")).to_contain_text("Bị chặn trong kiểm toán lịch sử")
        # Natural browser download, compare exact API bytes parsed, never its
        # data paths. This is evidence, not a re-run or activation.
        download_button=page.locator("#researchDetail").get_by_role("button",name="Tải báo cáo JSON")
        expect(download_button).to_be_visible()
        with page.expect_download() as downloaded:
            download_button.click()
        assert json.loads(Path(downloaded.value.path()).read_text(encoding="utf-8"))==selected.value.json()
        activate(page,"#lang")
        expect(page.locator("html")).to_have_attribute("lang","en")
        expect(page.locator("#researchStatus")).to_contain_text("No candidate has been approved")
        expect(page.locator("#researchLimit")).to_contain_text("No eligible prospective data")
        expect(page.locator("#researchDetail")).to_contain_text("Blocked in historical audit")
        axe(page,pytestconfig)
        s=page.request.post(origin+"/api/logout",headers={**headers,"Origin":origin},data={})
        assert s.status==200
        assert page.request.get(origin+"/api/research",headers=headers).status==401
