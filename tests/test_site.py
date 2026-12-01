"""scripts/build_site.py: the GitHub Pages site built from posts/ and methods/."""
import importlib.util
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from topic_mail.posts import write_post

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
build_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_site)


def test_site_from_posts_and_methods(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-topic")
    root = tmp_path / "repo"
    (root / "methods").mkdir(parents=True)
    shutil.copy(ROOT / "tests" / "fixtures" / "methods_water.md", root / "methods" / "water.md")
    (root / "config").mkdir()
    (root / "config" / "topic.yaml").write_text("")
    (root / "lists").mkdir()
    write_post(root, "Drinking water in the Sample Register", "water", "2026-11-16",
               "Drinking water in the Sample Register: Utilities must replace lead lines", "Lead.\n\n---\n[How](https://x/#how)\n",
               sent_at="2026-11-24T14:00:00Z")
    write_post(root, "Drinking water in the Sample Register", "water", "2026-11-09",
               "Drinking water in the Sample Register: PFAS limits proposed", "Earlier.\n", example=True)
    build_site.build(tmp_path / "_site", root)
    index = (tmp_path / "_site" / "index.html").read_text()
    assert 'id="how"' in index and "Sent November 24, 2026" in index and "Week of Nov 9–Nov 15" in index
    assert index.index("2026-11-16/") < index.index("2026-11-09/")          # newest first
    assert "https://github.com/someone/their-topic/blob/main/config/topic.yaml" in index
    assert "https://github.com/someone/their-topic/tree/main/lists" in index
    feed = ET.parse(tmp_path / "_site" / "feed.xml").getroot()
    links = [i.findtext("link") for i in feed.iter("item")]
    assert links[0] == "https://someone.github.io/their-topic/2026-11-16/"
    assert (tmp_path / "_site" / "2026-11-16" / "index.html").exists()


def test_site_with_no_posts_yet(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    build_site.build(tmp_path / "_site", tmp_path)
    assert "No editions yet" in (tmp_path / "_site" / "index.html").read_text()
    ET.parse(tmp_path / "_site" / "feed.xml")


def test_an_examples_label_is_its_period_front_matter(tmp_path, monkeypatch):
    from story.run import add_front_matter
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    p = write_post(tmp_path, "Drinking water in the Sample Register", "water", "2026-11-09",
                   "Drinking water in the Sample Register: PFAS limits proposed", "Earlier.\n", example=True)
    assert add_front_matter(p, "period", "Week of Nov 9–Nov 15 (corrected)")
    assert not add_front_matter(p, "period", "again")      # never written twice: the hub rejects a repeated key
    build_site.build(tmp_path / "_site", tmp_path)
    assert "Week of Nov 9–Nov 15 (corrected)" in (tmp_path / "_site" / "index.html").read_text()
