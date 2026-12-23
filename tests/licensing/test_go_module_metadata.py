# SPDX-License-Identifier: Apache-2.0
"""Metadata-only tests; never compile the product or contact a network."""
from pathlib import Path
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('metadata', ROOT / 'scripts/package-go-module-metadata.py')
metadata = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metadata)


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        (self.source / 'go.mod').write_text('module example.org/main\n\ngo 1.20\n\nrequire example.org/dependency v1.0.0\n')
        (self.source / 'go.sum').write_text('')
        (self.source / 'main.go').write_text('package main\nimport _ "example.org/dependency"\nfunc main() {}\n')
        self.proxy = self.root / 'original-proxy'
        remote = self.proxy / 'example.org/dependency/@v'
        remote.mkdir(parents=True)
        mod = b'module example.org/dependency\n\ngo 1.20\n'
        (remote / 'v1.0.0.mod').write_bytes(mod)
        (remote / 'v1.0.0.info').write_text('{"Version":"v1.0.0","Time":"2026-01-01T00:00:00Z"}\n')
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as archive:
            archive.writestr('example.org/dependency@v1.0.0/go.mod', mod)
            archive.writestr('example.org/dependency@v1.0.0/dependency.go', 'package dependency\n')
        self.zip = data.getvalue()
        (remote / 'v1.0.0.zip').write_bytes(self.zip)
        self.cache = self.root / 'module-cache'
        env = metadata.environment(self.cache, offline=True, proxy=self.proxy.as_uri())
        env['GOCACHE'] = str(self.root / 'build-cache')
        # Standard Go creates the fixture's authentic h1 locks, not this script.
        downloaded = list(metadata.objects(metadata.go(self.source, env, 'mod', 'download', '-json', 'example.org/dependency@v1.0.0')))[0]
        (self.source / 'go.sum').write_text('example.org/dependency v1.0.0 ' + downloaded['Sum'] + '\n' +
            'example.org/dependency v1.0.0/go.mod ' + downloaded['GoModSum'] + '\n')
        dependencies = self.source / metadata.DEPENDENCIES
        dependencies.mkdir()
        zipped = dependencies / 'example.org/dependency@v1.0.0.zip'
        zipped.parent.mkdir(parents=True)
        zipped.write_bytes(self.zip)
        (dependencies / 'SHA256SUMS').write_text(hashlib.sha256(self.zip).hexdigest() +
            '  corresponding-source-dependencies/example.org/dependency@v1.0.0.zip\n')
        self.output = self.source / metadata.METADATA

    def collect(self):
        return metadata.collect(self.source, self.output, self.cache, offline=True, packages=['.'])

    def test_authentic_collect_and_offline_proxy_checksums(self):
        before = metadata.locks(self.source)
        index = self.collect()
        self.assertEqual(2, len(index['files']))
        self.assertEqual('main-only', index['profile']['scope'])
        self.assertFalse(index['profile']['allMVSGraphReproduction'])
        self.assertEqual({'mod', 'info'}, {row['kind'] for row in index['files']})
        self.assertNotIn(str(self.root), json.dumps(index))
        for row in index['files']:
            original = self.cache / 'cache/download' / row['path']
            self.assertEqual(original.read_bytes(), (self.output / row['path']).read_bytes())
        result = metadata.stage(self.source, self.root / 'offline-proxy')
        self.assertEqual(1, result['moduleZIPs'])
        self.assertEqual(before, metadata.locks(self.source))

    def test_existing_output_is_never_overwritten(self):
        self.collect()
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.collect()

    def test_missing_legacy_metadata_is_not_synthesized(self):
        (self.cache / 'cache/download/example.org/dependency/@v/v1.0.0.mod').unlink()
        with self.assertRaises(ValueError):
            self.collect()
        self.assertFalse((self.output / 'index.json').exists())

    def test_wrong_info_version_fails(self):
        file = self.cache / 'cache/download/example.org/dependency/@v/v1.0.0.info'
        file.write_text('{"Version":"v9.0.0"}\n')
        with self.assertRaises(ValueError):
            self.collect()

    def test_changed_metadata_hash_fails(self):
        index = self.collect()
        file = self.output / index['files'][0]['path']
        file.write_bytes(file.read_bytes() + b'tamper')
        with self.assertRaisesRegex(ValueError, 'hash/size'):
            metadata.stage(self.source, self.root / 'offline-proxy')

    def test_changed_mod_even_with_rehashed_index_fails_standard_go_h1(self):
        index = self.collect()
        row = next(row for row in index['files'] if row['kind'] == 'mod')
        file = self.output / row['path']
        file.write_bytes(file.read_bytes() + b'// tampered metadata\n')
        row['sha256'], row['bytes'] = metadata.sha(file), file.stat().st_size
        (self.output / 'index.json').write_text(json.dumps(index))
        with self.assertRaisesRegex(ValueError, 'checksum|verification'):
            metadata.stage(self.source, self.root / 'offline-proxy')

    def test_changed_zip_even_with_rehashed_manifest_fails_standard_go_h1(self):
        self.collect()
        path = self.source / metadata.DEPENDENCIES / 'example.org/dependency@v1.0.0.zip'
        with zipfile.ZipFile(path, 'a') as archive:
            archive.writestr('example.org/dependency@v1.0.0/extra.go', 'package dependency\n')
        (self.source / metadata.DEPENDENCIES / 'SHA256SUMS').write_text(metadata.sha(path) +
            '  corresponding-source-dependencies/example.org/dependency@v1.0.0.zip\n')
        with self.assertRaisesRegex(ValueError, 'checksum|verification'):
            metadata.stage(self.source, self.root / 'offline-proxy')

    def test_foreign_source_locks_fail(self):
        self.collect()
        (self.source / 'go.sum').write_text((self.source / 'go.sum').read_text() + '\n')
        with self.assertRaisesRegex(ValueError, 'different source'):
            metadata.stage(self.source, self.root / 'offline-proxy')

    def test_library_or_all_graph_claim_is_refused(self):
        (self.source / 'main.go').write_text('package library\nimport _ "example.org/dependency"\n')
        with self.assertRaisesRegex(ValueError, 'main packages only'):
            self.collect()
        (self.source / 'main.go').write_text('package main\nimport _ "example.org/dependency"\nfunc main() {}\n')
        index = self.collect()
        index['profile']['allMVSGraphReproduction'] = True
        (self.output / 'index.json').write_text(json.dumps(index))
        with self.assertRaisesRegex(ValueError, 'distributed mains only'):
            metadata.stage(self.source, self.root / 'offline-proxy')

    def test_path_escape_symlink_and_replacements_refused(self):
        for value in ['../secret', '/secret', 'module/../secret', 'x!y', 'x%20y']:
            with self.assertRaises(ValueError):
                metadata.escaped(value)
        (self.source / 'go.sum').unlink()
        (self.source / 'go.sum').symlink_to(self.root / 'secret')
        with self.assertRaisesRegex(ValueError, 'Symlink'):
            metadata.locks(self.source)
        with self.assertRaisesRegex(ValueError, 'Replaced/local'):
            metadata.module_set([{'Path': 'example.org/dependency', 'Version': 'v1.0.0', 'Replace': {'Path': '/private'}}])

    def test_controlled_environment_excludes_credentials(self):
        original = os.environ.get('SYNTHETIC_SECRET')
        try:
            os.environ['SYNTHETIC_SECRET'] = 'fixture-secret'
            self.assertNotIn('SYNTHETIC_SECRET', metadata.environment())
        finally:
            if original is None: os.environ.pop('SYNTHETIC_SECRET', None)
            else: os.environ['SYNTHETIC_SECRET'] = original

    def test_info_credentials_private_paths_and_unknown_fields_refused(self):
        for extra in [{'Origin': {'URL': 'https://user:secret@example.org/repo'}},
                      {'Origin': {'URL': 'file:///private/repo'}},
                      {'Origin': {'Dir': '/private/repo'}},
                      {'Origin': {'Subdir': '../../private'}}]:
            with self.subTest(metadata=extra):
                with self.assertRaises(ValueError):
                    metadata.check_info(json.dumps({'Version': 'v1.0.0', **extra}), 'v1.0.0')

    def test_origin_queries_fragments_and_private_hosts_refused_without_network(self):
        for url in ['https://example.org/repo?access_token=synthetic', 'https://example.org/repo#token',
                    'https://127.0.0.1/repo', 'https://10.1.2.3/repo', 'https://[::1]/repo',
                    'https://[::ffff:127.0.0.1]/repo', 'https://localhost/repo',
                    'https://host.local/repo', 'https://host.internal/repo', 'https://intranet/repo']:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    metadata.check_info(json.dumps({'Version': 'v1.0.0', 'Origin': {'URL': url}}), 'v1.0.0')
        metadata.check_info('{"Version":"v1.0.0","Origin":{"URL":"https://github.com/public/repo"}}', 'v1.0.0')


if __name__ == '__main__':
    unittest.main()
