#!/usr/bin/env python3
"""Guard disabled optional features and preserve every other output byte."""
# SPDX-License-Identifier: AGPL-3.0-only
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("guard_assets", ROOT/"website/scripts/guard-official-assets.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class OptionalAssets(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name)
        for name in guard.OPTIONAL:
            file = self.output/name
            file.parent.mkdir(exist_ok=True)
            file.write_text("untouched upstream source copy")
        (self.output/"index.html").write_text('<pre class="chroma"><code>example</code></pre>')
        (self.output/"js/main.js").write_text("bootstrap; clickToCopy; search; tabs;")

    def test_only_the_three_unused_outputs_are_removed(self):
        before = {p.relative_to(self.output):p.read_bytes() for p in self.output.rglob("*") if p.is_file()}
        self.assertEqual(set(guard.filter_output(self.output, [{"params": {}}])), set(guard.OPTIONAL))
        for name, content in before.items():
            if name.as_posix() not in guard.OPTIONAL:
                self.assertEqual((self.output/name).read_bytes(), content)

    def test_enabled_effective_language_or_profile_blocks_removal(self):
        for config in [{"params":{"plantuml":{"enable":True}}}, {"params":{"prism_syntax_highlighting":True}}]:
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    guard.filter_output(self.output, [{"params":{}}, config])
                self.assertTrue(all((self.output/n).exists() for n in guard.OPTIONAL))

    def test_dynamic_or_html_consumer_blocks_removal(self):
        for consumer in ['deflate(s,9)', 'Prism.highlightAll()', '<script src="js/prism.js"></script>']:
            (self.output/"js/main.js").write_text(consumer)
            with self.subTest(consumer=consumer):
                with self.assertRaises(ValueError):
                    guard.filter_output(self.output, [{"params":{}}])
                self.assertTrue(all((self.output/n).exists() for n in guard.OPTIONAL))


    def test_official_workflows_guard_output_before_either_upload(self):
        workflow = (ROOT/".github/workflows/documentation.yml").read_text()
        build = workflow.index('          hugo "${args[@]}"')
        check = workflow.index('          python3 scripts/guard-official-assets.py "${guard_args[@]}"')
        self.assertLess(build, check)
        for upload in ["actions/upload-artifact@", "actions/upload-pages-artifact@"]:
            self.assertLess(check, workflow.index(upload))
        self.assertIn('guard_args+=(--base-url "${PAGES_BASE_URL%/}/")', workflow)
        preview = (ROOT/"website/scripts/build-preview.sh").read_text()
        self.assertLess(preview.index('hugo --baseURL "$preview_url"'),
                        preview.index('python3 scripts/guard-official-assets.py'))


if __name__ == "__main__":
    unittest.main()
