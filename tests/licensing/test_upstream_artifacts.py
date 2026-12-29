#!/usr/bin/env python3
"""Offline artifact/source drift and exact-container cleanup regressions."""
# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
spec = importlib.util.spec_from_file_location('artifact_source', ROOT/'scripts/verify-upstream-source-artifacts.py')
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


def add(archive, name, data, kind=tarfile.REGTYPE):
    row = tarfile.TarInfo(name)
    row.type, row.size = kind, len(data)
    archive.addfile(row, io.BytesIO(data) if row.isfile() else None)


class Payload(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root/'source.tar.gz'
        self.body = b'original upstream source\n'
        self.row = {'path': 'debian/example/1.0/example.orig.tar.xz', 'bytes': len(self.body),
                    'sha256': A.sha(self.body)}
        self.index = {'files': [self.row]}
        self.raw = json.dumps(self.index).encode()

    def archive(self, mode='valid'):
        with tarfile.open(self.path, 'w:gz') as stream:
            add(stream, A.PREFIX+'SOURCEINDEX.json', self.raw if mode != 'wrong-index' else b'{}')
            sums = self.row['sha256']+'  '+self.row['path']+'\n'
            add(stream, A.PREFIX+'SHA256SUMS', sums.encode())
            add(stream, A.PREFIX+'DELIVERY.json', json.dumps({'files': 1, 'bytes': len(self.body),
                'indexSHA256': A.sha(self.raw)}).encode())
            if mode != 'missing':
                add(stream, A.PREFIX+self.row['path'], self.body if mode != 'tampered' else b'x'*len(self.body),
                    tarfile.SYMTYPE if mode == 'link' else tarfile.REGTYPE)
            if mode == 'duplicate':
                add(stream, A.PREFIX+self.row['path'], self.body)
            if mode == 'unindexed':
                add(stream, A.PREFIX+'other.zip', b'x')

    def test_original_payload_copies_and_identity_pass(self):
        self.archive()
        result = A.check_payload(self.path, self.raw, self.index)
        self.assertEqual(result, {'indexSHA256': A.sha(self.raw), 'files': 1, 'bytes': len(self.body)})

    def test_missing_tampered_link_duplicate_unindexed_and_index_change_refuse(self):
        for mode in ('missing', 'tampered', 'link', 'duplicate', 'unindexed', 'wrong-index'):
            with self.subTest(mode=mode):
                self.archive(mode)
                with self.assertRaises(ValueError):
                    A.check_payload(self.path, self.raw, self.index)


class SourceRelations(unittest.TestCase):
    def test_current_index_has_exact_package_engine_file_target_relations(self):
        raw, index = A.load_index(ROOT)
        self.assertEqual(len(index['files']), 859)
        A.check_relations(index, ROOT)

    def test_disconnected_file_package_target_and_engine_indices_refuse(self):
        original = json.loads((ROOT/'licensing/upstream-source-index.json').read_bytes())
        cases = []
        value = copy.deepcopy(original)
        value['files'] = value['files'][:1]  # The independent-review regression.
        cases.append(value)
        value = copy.deepcopy(original)
        value['components'] = value['components'][1:]
        cases.append(value)
        value = copy.deepcopy(original)
        value['expectedArtifacts']['controller']['packages'][0]['sourceVersion'] = '0.0.0'
        cases.append(value)
        value = copy.deepcopy(original)
        value['files'][0]['targets'] = ['controller']
        cases.append(value)
        value = copy.deepcopy(original)
        engine = next(x for x in value['components'] if not x['id'].startswith('debian:'))
        engine['moduleSourceFiles'] = engine['moduleSourceFiles'][:1]
        cases.append(value)
        value = copy.deepcopy(original)
        value['expectedArtifacts']['runner-opentofu']['engine']['sha256'] = 'a'*64
        cases.append(value)
        value = copy.deepcopy(original)
        value['files'].append(dict(value['files'][0], path='unclaimed/original.tar.xz'))
        cases.append(value)
        for i, index in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(ValueError):
                A.check_relations(index, ROOT)

    def descriptor_fixture(self):
        directory='debian/example/1.0'
        dsc=directory+'/example_1.0.dsc'
        orig=directory+'/example_1.0.orig.tar.xz'
        digest=A.sha(b'original')
        body=('Format: 3.0 (quilt)\nSource: example\nVersion: 1.0\nChecksums-Sha256:\n '
              +digest+' 8 example_1.0.orig.tar.xz\n')
        signed=('-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA256\n\n'+body
                +'-----BEGIN PGP SIGNATURE-----\nfixture, not authenticated by this parser\n').encode()
        index={'components':[{'id':'debian:example@1.0','directory':directory,'sourcePackage':'example',
            'sourceVersion':'1.0','sourceFiles':[dsc,orig]}],
            'files':[{'path':dsc,'bytes':len(signed),'sha256':A.sha(signed)},
                     {'path':orig,'bytes':8,'sha256':digest}]}
        return index, {dsc:signed}, dsc, orig

    def test_pinned_descriptor_binds_original_names_hashes_sizes_and_source_identity(self):
        index, descriptors, dsc, orig = self.descriptor_fixture()
        A.check_descriptors(index, descriptors)
        for field in ('sourcePackage','sourceVersion'):
            changed=copy.deepcopy(index)
            changed['components'][0][field]='different'
            with self.assertRaises(ValueError):
                A.check_descriptors(changed, descriptors)
        for field, value in (('sha256','a'*64),('bytes',9)):
            changed=copy.deepcopy(index)
            changed['files'][1][field]=value
            with self.assertRaises(ValueError):
                A.check_descriptors(changed, descriptors)

    def test_omitting_companion_from_both_lists_cannot_leave_only_a_descriptor(self):
        index, descriptors, dsc, orig = self.descriptor_fixture()
        index['files']=index['files'][:1]
        index['components'][0]['sourceFiles']=[dsc]
        with self.assertRaisesRegex(ValueError, 'originals/patches'):
            A.check_descriptors(index,descriptors)


class Images(unittest.TestCase):
    def setUp(self):
        self.package = {'package': 'example', 'version': '1.0', 'architecture': 'amd64',
            'sourcePackage': 'example', 'sourceVersion': '1.0', 'builtUsing': [],
            'staticBuiltUsing': [], 'copyrightSHA256': 'a'*64}
        self.expected = {'packages': [self.package], 'engine': {'path': 'usr/local/bin/engine',
            'sha256': 'b'*64, 'noticePath': 'usr/share/licenses/iacstack/engine.txt', 'noticeSHA256': A.sha(b'notice')}}
        self.reader = unittest.mock.Mock()
        self.reader.packages.return_value = [self.package]
        self.reader.digest.return_value = 'b'*64
        self.reader.read.return_value = b'notice'

    def test_exact_os_and_engine_pass(self):
        with patch.object(A, 'check_notices', return_value={'goModules': 82}):
            self.assertEqual(A.check_image(self.reader, self.expected, ROOT)['installedPackages'], 1)

    def test_each_source_version_built_using_notice_and_extra_package_drifts_refuse(self):
        for field, value in (('version', '1.1'), ('sourcePackage', 'another'), ('sourceVersion', '1.1'),
                             ('copyrightSHA256', 'c'*64), ('builtUsing', [{'sourcePackage': 'extra', 'sourceVersion': '1.0'}])):
            with self.subTest(field=field), patch.object(A, 'check_notices', return_value={}):
                changed = dict(self.package, **{field: value})
                self.reader.packages.return_value = [changed]
                with self.assertRaises(ValueError):
                    A.check_image(self.reader, self.expected, ROOT)
        self.reader.packages.return_value = [self.package, dict(self.package, package='new')]
        with self.assertRaises(ValueError):
            A.check_image(self.reader, self.expected, ROOT)

    def test_engine_binary_or_notice_mismatch_refuses(self):
        for binary, notice in (('c'*64, b'notice'), ('b'*64, b'changed')):
            with patch.object(A, 'check_notices', return_value={}):
                self.reader.digest.return_value, self.reader.read.return_value = binary, notice
                with self.assertRaises(ValueError):
                    A.check_image(self.reader, self.expected, ROOT)

    def test_notice_inventory_uses_exact_current_terms_and_all_module_files(self):
        data = {}
        base = 'usr/share/licenses/iacstack/'
        for name in ('LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md'):
            data[base+name] = (ROOT/name).read_bytes()
        for name in (ROOT/'LICENSES').rglob('*'):
            if name.is_file():
                data[base+name.relative_to(ROOT).as_posix()] = name.read_bytes()
        inventory = json.loads((ROOT/'licensing/go-modules.json').read_bytes())
        rows = sorted((x['module'], x['version']) for x in inventory['modules'])
        data[base+'go-modules.tsv'] = ''.join(a+'\t'+b+'\n' for a,b in rows).encode()
        # File bodies stay tiny in this fixture; intercept SHA only for those
        # declared known hashes. One changed or extra body must still fail.
        known = {}
        for module in inventory['modules']:
            for file in module['legalFiles']:
                name = base+'third-party/'+module['module']+'/'+file['path']
                data[name] = name.encode()
                known[name.encode()] = file['sha256']
        for name, digest in json.loads((ROOT/'licensing/upstream-source-index.json').read_bytes())['goRuntimeNotices'].items():
            path = base+'third-party/go/'+name
            data[path] = path.encode()
            known[path.encode()] = digest
        reader = unittest.mock.Mock(data=data)
        reader.read.side_effect = data.get
        original = A.sha
        with patch.object(A, 'sha', side_effect=lambda x: known.get(x, original(x))):
            self.assertEqual(A.check_notices(reader, ROOT)['moduleLegalFiles'], 128)
            data[base+'third-party/unlisted/NOTICE'] = b'unlisted'
            with self.assertRaises(ValueError):
                A.check_notices(reader, ROOT)
            del data[base+'third-party/unlisted/NOTICE']
            data[base+'NOTICE'] = b'changed own notice'
            with self.assertRaises(ValueError):
                A.check_notices(reader, ROOT)

    def test_container_ref_binding_and_owned_cleanup_even_after_failed_check(self):
        digest, cid, source = 'sha256:'+'1'*64, '2'*64, '3'*40
        ref = '127.0.0.1:31234/iacstack-controller@'+digest
        image = {'Os': 'linux', 'Architecture': 'amd64', 'RepoDigests': [ref], 'Config': {'Labels': {
            'org.opencontainers.image.revision': source, 'io.iacstack.project-license': 'Apache-2.0'}}}
        calls = []
        def docker(*args):
            calls.append(args)
            if args[:2] == ('image', 'inspect'):
                return json.dumps([image]).encode()
            if args[0] == 'create':
                return cid.encode()
            if args[0] == 'rm':
                return b''
            raise AssertionError(args)
        with patch.object(A, 'docker', side_effect=docker), patch.object(A, 'container_state') as state, \
             patch.object(A.subprocess, 'run'), patch.object(A, 'FlatExport'), \
             patch.object(A, 'check_image', side_effect=ValueError('drift')):
            with self.assertRaisesRegex(ValueError, 'drift'):
                A.inspect_image(Path('/unused'), 'controller', digest, 'v0.5.0', source, {'packages': []}, ROOT)
            self.assertEqual(state.call_count, 2)
            self.assertEqual(calls[-1], ('rm', '--volumes', cid))
            create = next(x for x in calls if x[0] == 'create')
            self.assertIn('--pull=never', create)
            self.assertEqual(create[-1], ref)
            self.assertFalse(any(x[0] in ('run', 'start', 'exec', 'build', 'push', 'system', 'prune') for x in calls))
        image['RepoDigests'] = ['127.0.0.1:31234/iacstack-controller@sha256:'+'4'*64]
        calls.clear()
        with patch.object(A, 'docker', side_effect=docker):
            with self.assertRaisesRegex(ValueError, 'exact bundle digest'):
                A.inspect_image(Path('/unused'), 'controller', digest, 'v0.5.0', source, {'packages': []}, ROOT)
        self.assertFalse(any(x[0] == 'create' for x in calls))

    def test_cleanup_refuses_wrong_uid_label_ref_or_running_state(self):
        cid, token, ref = '2'*64, 'owned-token', 'local@sha256:'+'3'*64
        good = {'Id': cid, 'Config': {'Image': ref, 'Labels': {A.LABEL: token}},
                'State': {'Running': False, 'Status': 'created'}}
        with patch.object(A, 'docker', return_value=json.dumps([good]).encode()):
            A.container_state(cid, token, ref)
        cases = [dict(good, Id='4'*64), dict(good, State={'Running': True, 'Status': 'running'}),
                 dict(good, Config={'Image': ref, 'Labels': {A.LABEL: 'another'}}),
                 dict(good, Config={'Image': 'another', 'Labels': {A.LABEL: token}})]
        for case in cases:
            with patch.object(A, 'docker', return_value=json.dumps([case]).encode()), self.assertRaises(ValueError):
                A.container_state(cid, token, ref)


class Bindings(unittest.TestCase):
    def test_receipt_missing_modified_or_different_source_image_chart_refuses(self):
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder)
            raw, index = A.load_index(ROOT)
            (bundle/'source.tar.gz').write_bytes(b'source')
            manifest = {'version': 'v0.5.0', 'source_sha': 'a'*40, 'source_tree': 'b'*40,
                'source_archive': 'source.tar.gz', 'source_archive_sha256': A.sha(b'source'),
                'chart_archive_sha256': 'b'*64, 'digests': {x: 'sha256:'+'c'*64 for x in (*A.TARGETS, 'chart')}}
            (bundle/'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                A.check_record(bundle)
            modules = json.loads((ROOT/'licensing/go-modules.json').read_bytes())['modules']
            results = {}
            for target in A.TARGETS:
                expected = index['expectedArtifacts'][target]
                packages = sorted(expected['packages'], key=lambda x: x['package'])
                results[target] = {'installedPackages': len(packages),
                    'packageInventorySHA256': A.sha(json.dumps(packages, sort_keys=True).encode()),
                    'goModules': len(modules), 'moduleLegalFiles': sum(len(x['legalFiles']) for x in modules),
                    'goRuntimeLegalFiles': len(index['goRuntimeNotices'])}
                if 'engine' in expected:
                    results[target].update(engineBinarySHA256=expected['engine']['sha256'], engineNoticeSHA256=expected['engine']['noticeSHA256'])
            receipt = {'schema': 1, 'binding': A.identity(bundle, manifest, raw), 'images': results,
                       'payload': {'indexSHA256': A.sha(raw), 'files': len(index['files']), 'bytes': sum(x['bytes'] for x in index['files'])}}
            (bundle/A.RECEIPT).write_text(json.dumps(receipt))
            manifest['upstream_sources'] = {'file': A.RECEIPT, 'sha256': A.digest_file(bundle/A.RECEIPT),
                'source_index_sha256': A.sha(raw)}
            original = copy.deepcopy(manifest)
            (bundle/'manifest.json').write_text(json.dumps(manifest))
            A.check_record(bundle)
            for field in ('source_archive_sha256', 'chart_archive_sha256', 'version'):
                changed = copy.deepcopy(original)
                changed[field] = 'v0.5.1' if field == 'version' else 'd'*64
                (bundle/'manifest.json').write_text(json.dumps(changed))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    A.check_record(bundle)
            changed = copy.deepcopy(original)
            changed['digests']['controller'] = 'sha256:'+'d'*64
            (bundle/'manifest.json').write_text(json.dumps(changed))
            with self.assertRaises(ValueError):
                A.check_record(bundle)
            (bundle/'manifest.json').write_text(json.dumps(original))
            (bundle/A.RECEIPT).write_text('{}')
            with self.assertRaises(ValueError):
                A.check_record(bundle)

    def test_bundle_calls_actual_verifier_before_package_success_and_before_auth_promotion(self):
        text = (ROOT/'.github/ci/release-bundle.sh').read_text()
        package = text.split('package_bundle() (',1)[1].split('load_bundle() (',1)[0]
        self.assertLess(package.index('"$upstream_helper" verify'), package.index('Candidate manifest SHA-256'))
        promote = text.split('promote_bundle() {',1)[1]
        self.assertLess(promote.index('"$upstream_helper" check-record'), promote.index('oras login'))
        self.assertIn('if [[ -f licensing/upstream-source-index.json ]]', promote)
        # Its actual CLI rejects a missing receipt before any Docker operation.
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/'manifest.json').write_text('{}')
            result = subprocess.run([sys.executable, '-B', str(ROOT/'scripts/verify-upstream-source-artifacts.py'),
                'check-record', '--bundle', folder], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing or stale upstream', result.stderr)

    def test_real_promotion_entry_refuses_indexed_bundle_without_receipt_before_registry_auth(self):
        if not shutil.which('jq'):
            self.skipTest('requires jq')
        spec = importlib.util.spec_from_file_location('legacy_bundle', ROOT/'tests/release/test_bundle_promotion.py')
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
        fixture = legacy.ReleaseBundleTest('test_check_and_promote_without_rebuild')
        fixture.setUp()
        try:
            (fixture.root/'licensing').mkdir()
            (fixture.root/'licensing/upstream-source-index.json').write_text('{}')
            result = fixture.invoke('promote')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing or stale upstream', result.stderr)
            self.assertFalse((fixture.root/'registry.json').exists())
        finally:
            fixture.doCleanups()


class SourcePackager(unittest.TestCase):
    def test_real_packager_copies_indexed_sources_and_refuses_corrupt_offline_cache(self):
        if not shutil.which('go'):
            self.skipTest('requires Go')
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            repo, cache = temp/'repo', temp/'cache'
            (repo/'scripts').mkdir(parents=True)
            (repo/'licensing').mkdir()
            cache.mkdir()
            for name in ('package-corresponding-source.sh', 'release_profile.py', 'check-source-inputs.py', 'collect-upstream-sources.py'):
                shutil.copyfile(ROOT/'scripts'/name, repo/'scripts'/name)
            (repo/'go.mod').write_text('module example.invalid/iac-stack-controller\n\ngo 1.26.12\n')
            (repo/'go.sum').write_text('')
            for name in ('cmd/main.go', 'cmd/iacstack/main.go'):
                target=repo/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text('package main\nfunc main() {}\n')
            (repo/'scripts/collect-licenses.sh').write_text('#!/bin/sh\nset -eu\nmkdir "$1"\n: > "$1/go-modules.tsv"\n')
            # The metadata helper has its own real-Go suite. This fixture tests
            # this packager's argument/scratch boundary, not metadata semantics.
            (repo/'scripts/package-go-module-metadata.py').write_text(
                'import argparse\nfrom pathlib import Path\n'
                'p=argparse.ArgumentParser(); p.add_argument("command"); p.add_argument("--source"); '
                'p.add_argument("--output"); p.add_argument("--offline",action="store_true"); a=p.parse_args()\n'
                'assert a.command=="collect" and a.offline and Path(a.source)==Path.cwd()\n'
                'Path(a.output).mkdir(); (Path(a.output)/"fixture.txt").write_text("scratch only")\n')
            body=b'original source'
            digest=A.sha(body)
            (cache/digest).write_bytes(body)
            index={'schema':1,'project':'iac-stack-controller','platform':'linux/amd64','files':[
                {'path':'debian/example/1.0/source.tar.xz','url':'https://deb.debian.org/debian/pool/source.tar.xz',
                 'bytes':len(body),'sha256':digest,'targets':['controller']}]}
            raw=(json.dumps(index)+'\n').encode()
            (repo/'licensing/upstream-source-index.json').write_bytes(raw)
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1', GOTOOLCHAIN='local', GOWORK='off', GOPROXY='off',
                     GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1',
                     IACSTACK_SOURCE_OFFLINE='1', IACSTACK_UPSTREAM_SOURCE_CACHE=str(cache))
            def run(command):
                return subprocess.run(command,cwd=repo,env=env,capture_output=True,text=True,timeout=120)
            for command in (['git','init','-q'],['git','add','.'],
                    ['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                     '-c','core.hooksPath=/dev/null','commit','-q','-m','fixture']):
                result=run(command)
                self.assertEqual(result.returncode,0,result.stderr)
            result=run(['bash','scripts/package-corresponding-source.sh',str(temp/'out'),'v0.0.0'])
            self.assertEqual(result.returncode,0,result.stderr)
            archive=next((temp/'out').glob('*_source.tar.gz'))
            with tarfile.open(archive) as source:
                self.assertEqual(source.extractfile(A.PREFIX+index['files'][0]['path']).read(),body)
                self.assertEqual(source.extractfile(A.PREFIX+'SOURCEINDEX.json').read(),raw)
                self.assertEqual(source.extractfile('source/corresponding-source-module-metadata/fixture.txt').read(),b'scratch only')
            self.assertFalse((repo/'corresponding-source-upstream').exists())
            self.assertFalse((repo/'corresponding-source-module-metadata').exists())
            (cache/digest).write_bytes(b'changed')
            result=run(['bash','scripts/package-corresponding-source.sh',str(temp/'bad'),'v0.0.0'])
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(list((temp/'bad').glob('*_source.tar.gz')))


if __name__ == '__main__':
    unittest.main()
