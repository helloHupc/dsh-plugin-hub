import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
aggregate = runpy.run_path(str(ROOT / "scripts/aggregate.py"))


class SearchDescriptionsTest(unittest.TestCase):
    def test_secondary_description_survives_merge_and_sharding(self):
        source = {"plugins": [{
            "repository": {"url": "https://github.com/example/dsh-camera"},
            "description": {"en": "Viewfinder", "zh": "互动相机" + "示" * 220},
        }]}
        primary = {"full_name": "example/dsh-camera", "description": "Camera " * 50}
        for order in (["market", "topic"], ["topic", "market"]):
            sources = {"market": aggregate["parse_market_pro"](source), "topic": [primary]}
            merged, _ = aggregate["merge_all"]({key: sources[key] for key in order})
            plugin = merged["example/dsh-camera"]
            self.assertEqual(plugin["description"], primary["description"])
            self.assertEqual(plugin["description_zh"], source["plugins"][0]["description"]["zh"])
        records = self.prepare([plugin, dict(plugin, id="same", description=plugin["description_zh"]),
                                dict(plugin, id="other", description_zh=None)])
        self.assertEqual(records["example/dsh-camera"]["description_zh"], plugin["description_zh"][:200])
        self.assertEqual(records["example/dsh-camera"]["description_en"], "Viewfinder")
        self.assertNotIn("description_zh", records["same"])
        self.assertNotIn("description_zh", records["other"])

    def test_plain_descriptions_and_invalid_locales(self):
        source = {"plugins": [
            {"repository": {"url": "https://github.com/example/text"}, "description": "Plain text"},
            {"repository": {"url": "https://github.com/example/empty"},
             "description": {"zh": [], "en": "Only English"}},
        ]}
        parsed = aggregate["parse_market_pro"](source)
        self.assertEqual([item["description"] for item in parsed], ["Plain text", "Only English"])
        self.assertTrue(all(not item.get("description_zh") for item in parsed))

    def test_market_keywords_augment_search_without_changing_visible_tags(self):
        keywords = ["镜头工具", "Camera", "镜头工具", None, " ", "a" * 49]
        source = {"plugins": [{
            "repository": {"url": "https://github.com/example/dsh-camera"},
            "description": "Camera",
            "metadata": {"keywords": keywords},
        }]}
        parsed = aggregate["parse_market_pro"](source)
        merged, _ = aggregate["merge_all"]({"market": parsed})
        plugin = merged["example/dsh-camera"]
        self.assertEqual(plugin["tags"], [])
        record = self.prepare([plugin])[plugin["id"]]
        self.assertEqual(record["search_keywords"], ["镜头工具"])
        source["plugins"][0]["metadata"]["keywords"] = "not a list"
        self.assertFalse(aggregate["parse_market_pro"](source)[0].get("search_keywords"))

    def prepare(self, plugins):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "scripts").mkdir()
            data = {"meta": {}, "taxonomy": [], "plugins": plugins}
            (root / "data/plugins.json").write_text(json.dumps(data), encoding="utf-8")
            script = "scripts/prepare_site_data.js"
            shutil.copy(ROOT / script, root / script)
            subprocess.run(["node", script], cwd=root, check=True, capture_output=True)
            chunk = (root / "site/data/plugins-0.json").read_text(encoding="utf-8")
            return {p["id"]: p for p in json.loads(chunk)}


if __name__ == "__main__":
    unittest.main()
