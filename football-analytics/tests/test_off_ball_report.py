"""Verify the bilingual closed-stage report without opening any research inputs."""
import re

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.mark.parametrize("lang,negative,attribution", [
    ("zh-CN", "没有一场达到", "不是接应网络的贡献"),
    ("en", "no match met the target", "not a network gain"),
])
def test_public_report(lang, negative, attribution):
    url = "/research/off-ball-runs?lang=" + lang
    with TestClient(app) as client:
        response = client.get(url)
        assert response.status_code == 200
        article = response.text.split('<article class="run-report"', 1)[1].split("</article>", 1)[0]
        assert negative in article and attribution in article
        assert all(item in article for item in ("2.269", "2.268", "2.265", "28.01", "<math", "<table"))
        assert not any(item in article for item in ("<form", "<iframe", "/api/", "/Volumes/", "/Users/", "pff_local_audit"))
        if lang == "en":
            assert not re.search(r"[\u4e00-\u9fff]", article)
        overview = client.get("/research/overview?lang=" + lang)
        assert overview.text.count(url) >= 2  # navigation and map
        assert client.post(url).status_code == 405
