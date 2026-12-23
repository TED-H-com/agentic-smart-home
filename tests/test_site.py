"""Keep the project page free of dead local links, missing images and one-language text."""
import json
import os
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
HOME = "https://ted-h-com.github.io/agentic-smart-home/"
REPOSITORY = "https://github.com/TED-H-com/agentic-smart-home"
PAGES = ("index.html", "404.html")
MANIFEST = ROOT / "candidates/haos_discovery/custom_components/agentic_discovery/manifest.json"


class Page(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.languages: list[str] = []
        self.feed((SITE / name).read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(values["id"])
        self.links += [values[name] for name in ("href", "src") if values.get(name)]
        classes = (values.get("class") or "").split()
        self.languages += [name for name in ("lang-zh", "lang-en") if name in classes]


class ProjectPage(unittest.TestCase):
    def test_local_links_and_images_exist(self):
        demo_built = (SITE / "demo/index.html").is_file()
        if os.environ.get("SITE_REQUIRE_DEMO"):
            # The Pages build must have produced the interactive demo.
            self.assertTrue(demo_built, "site/demo was not built")
        for name in PAGES:
            page = Page(name)
            self.assertTrue(page.links, name)
            for link in page.links:
                with self.subTest(page=name, link=link):
                    if link.startswith("https://"):
                        continue
                    self.assertNotRegex(link, r"^(http:|//|mailto:|javascript:)")
                    if link.startswith("#"):
                        self.assertIn(link[1:], page.ids)
                        continue
                    path = link.removeprefix("/agentic-smart-home/").split("#")[0].split("?")[0]
                    self.assertFalse(path.startswith("/"), "absolute paths break under the project prefix")
                    if path.startswith("demo/"):
                        if demo_built:
                            self.assertTrue((SITE / "demo/index.html").is_file())
                        continue
                    self.assertTrue((SITE / path).is_file(), f"missing {path}")

    def test_every_text_is_written_in_both_languages(self):
        for name in PAGES:
            languages = Page(name).languages
            self.assertTrue(languages, name)
            self.assertEqual(languages[::2], ["lang-zh"] * (len(languages) // 2), name)
            self.assertEqual(languages[1::2], ["lang-en"] * (len(languages) // 2), name)

    def test_external_links_stay_on_the_project_and_name_the_release(self):
        version = json.loads(MANIFEST.read_text())["version"]
        asset = f"{REPOSITORY}/releases/download/v{version}/agentic-discovery.zip"
        links = Page("index.html").links
        for link in links:
            if link.startswith("https://"):
                with self.subTest(link=link):
                    self.assertTrue(link.startswith((HOME, REPOSITORY, "https://teddashh.github.io/")))
                    # Install from a release, never from an expiring build artifact.
                    self.assertNotIn("/actions/runs/", link)
        self.assertIn(asset, links)
        for document in ("README.md", "docs/HAOS-DISCOVERY.md"):
            self.assertIn(asset, (ROOT / document).read_text(encoding="utf-8"), document)

    def test_address_is_the_same_everywhere(self):
        self.assertIn(f'<link rel="canonical" href="{HOME}">', (SITE / "index.html").read_text(encoding="utf-8"))
        self.assertIn(f"<loc>{HOME}</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn(f"Sitemap: {HOME}sitemap.xml", (SITE / "robots.txt").read_text(encoding="utf-8"))
