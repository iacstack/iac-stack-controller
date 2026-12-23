#!/usr/bin/env python3
"""Offline collector/control/export fixtures; no network, image build or execution."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from source_artifact_inventory import controls, package_rows, FlatExport
spec = importlib.util.spec_from_file_location('upstream_collector', ROOT / 'scripts/collect-upstream-sources.py')
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)


class Response(io.BytesIO):
    def __init__(self, body, length=None, done=lambda: None):
        super().__init__(body)
        self.headers = {'Content-Length': str(len(body) if length is None else length)}
        self.done = done

    def __exit__(self, *args):
        self.done()
        return super().__exit__(*args)


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / 'cache'
        self.cache.mkdir()
        self.output = self.root / 'output'
        self.body = b'opaque original source; never execute or extract\n'
        self.row = {'path': 'debian/example/1/example_1.orig.tar.xz',
            'url': 'https://deb.debian.org/debian/pool/e/example/example_1.orig.tar.xz',
            'sha256': hashlib.sha256(self.body).hexdigest(), 'bytes': len(self.body),
            'targets': ['controller'], 'kind': 'debian-source-file'}

    def index(self, rows=None):
        path = self.root / 'index.json'
        path.write_text(json.dumps({'schema': 1, 'project': 'iac-stack-controller',
            'platform': 'linux/amd64', 'files': rows if rows is not None else [self.row]}))
        return path

    def cached(self):
        (self.cache / self.row['sha256']).write_bytes(self.body)

    def test_cached_copy_is_verified_opaque_and_deterministic(self):
        self.cached()
        index = self.index()
        result = collector.collect(index, self.output, self.cache)
        self.assertEqual(result['files'], 1)
        self.assertEqual((self.output / self.row['path']).read_bytes(), self.body)
        self.assertEqual((self.output / 'SOURCEINDEX.json').read_bytes(), index.read_bytes())
        self.assertNotIn(str(self.root), (self.output / 'DELIVERY.json').read_text())
        other = self.root / 'other'
        collector.collect(index, other, self.cache)
        self.assertEqual((self.output / 'DELIVERY.json').read_bytes(), (other / 'DELIVERY.json').read_bytes())

    def test_missing_cache_requires_explicit_fetch(self):
        class Forbidden:
            def open(self, *args, **kwargs):
                raise AssertionError('No network may be attempted')
        with self.assertRaises(ValueError):
            collector.collect(self.index(), self.output, self.cache, opener=Forbidden())
        self.assertFalse(self.output.exists())

    def test_corrupt_cache_is_not_replaced_or_hidden_by_fetch(self):
        self.cached()
        (self.cache / self.row['sha256']).write_bytes(b'x' * len(self.body))
        with self.assertRaisesRegex(ValueError, 'SHA256'):
            collector.collect(self.index(), self.output, self.cache, fetch=True)
        self.assertFalse(self.output.exists())
        self.assertEqual((self.cache / self.row['sha256']).read_bytes(), b'x' * len(self.body))

    def test_cache_and_output_symlinks_or_existing_output_are_refused(self):
        self.cached()
        for kind in ['cache', 'output', 'parent']:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory(dir=self.root) as temporary:
                place = Path(temporary)
                output, cache = place / 'out', self.cache
                if kind == 'cache':
                    cache = place / 'cache'
                    cache.mkdir()
                    (cache / self.row['sha256']).symlink_to(self.cache / self.row['sha256'])
                elif kind == 'output':
                    output.symlink_to(self.root)
                else:
                    (place / 'link').symlink_to(self.root, target_is_directory=True)
                    output = place / 'link/out'
                with self.assertRaises(ValueError):
                    collector.collect(self.index(), output, cache)
        self.output.mkdir()
        (self.output / 'sentinel').write_text('keep')
        with self.assertRaises(ValueError):
            collector.collect(self.index(), self.output, self.cache)
        self.assertEqual((self.output / 'sentinel').read_text(), 'keep')

    def test_paths_reserved_names_prefixes_and_duplicates_rejected_before_io(self):
        for name in ['../escape', '/absolute', 'C:drive', 'a//b', 'a/../b', '.git/file',
                     'a\\b', 'SOURCEINDEX.json', 'DELIVERY.json/child']:
            with self.subTest(name=name):
                row = dict(self.row, path=name)
                with self.assertRaises(ValueError):
                    collector.collect(self.index([row]), self.output)
                self.assertFalse(self.output.exists())
        for rows in [[self.row, self.row], [dict(self.row, path='a'), dict(self.row, path='a/b')]]:
            with self.assertRaises(ValueError):
                collector.load_index(self.index(rows))

    def test_https_public_allowlist_and_redirects(self):
        for url in ['http://deb.debian.org/a', 'https://user:secret@deb.debian.org/a',
                    'file:///etc/passwd', 'https://127.0.0.1/a', 'https://example.invalid/a',
                    'https://deb.debian.org:8443/a', 'https://deb.debian.org/a?token=x']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                collector.public_url(url)
        handler = collector.PublicRedirect()
        request = urllib.request.Request('https://proxy.golang.org/module.zip', headers={'Authorization': 'do-not-forward'})
        redirected = handler.redirect_request(request, None, 302, '', {},
            'https://storage.googleapis.com/proxy-golang-org-prod/public-file?Signature=ephemeral')
        self.assertFalse(redirected.has_header('Authorization'))
        self.assertFalse(redirected.has_header('Cookie'))
        with self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, '', {}, 'https://127.0.0.1/a')

    def test_fetch_size_hash_and_error_failures_leave_no_output(self):
        cases = [('short', self.body[:-1], len(self.body)), ('long', self.body + b'x', len(self.body)),
                 ('hash', b'x' * len(self.body), len(self.body)), ('header', self.body, len(self.body) + 1)]
        for name, body, length in cases:
            with self.subTest(name=name):
                class Opener:
                    def open(self, request, timeout):
                        return Response(body, length)
                with self.assertRaises(ValueError):
                    collector.collect(self.index(), self.output, fetch=True, opener=Opener())
                self.assertFalse(self.output.exists())
        class Failed:
            def open(self, request, timeout):
                raise urllib.error.URLError('sensitive local diagnostic should not be printed')
        with self.assertRaisesRegex(ValueError, '^Public source transfer failed for debian/'):
            collector.collect(self.index(), self.output, fetch=True, opener=Failed())

    def test_fetch_is_anonymous_and_concurrency_never_exceeds_two(self):
        owner = self
        class Opener:
            active, peak = 0, 0
            lock = threading.Lock()
            def open(self, request, timeout):
                owner.assertFalse(request.has_header('Authorization'))
                owner.assertFalse(request.has_header('Cookie'))
                with self.lock:
                    self.active += 1
                    self.peak = max(self.peak, self.active)
                time.sleep(0.01)
                def done():
                    with self.lock:
                        self.active -= 1
                return Response(owner.body, done=done)
        opener = Opener()
        rows = [dict(self.row, path=f'example/{i}.zip') for i in range(5)]
        collector.collect(self.index(rows), self.output, fetch=True, opener=opener)
        self.assertLessEqual(opener.peak, 2)
        self.assertEqual(opener.active, 0)

    def test_invalid_budget_schema_and_real_index(self):
        for patch_value in [False, -1, collector.MAX_FILE + 1]:
            with self.subTest(size=patch_value), self.assertRaises(ValueError):
                collector.load_index(self.index([dict(self.row, bytes=patch_value)]))
        with patch.object(collector, 'MAX_TOTAL', 1), self.assertRaises(ValueError):
            collector.load_index(self.index())
        index = ROOT / 'licensing/upstream-source-index.json'
        value, _ = collector.load_index(index)
        self.assertEqual(set(value['expectedArtifacts']), {'controller', 'runner-terraform', 'runner-opentofu'})
        self.assertNotIn('/home/', index.read_text())
        self.assertNotIn('/mnt/', index.read_text())


class ControlTests(unittest.TestCase):
    def control(self):
        return ('Package: example\nVersion: 1:2.0-3+b1\nConffiles:\n /etc/example deadbeef\n'
            'Architecture: amd64\nStatus: install ok installed\nBuilt-Using: library (= 2.3-1)\n')

    def test_empty_header_owns_continuations_version_source_and_hash_stay_exact(self):
        fields = next(controls(self.control()))
        self.assertEqual(fields['version'], '1:2.0-3+b1')
        self.assertEqual(fields['conffiles'], '\n/etc/example deadbeef')
        rows = package_rows(self.control(), lambda _: b'notice')
        self.assertEqual(rows[0]['sourceVersion'], '1:2.0-3')
        self.assertEqual(rows[0]['copyrightSHA256'], hashlib.sha256(b'notice').hexdigest())
        self.assertEqual(rows[0]['builtUsing'], [{'sourcePackage': 'library', 'sourceVersion': '2.3-1'}])

    def test_duplicate_fields_bad_ids_versions_and_orphan_continuations_fail(self):
        cases = [self.control() + 'Version: 9\n', self.control() + 'version: 9\n', self.control().replace('Package: example', 'Package: ../bad'),
            self.control().replace('Version: 1:2.0-3+b1', 'Version: 1\n malicious'),
            ' orphan\n' + self.control(), self.control().replace(' (= 2.3-1)', ' (>= 2.3-1)')]
        for text in cases:
            with self.subTest(text=text), self.assertRaises(ValueError):
                package_rows(text, lambda _: b'notice')

    def export(self, entries):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w') as archive:
            for name, value, kind in entries:
                member = tarfile.TarInfo(name)
                if kind == 'link':
                    member.type, member.linkname = tarfile.SYMTYPE, value
                    archive.addfile(member)
                else:
                    member.size = len(value)
                    archive.addfile(member, io.BytesIO(value))
        stream.seek(0)
        return stream

    def test_flat_export_replaces_link_type_and_preserves_metadata_without_extraction(self):
        entries = [('usr/share/doc/example/copyright', '../other/copyright', 'link'),
                   ('usr/share/doc/example/copyright', b'correct', 'file'),
                   ('usr/share/doc/other/copyright', b'wrong', 'file')]
        value = FlatExport(self.export(entries))
        self.assertEqual(value.read('usr/share/doc/example/copyright'), b'correct')
        reverse = FlatExport(self.export([entries[1], entries[2], entries[0]]))
        self.assertEqual(reverse.read('usr/share/doc/example/copyright'), b'wrong')

    def test_flat_export_refuses_escape_and_link_cycles(self):
        for target in ['../../../../../../outside', 'copyright']:
            with self.subTest(target=target):
                value = FlatExport(self.export([('usr/share/doc/example/copyright', target, 'link')]))
                with self.assertRaises(ValueError):
                    value.read('usr/share/doc/example/copyright')
        with self.assertRaises(ValueError):
            FlatExport(self.export([('../outside', b'not written', 'file')]))


if __name__ == '__main__':
    unittest.main()
