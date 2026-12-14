"""The published copy versions every local stylesheet and script by content hash
(scripts/seo/stamp_assets.py, archive §19.50), so new HTML never runs against a
browser's cached copy of last deploy's CSS."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("stamp_assets", ROOT / "scripts/seo/stamp_assets.py")
stamp_assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stamp_assets)


def _site(tmp_path, css="a{}"):
    (tmp_path / "s.css").write_text(css)
    (tmp_path / "x.js").write_text("1")
    (tmp_path / "index.html").write_text(
        '<link rel="stylesheet" href="/s.css"><link href="https://nhid-clinical.org/s.css">'
        '<script src="x.js"></script><script src="https://plausible.io/js/script.js"></script>'
    )
    return tmp_path


def test_local_links_get_a_content_version_and_external_ones_do_not(tmp_path):
    site = _site(tmp_path)
    stamp_assets.stamp(site)
    html = (site / "index.html").read_text()
    assert html.count("s.css?v=") == 2 and "x.js?v=" in html
    assert 'src="https://plausible.io/js/script.js"' in html


def test_a_changed_file_gets_a_new_version_and_restamping_is_a_no_op(tmp_path):
    one = _site(tmp_path / "a", "a{}") if (tmp_path / "a").mkdir() is None else None
    two = _site(tmp_path / "b", "a{color:red}") if (tmp_path / "b").mkdir() is None else None
    stamp_assets.stamp(one), stamp_assets.stamp(two)
    assert (one / "index.html").read_text() != (two / "index.html").read_text()
    before = (one / "index.html").read_text()
    assert stamp_assets.stamp(one) == (0, 0)
    assert (one / "index.html").read_text() == before


def test_the_pages_build_runs_the_stamp():
    assert "scripts/seo/stamp_assets.py" in (ROOT / "scripts/build_pages_site.sh").read_text()
