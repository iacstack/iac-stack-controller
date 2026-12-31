#!/usr/bin/env python3
"""Bind copied upstream sources to the exact release image inventories.

Uses Docker's flattened export of a non-running, labelled container, not an OCI
layer interpreter. No image command is executed. A receipt is evidence of these
checks, never a legal conclusion or proof of public source availability.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import tarfile
import tempfile
import uuid

sys.dont_write_bytecode = True
from release_profile import native as native_profile
from source_artifact_inventory import FlatExport, controls, require

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ('controller', 'runner-opentofu', 'runner-terraform')
HEX = re.compile(r'[a-f0-9]{64}')
LABEL = 'io.iacstack.upstream-source-check'
RECEIPT = 'upstream-source-verification.json'
PREFIX = 'source/corresponding-source-upstream/'


def digest_file(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for part in iter(lambda: source.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    require(path.is_file() and not path.is_symlink(), 'Missing or linked metadata file')
    require(path.stat().st_size <= 4 * 1024 * 1024, 'Oversized metadata file')
    return json.loads(path.read_bytes())


def bundle_file(bundle, name):
    require(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name)
            and name not in {'.', '..'}, 'Invalid bundle file name')
    path = bundle / name
    require(path.is_file() and not path.is_symlink(), 'Missing or linked bundle file')
    return path


def load_index(root):
    path = root / 'licensing/upstream-source-index.json'
    spec = importlib.util.spec_from_file_location('source_collector', root / 'scripts/collect-upstream-sources.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    index, raw = module.load_index(path)
    require(set(index.get('expectedArtifacts', {})) == set(TARGETS), 'Expected three image targets')
    check_relations(index, root)
    return raw, index


def check_relations(index, root):
    """No artifact/source claim may become disconnected from its actual files."""
    files = {x['path']: x for x in index['files']}
    components = index.get('components', [])
    require(components and len({x['id'] for x in components}) == len(components), 'Missing or duplicate source components')
    claims, required, debian = {}, {}, {}
    for target, expected in index['expectedArtifacts'].items():
        packages = expected['packages']
        require(packages and len({x['package'] for x in packages}) == len(packages), 'Missing or duplicate expected packages')
        for package in packages:
            pairs = [(package['sourcePackage'], package['sourceVersion'])]
            pairs += [(x['sourcePackage'], x['sourceVersion']) for key in ('builtUsing', 'staticBuiltUsing') for x in package[key]]
            for pair in pairs:
                required.setdefault(pair, set()).add(target)
    for component in components:
        if component['id'].startswith('debian:'):
            pair = (component['sourcePackage'], component['sourceVersion'])
            require(pair not in debian and component['id'] == 'debian:' + pair[0] + '@' + pair[1], 'Duplicate or mismatched Debian component')
            require(set(component['targets']) == required.get(pair), 'Debian source applicability differs from actual packages')
            paths = component['sourceFiles']
            require(paths and len(set(paths)) == len(paths) and sum(x.endswith('.dsc') for x in paths) == 1,
                    'Debian source set needs one descriptor and its originals/patches')
            require(all(x in files and x.rsplit('/', 1)[0] == component['directory']
                        and files[x]['kind'] == 'debian-source-file' for x in paths), 'Missing or misplaced Debian source file')
            debian[pair] = component
            for path in paths:
                require(path not in claims, 'Source file claimed by multiple Debian components')
                claims[path] = set(component['targets'])
    require(set(debian) == set(required), 'Required Debian source pair has no component')
    engines = [x for x in components if not x['id'].startswith('debian:')]
    inventories = [read_json(x) for x in sorted((root/'licensing/engines').glob('*-linux-amd64.json'))]
    require(len(engines) == len(inventories) == 2, 'Expected two engine source inventories')
    by_id = {x['id']: x for x in engines}
    for inventory in inventories:
        engine, version = inventory['engine'], inventory['engineVersion']
        target, ident = 'runner-' + engine, engine + '-' + version
        require(target in TARGETS and ident in by_id, 'Missing expected engine source component')
        component = by_id[ident]
        source = inventory['engineSource']
        require(component['targets'] == [target] and component['sourceCommit'] == source['commit']
                and component['noticeBundle'] == inventory['noticeBundle'], 'Engine source/component identity differs')
        path = component['sourceFile']
        require(path == 'engines/' + ident + '/source.zip' and path in files
                and files[path]['sha256'] == source['sha256'] and files[path]['url'] == source['sourceURL']
                and files[path]['kind'] == 'engine-source-zip', 'Engine source archive differs or is missing')
        claims.setdefault(path, set()).add(target)
        external, local = {}, []
        for module in inventory['modules']:
            if module['sourceKind'] == 'public-go-module':
                name = 'engine-modules/' + module['effectiveModule'] + '@' + module['effectiveVersion'] + '.zip'
                require(name in files and files[name]['sha256'] == module['archiveSHA256']
                        and files[name]['url'] == module['sourceURL'] and files[name]['kind'] == 'go-module-zip',
                        'Engine dependency source archive differs or is missing')
                external[name] = True
                claims.setdefault(name, set()).add(target)
            else:
                require(module['sourceKind'] == 'engine-source-archive' and module['sourceCommit'] == source['commit']
                        and module['sourceArchiveSHA256'] == source['sha256'], 'Unbound local engine module')
                local.append(module['sourcePath'])
        require(sorted(component['moduleSourceFiles']) == sorted(external)
                and sorted(component['localModulePathsInEngineSource']) == sorted(local), 'Engine module source closure differs')
        actual = index['expectedArtifacts'][target]['engine']
        require(actual['sha256'] == inventory['binarySHA256'] and actual['noticeSHA256'] == inventory['noticeBundle']['sha256'],
                'Artifact engine differs from its source inventory')
    require(set(claims) == set(files), 'Missing or unclaimed original source files')
    require(all(set(files[path]['targets']) == targets for path, targets in claims.items()), 'Original source file target scope differs')


def check_descriptors(index, descriptor_bytes):
    """Read pinned original .dsc text/checksums; no signature claim or extraction."""
    files = {x['path']: x for x in index['files']}
    for component in index.get('components', []):
        if not component['id'].startswith('debian:'):
            continue
        path = next(x for x in component['sourceFiles'] if x.endswith('.dsc'))
        require(path in descriptor_bytes, 'Missing Debian descriptor bytes')
        lines = descriptor_bytes[path].decode('utf-8').splitlines()
        if lines and lines[0] == '-----BEGIN PGP SIGNED MESSAGE-----':
            start = lines.index('') + 1
            end = lines.index('-----BEGIN PGP SIGNATURE-----', start)
            lines = [x[2:] if x.startswith('- ') else x for x in lines[start:end]]
        fields = list(controls('\n'.join(lines)))
        require(len(fields) == 1 and fields[0]['source'] == component['sourcePackage']
                and fields[0]['version'] == component['sourceVersion'], 'Descriptor source identity differs')
        companions = {}
        for line in fields[0]['checksums-sha256'].splitlines():
            if not line.strip():
                continue
            match = re.fullmatch(r'\s*([a-f0-9]{64})\s+([0-9]+)\s+([A-Za-z0-9][A-Za-z0-9_.+~:-]*)\s*', line)
            require(match is not None, 'Invalid original descriptor checksum entry')
            name = component['directory'] + '/' + match[3]
            require(name not in companions, 'Duplicate original descriptor entry')
            companions[name] = (match[1], int(match[2]))
        require(set(companions) == set(component['sourceFiles']) - {path}, 'Descriptor originals/patches are missing or unindexed')
        require(all((files[name]['sha256'], files[name]['bytes']) == values for name, values in companions.items()),
                'Descriptor original source checksum/size differs from index')


def check_payload(archive, raw, index):
    """Check original copies in the source tar without extraction or execution."""
    expected = {PREFIX + row['path']: row for row in index['files']}
    special = {PREFIX + x for x in ('SOURCEINDEX.json', 'SHA256SUMS', 'DELIVERY.json')}
    seen, metadata, descriptors = set(), {}, {}
    with tarfile.open(archive, 'r|gz') as source:
        for i, member in enumerate(source):
            require(i < 300000, 'Source archive member budget exceeded')
            if not member.name.startswith(PREFIX):
                continue
            if member.isdir():
                continue
            require(member.isfile() and member.name not in seen, 'Linked or duplicate upstream source payload')
            seen.add(member.name)
            if member.name in special:
                require(member.size <= 4 * 1024 * 1024, 'Oversized source delivery metadata')
                metadata[member.name.removeprefix(PREFIX)] = source.extractfile(member).read()
                continue
            require(member.name in expected, 'Unindexed upstream source payload')
            row = expected[member.name]
            require(member.size == row['bytes'], 'Source payload size mismatch')
            h = hashlib.sha256()
            body = source.extractfile(member)
            descriptor = bytearray() if member.name.endswith('.dsc') else None
            require(descriptor is None or member.size <= 1024 * 1024, 'Oversized Debian descriptor')
            for part in iter(lambda: body.read(1024 * 1024), b''):
                h.update(part)
                if descriptor is not None:
                    descriptor.extend(part)
            require(h.hexdigest() == row['sha256'], 'Source payload checksum mismatch')
            if descriptor is not None:
                descriptors[member.name.removeprefix(PREFIX)] = bytes(descriptor)
    require(seen == set(expected) | special, 'Missing upstream source copies/metadata')
    require(metadata['SOURCEINDEX.json'] == raw, 'Source archive index differs from candidate index')
    sums = ''.join(x['sha256'] + '  ' + x['path'] + '\n'
                   for x in sorted(index['files'], key=lambda x: x['path'])).encode()
    require(metadata['SHA256SUMS'] == sums, 'Source payload checksum list differs')
    delivery = json.loads(metadata['DELIVERY.json'])
    require(delivery['indexSHA256'] == sha(raw) and delivery['files'] == len(index['files'])
            and delivery['bytes'] == sum(x['bytes'] for x in index['files']), 'Source delivery record differs')
    check_descriptors(index, descriptors)
    return {'indexSHA256': sha(raw), 'files': len(index['files']), 'bytes': delivery['bytes']}


def check_notices(reader, root):
    base = 'usr/share/licenses/iacstack/'
    expected = {base + x: (root / x).read_bytes() for x in ('LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md')}
    for path in (root / 'LICENSES').rglob('*'):
        if path.is_file():
            expected[base + path.relative_to(root).as_posix()] = path.read_bytes()
    for name, raw in expected.items():
        require(reader.read(name) == raw, 'Project or preserved upstream notice mismatch')
    go = read_json(root / 'licensing/go-modules.json')
    rows = sorted((x['module'], x['version']) for x in go['modules'])
    require(reader.read(base + 'go-modules.tsv') == ''.join(a + '\t' + b + '\n' for a, b in rows).encode(),
            'Linked Go module inventory mismatch')
    expected_legal = {}
    for module in go['modules']:
        for row in module['legalFiles']:
            expected_legal[base + 'third-party/' + module['module'] + '/' + row['path']] = row['sha256']
    # Go runtime terms are captured by exact bytes in the index, not inferred from a licence name.
    common = read_json(root / 'licensing/upstream-source-index.json')['goRuntimeNotices']
    expected_legal.update({base + 'third-party/go/' + x: h for x, h in common.items()})
    actual = {name: sha(raw) for name, raw in reader.data.items() if name.startswith(base + 'third-party/')}
    require(actual == expected_legal, 'Go legal-file inventory or contents mismatch')
    return {'goModules': len(rows), 'moduleLegalFiles': sum(len(x['legalFiles']) for x in go['modules']),
            'goRuntimeLegalFiles': len(common)}


def check_image(reader, expected, root):
    packages = reader.packages()
    require(packages == sorted(expected['packages'], key=lambda x: x['package']),
            'OS package/source/version/copyright/Built-Using drift: update sources before packaging')
    result = {'installedPackages': len(packages), 'packageInventorySHA256': sha(json.dumps(packages, sort_keys=True).encode())}
    result.update(check_notices(reader, root))
    if 'engine' in expected:
        engine = expected['engine']
        require(reader.digest(engine['path']) == engine['sha256'], 'Engine binary differs from reviewed source index')
        require(reader.read(engine['noticePath']) is not None and sha(reader.read(engine['noticePath'])) == engine['noticeSHA256'],
                'Engine notice differs from reviewed source index')
        result['engineBinarySHA256'] = engine['sha256']
        result['engineNoticeSHA256'] = engine['noticeSHA256']
    return result


def docker(*args):
    # Error bodies can include registry metadata; surface only the failed operation.
    try:
        return subprocess.check_output(['docker', *args], stderr=subprocess.DEVNULL, timeout=90)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise ValueError('Docker ' + args[0] + ' failed') from error


def container_state(cid, token, ref):
    data = json.loads(docker('inspect', cid))
    require(len(data) == 1 and data[0]['Id'] == cid, 'Container identity changed')
    item = data[0]
    require(item['Config']['Labels'].get(LABEL) == token and item['Config']['Image'] == ref
            and not item['State']['Running'] and item['State']['Status'] == 'created',
            'Refusing unknown, changed or running verification container')


def limited_export():
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024**3, 2 * 1024**3))


def inspect_image(bundle, target, digest, version, source_sha, expected, root):
    tag = 'iacstack-' + target + ':' + version
    images = json.loads(docker('image', 'inspect', tag))
    require(len(images) == 1 and images[0]['Os'] == 'linux' and images[0]['Architecture'] == 'amd64',
            'Wrong image platform')
    labels = images[0].get('Config', {}).get('Labels', {})
    require(labels.get('org.opencontainers.image.revision') == source_sha
            and labels.get('io.iacstack.project-license') == 'Apache-2.0', 'Image source/licence labels differ')
    refs = [x for x in images[0].get('RepoDigests', [])
            if re.fullmatch(r'127\.0\.0\.1:[0-9]+/iacstack-' + re.escape(target) + '@' + re.escape(digest), x)]
    require(refs, 'Loaded local image is not bound to the exact bundle digest')
    ref, token = refs[0], uuid.uuid4().hex
    cid = docker('create', '--pull=never', '--name', 'iacstack-source-check-' + token,
                 '--label', LABEL + '=' + token, '--network', 'none', '--read-only',
                 '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', ref).decode().strip()
    require(HEX.fullmatch(cid) is not None, 'Invalid verification container ID')
    try:
        container_state(cid, token, ref)
        with tempfile.TemporaryFile() as stream:
            try:
                subprocess.run(['docker', 'export', cid], stdout=stream, stderr=subprocess.DEVNULL,
                               timeout=180, check=True, preexec_fn=limited_export)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                raise ValueError('Bounded Docker export failed') from error
            stream.seek(0)
            binaries = [expected['engine']['path']] if 'engine' in expected else []
            reader = FlatExport(stream, binaries)
        return check_image(reader, expected, root)
    finally:
        # Exact owned non-running object only. A failed ownership check fails cleanup closed.
        container_state(cid, token, ref)
        docker('rm', '--volumes', cid)


def check_chart(bundle, manifest, root):
    name = 'iacstack-controller-' + manifest['version'].removeprefix('v') + '.tgz'
    chart = bundle_file(bundle, name)
    require(digest_file(chart) == manifest['chart_archive_sha256'], 'Chart checksum differs')
    expected = {'iacstack-controller/' + x: (root / 'charts/iacstack-controller' / x).read_bytes()
                for x in ('LICENSE', 'NOTICE')}
    seen = set()
    with tarfile.open(chart, 'r:gz') as archive:
        for member in archive:
            if member.name in expected:
                require(member.isfile() and member.name not in seen and member.size <= 1024 * 1024,
                        'Invalid chart legal file')
                require(archive.extractfile(member).read() == expected[member.name], 'Chart legal bytes differ')
                seen.add(member.name)
    require(seen == set(expected), 'Missing chart legal files')


def identity(bundle, manifest, raw):
    require(manifest['version'].startswith('v') and re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+(?:-(?:rc|alpha|beta)\.[0-9]+)?', manifest['version']),
            'Invalid candidate version')
    targets = set(TARGETS) | {'chart'}
    if native_profile(manifest['version']):
        targets.add('runner-ansible')
    require(set(manifest['digests']) == targets, 'Unexpected candidate targets')
    require(all(re.fullmatch('sha256:[a-f0-9]{64}', x) for x in manifest['digests'].values()), 'Invalid candidate digests')
    require(all(re.fullmatch('[a-f0-9]{40}', manifest.get(key, '')) for key in ('source_sha', 'source_tree')),
            'Invalid candidate source identity')
    require(all(HEX.fullmatch(manifest.get(key, '')) for key in ('source_archive_sha256', 'chart_archive_sha256')),
            'Invalid candidate archive identity')
    archive = bundle_file(bundle, manifest['source_archive'])
    require(digest_file(archive) == manifest['source_archive_sha256'], 'Source archive digest differs')
    return {'sourceIndexSHA256': sha(raw), 'sourceArchiveSHA256': manifest['source_archive_sha256'],
            'digests': manifest['digests'], 'chartArchiveSHA256': manifest['chart_archive_sha256'],
            'version': manifest['version'], 'sourceSHA': manifest['source_sha'], 'sourceTree': manifest['source_tree']}


def check_kubectl(hashes, arch, root):
    data = read_json(root / 'licensing/native/kubectl.json')
    require(hashes.get('usr/local/bin/kubectl') == data['platforms'][arch]['binarySHA256'],
            'kubectl binary differs from reviewed build for ' + arch)
    require(hashes.get('usr/share/licenses/iacstack/kubectl-NOTICES.txt') == data['noticeSHA256']
            == digest_file(root / 'licensing/native/kubectl-NOTICES.txt'), 'kubectl notices differ')


def check_inventory(folder, name, arch, producer, config, manifest, notices, index, cli, engines, root):
    key = arch + '/' + name
    path = folder / (name + '-inventory.json')
    record = read_json(path)
    require(producer['inventories'][name] == digest_file(path) and record['config'] == config
            and record['target'] == name and record['revision'] == manifest['source_sha']
            and record['platform'] == 'linux/' + arch and record['notices'] == notices
            and record['packages'] == index['expectedArtifacts'][key], 'Installed package or notice drift: ' + key)
    hashes = record['binaries']
    if name != 'controller':
        check_kubectl(hashes, arch, root)
        cli.add(hashes['usr/local/bin/iacstack'])
    if name in ('runner-terraform', 'runner-opentofu'):
        engine = name.removeprefix('runner-')
        row, = [x for x in engines if x['engine'] == engine and x['verifiedPlatform'] == record['platform']]
        meta = read_json(root / row['inventory'])
        binary = 'usr/local/bin/' + ('tofu' if engine == 'opentofu' else engine)
        require(digest_file(root / row['inventory']) == row['inventorySHA256'] and
                binary not in hashes and
                meta['binarySHA256'] == row['binarySHA256'] == record['runtimeBinarySHA256'] and
                digest_file(root / row['noticeBundle']) == meta['noticeBundle']['sha256'] ==
                row['noticeBundleSHA256'], 'Engine source binding differs')
    return len(record['packages'])


def native_evidence(bundle, manifest, root, *, inspect_payload):
    import runpy
    native = runpy.run_path(str(root / '.github/ci/native-oci.py'))
    collector = runpy.run_path(str(root / 'scripts/collect-native-runner-sources.py'))
    index = collector['delivery_index'](root / 'licensing/native')
    raw = collector['serialized'](index)
    binding = identity(bundle, manifest, raw)
    check_chart(bundle, manifest, root)
    names = set(native['TARGETS'])
    results = {}
    producers = []
    engines = read_json(root / 'licensing/native/observed-images.json')['engines']
    modules = read_json(root / 'licensing/go-modules.json')['modules']
    notices = dict(goModules=len(modules), moduleLegalFiles=sum(len(x['legalFiles']) for x in modules),
                   goRuntimeLegalFiles=len(index['goRuntimeNotices']))
    for arch in native['ARCHES']:
        folder = bundle / 'native' / arch
        producer = read_json(folder / 'producer.json')
        require(producer['candidateSHA'] == manifest['source_sha'] and producer['candidateTree'] == manifest['source_tree']
                and producer['controlPlaneSHA'] == manifest['control_plane_sha'] and producer['platform'] == 'linux/' + arch
                and set(producer['indexes']) == set(producer['inventories']) == names, 'Native producer mismatch')
        producers.append({k: producer[k] for k in ('scopeSHA256', 'producerRunID', 'producerAttempt')})
        cli = set()
        for name in sorted(names):
            key = arch + '/' + name
            digest = manifest['digests'][name]
            layout = bundle / name
            config, entries = native['inspect'](layout, arch, version=manifest['version'], joined=True, expected=digest, revision=manifest['source_sha'])
            original = producer['indexes'][name]
            require(re.fullmatch('sha256:[a-f0-9]{64}', original), 'Invalid producer index')
            path = layout / 'blobs/sha256' / original[7:]
            require(digest_file(path) == original[7:] and sorted(read_json(path)['manifests'], key=lambda x:x['digest']) ==
                    sorted(entries, key=lambda x:x['digest']), 'Native descriptors changed during assembly')
            installed = check_inventory(folder, name, arch, producer, config, manifest, notices, index, cli, engines, root)
            results[key] = dict(config=config, inventorySHA256=producer['inventories'][name],
                                nativeIndex=original, installedPackages=installed)
        require(len(cli) == 1 and HEX.fullmatch(next(iter(cli))), 'Native runner CLIs differ')
    require(producers[0] == producers[1], 'Mixed native producer attempts')
    payload = dict(indexSHA256=sha(raw), files=len(index['files']), bytes=sum(r['bytes'] for r in index['files']))
    if inspect_payload:
        require(check_payload(bundle_file(bundle, manifest['source_archive']), raw, index) == payload,
                'Incomplete native source archive')
    return dict(schema=2, binding=binding, payload=payload, images=results, producer=producers[0])


def native_record(bundle, manifest, root, create):
    record = native_evidence(bundle, manifest, root, inspect_payload=create)
    path = bundle / RECEIPT
    if create:
        with path.open('x') as stream:
            json.dump(record, stream, sort_keys=True, indent=2)
    else:
        require(read_json(path) == record, 'Native inventory or source record changed')
    metadata = dict(file=RECEIPT, sha256=digest_file(path), source_index_sha256=record['payload']['indexSHA256'])
    if not create:
        require(manifest.get('upstream_sources') == metadata, 'Native receipt mismatch')
    return metadata


def verify(bundle, root=ROOT):
    manifest = read_json(bundle / 'manifest.json')
    if native_profile(manifest['version']):
        return native_record(bundle, manifest, root, True)
    output = bundle / RECEIPT
    require(not output.exists() and not output.is_symlink(), 'Refusing an existing artifact verification receipt')
    raw, index = load_index(root)
    manifest = read_json(bundle / 'manifest.json')
    binding = identity(bundle, manifest, raw)
    payload = check_payload(bundle_file(bundle, manifest['source_archive']), raw, index)
    check_chart(bundle, manifest, root)
    # This reuses the normal local loader; it validates OCI bytes and pulls only
    # from its own loopback registry. No product registry/authentication is used.
    env = dict(os.environ, BUNDLE=str(bundle), VERSION=manifest['version'])
    subprocess.run(['bash', str(root / '.github/ci/release-bundle.sh'), 'load-local'],
                   cwd=root, env=env, check=True, stdout=subprocess.DEVNULL, timeout=600)
    results = {}
    for target in TARGETS:
        results[target] = inspect_image(bundle, target, manifest['digests'][target], manifest['version'], manifest['source_sha'],
                                       index['expectedArtifacts'][target], root)
    receipt = {'schema': 1, 'scope': 'Actual artifact/source applicability checks; not legal approval or public availability',
               'binding': binding, 'payload': payload, 'images': results}
    with output.open('x') as destination:
        destination.write(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    return {'file': RECEIPT, 'sha256': digest_file(output), 'source_index_sha256': sha(raw)}


def check_record(bundle, root=ROOT):
    manifest = read_json(bundle / 'manifest.json')
    require('version' in manifest, 'Missing or stale upstream release version')
    if native_profile(manifest['version']):
        return native_record(bundle, manifest, root, False)
    raw, index = load_index(root)
    manifest = read_json(bundle / 'manifest.json')
    entry = manifest.get('upstream_sources', {})
    require(entry.get('file') == RECEIPT and HEX.fullmatch(entry.get('sha256', '')) is not None
            and entry.get('source_index_sha256') == sha(raw), 'Missing or stale upstream source verification')
    receipt_path = bundle_file(bundle, RECEIPT)
    require(digest_file(receipt_path) == entry['sha256'], 'Artifact verification receipt was modified')
    receipt = read_json(receipt_path)
    require(receipt.get('schema') == 1 and receipt.get('binding') == identity(bundle, manifest, raw)
            and set(receipt.get('images', {})) == set(TARGETS), 'Artifact verification binding differs')
    require(receipt.get('payload') == {'indexSHA256': sha(raw), 'files': len(index['files']),
            'bytes': sum(x['bytes'] for x in index['files'])}, 'Artifact payload record differs')
    modules = read_json(root / 'licensing/go-modules.json')['modules']
    for target in TARGETS:
        expected = index['expectedArtifacts'][target]
        packages = sorted(expected['packages'], key=lambda x: x['package'])
        want = {'installedPackages': len(packages),
                'packageInventorySHA256': sha(json.dumps(packages, sort_keys=True).encode()),
                'goModules': len(modules), 'moduleLegalFiles': sum(len(x['legalFiles']) for x in modules),
                'goRuntimeLegalFiles': len(index['goRuntimeNotices'])}
        if 'engine' in expected:
            want.update(engineBinarySHA256=expected['engine']['sha256'], engineNoticeSHA256=expected['engine']['noticeSHA256'])
        require(receipt['images'][target] == want, 'Artifact inspection record differs from expected inventory')
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('verify', 'check-record'))
    parser.add_argument('--bundle', required=True, type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.bundle) if args.command == 'verify' else check_record(args.bundle)
        print(json.dumps(result, sort_keys=True))
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError, tarfile.TarError,
            subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        parser.exit(1, 'Upstream artifact verification refused: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__) + '\n')


if __name__ == '__main__':
    main()
