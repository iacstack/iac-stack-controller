#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Preserve selected Go module metadata and stage a verified offline file proxy."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

PROXY = 'https://proxy.golang.org'
METADATA = 'corresponding-source-module-metadata'
DEPENDENCIES = 'corresponding-source-dependencies'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def escaped(value):
    require(value.isascii() and re.fullmatch(r'[A-Za-z0-9._~+/-]+', value) and '\\' not in value and '@' not in value and
            not value.startswith('/') and all(p not in ['', '.', '..'] for p in value.split('/')),
            'Unsafe module path/version')
    return ''.join('!' + c.lower() if c.isupper() else c for c in value)


def identity(module, version):
    require(re.fullmatch(r'v[0-9A-Za-z.+-]+', version), 'Expected an exact Go module version')
    return escaped(module) + '/@v/' + escaped(version)


def no_links(path):
    require(not any(p.is_symlink() for p in [path, *path.parents]), 'Symlink in metadata path')


def check_info(data, version):
    info = json.loads(data)
    require(info['Version'] == version, 'Authentic .info version differs')
    require(set(info).issubset({'Version', 'Time', 'Origin'}), 'Unreviewed .info fields')
    origin = info.get('Origin', {})
    require(set(origin).issubset({'VCS', 'URL', 'Subdir', 'Hash', 'TagSum', 'Ref', 'RepoSum'}), 'Unreviewed origin fields')
    if origin.get('URL'):
        url = urlsplit(origin['URL'])
        require(url.scheme == 'https' and url.hostname and not url.username and not url.password and
                not url.query and not url.fragment, 'Origin must be public HTTPS without userinfo, query or fragment')
        host = url.hostname.lower().rstrip('.')
        require(host.isascii() and '%' not in host, 'Unreviewed origin host encoding')
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None:
            require(address.is_global, 'Origin IP must be globally routable')
        else:
            require('.' in host and any(c.isalpha() for c in host.rsplit('.', 1)[-1]) and
                    not any(host == suffix or host.endswith('.' + suffix)
                    for suffix in ['localhost', 'local', 'internal', 'lan', 'home', 'invalid', 'test']),
                    'Private/local origin host is forbidden')
    if origin.get('Subdir'):
        path = PurePosixPath(origin['Subdir'])
        require(not path.is_absolute() and '..' not in path.parts and '\\' not in origin['Subdir'], 'Private/unsafe origin subdirectory')


def fresh(path):
    no_links(path)
    require(not path.exists(), 'Output already exists; choose a fresh directory')
    path.mkdir(parents=True)


def locks(source):
    for name in ['go.mod', 'go.sum']:
        no_links(source / name)
    return {name: (source / name).read_bytes() for name in ['go.mod', 'go.sum']}


def sums(data):
    result = {}
    for line in data.decode().splitlines():
        module, version, value = line.split()
        require(value.startswith('h1:'), 'Unsupported Go checksum format')
        require((module, version) not in result or result[(module, version)] == value, 'Conflicting Go checksum')
        result[module, version] = value
    return result


def objects(text):
    decoder, position = json.JSONDecoder(), 0
    while position < len(text):
        if text[position].isspace():
            position += 1
            continue
        value, position = decoder.raw_decode(text, position)
        yield value


def environment(cache=None, offline=False, proxy=None):
    # Do not forward credentials, private module routing or arbitrary GOFLAGS.
    env = {k: os.environ[k] for k in ['PATH', 'HOME', 'GOCACHE'] if k in os.environ}
    cache = cache or os.environ.get('GOMODCACHE')
    if cache:
        env['GOMODCACHE'] = str(cache)
    env.update(GOTOOLCHAIN='local', GOWORK='off', GOFLAGS='', GONOPROXY='none', GOPRIVATE='',
               GONOSUMDB='', GOPROXY=proxy or ('off' if offline else PROXY),
               GOSUMDB='off' if offline or proxy else 'sum.golang.org', GIT_TERMINAL_PROMPT='0',
               GOOS='linux', GOARCH='amd64', CGO_ENABLED='0')
    return env


def go(source, env, *args):
    result = subprocess.run(['go', *args], cwd=source, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        message = result.stderr.replace(str(source), '<source>')
        for key in ['GOMODCACHE', 'GOCACHE']:
            if key in env:
                message = message.replace(env[key], '<' + key.lower() + '>')
        if env.get('GOPROXY', '').startswith('file://'):
            message = message.replace(env['GOPROXY'], 'file://<proxy>')
        raise ValueError('Go metadata/checksum verification failed: ' + message.strip())
    return result.stdout


def module_set(modules):
    result = {}
    for module in modules:
        if module.get('Main'):
            continue
        require(not module.get('Replace'), 'Replaced/local modules require a separate source review')
        key = module['Path'], module['Version']
        identity(*key)
        require(key not in result, 'Duplicate selected module')
        result[key] = module
    require(result, 'Empty selected module graph')
    return result


def verify_offline(source, proxy, expected, zip_modules):
    """Use fresh standard-Go caches; no checksum is synthesized by this script."""
    original = locks(source)
    expected_sums = sums(original['go.sum'])
    with tempfile.TemporaryDirectory(prefix='iacstack-module-metadata-') as directory:
        temporary = Path(directory)
        scratch = temporary / 'source'
        scratch.mkdir()
        for name, content in original.items():
            (scratch / name).write_bytes(content)
        env = environment(temporary / 'modules', offline=True, proxy=proxy.resolve().as_uri())
        env['GOCACHE'] = str(temporary / 'build-cache')
        require(set(zip_modules) == set(expected), 'ZIPs differ from the distributed main-module profile')
        downloaded = list(objects(go(scratch, env, 'mod', 'download', '-json',
                                    *[m + '@' + v for m, v in zip_modules])))
        require({(m['Path'], m['Version']) for m in downloaded} == set(expected), 'Incomplete ZIP checksum verification')
        for module in downloaded:
            key = module['Path'], module['Version']
            require(key in expected_sums and (key[0], key[1] + '/go.mod') in expected_sums and
                    not module.get('Error') and module.get('Sum') == expected_sums[key] and
                    module.get('GoModSum') == expected_sums[(key[0], key[1] + '/go.mod')],
                    'Go ZIP/checksum verification differs for ' + '@'.join(key))
        require(locks(scratch) == original, 'Go changed source locks during offline verification')
    require(locks(source) == original, 'Source locks changed')


def collect(source, output, cache=None, offline=False, packages=('./cmd', './cmd/iacstack')):
    original = locks(source)
    env = environment(cache, offline)
    listed = objects(go(source, env, 'list', '-buildvcs=false', '-mod=readonly', '-deps', '-json', *packages))
    selected = {}
    for package in listed:
        if not package.get('DepOnly'):
            require(package.get('Name') == 'main', 'Profile accepts distributed main packages only')
        module = package.get('Module')
        if module and not module.get('Main'):
            selected[(module['Path'], module['Version'])] = module
    graph = module_set(selected.values())
    # Exact queries obtain authentic .info/.mod, without downloading module ZIPs
    # or asking Go to select any different version.
    queried = module_set(objects(go(source, env, 'list', '-mod=readonly', '-m', '-json',
                                   *[m + '@' + v for m, v in sorted(graph)])))
    require(set(queried) == set(graph), 'Exact queries changed selected versions')
    cache_root = Path(go(source, env, 'env', 'GOMODCACHE').strip()) / 'cache/download'
    fresh(output)
    rows = []
    expected_sums = sums(original['go.sum'])
    for module, version in sorted(graph):
        base = identity(module, version)
        for kind in ['mod', 'info']:
            relative = base + '.' + kind
            original_file = cache_root / relative
            no_links(original_file)
            require(original_file.is_file(), 'Missing authentic metadata: ' + relative)
            data = original_file.read_bytes()
            if kind == 'info':
                check_info(data, version)
            destination = output / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            require(sha(original_file) == sha(destination), 'Cache metadata changed while copying')
            rows.append(dict(module=module, version=version, kind=kind, path=relative,
                             sha256=sha(destination), bytes=len(data), publicProxyURL=PROXY + '/' + relative,
                             goModH1=expected_sums.get((module, version + '/go.mod')) if kind == 'mod' else None))
    require(locks(source) == original, 'Go changed source locks during collection')
    with tempfile.TemporaryDirectory(prefix='iacstack-module-proxy-check-') as directory:
        proxy = Path(directory) / 'proxy'
        shutil.copytree(output, proxy)
        zipped = copy_zips(source, proxy, set(graph))
        verify_offline(source, proxy, graph, zipped)
    index = dict(schemaVersion=1, source={name + 'SHA256': hashlib.sha256(data).hexdigest() for name, data in original.items()},
                 modules=[dict(path=m, version=v) for m, v in sorted(graph)], files=rows,
                 profile=dict(scope='main-only', packages=list(packages), GOOS='linux', GOARCH='amd64', CGO_ENABLED='0',
                              allMVSGraphReproduction=False, vendorTestsUnchanged=True),
                 verification='Fresh offline standard Go .mod/ZIP h1 against locked go.sum for distributed mains; no synthesized metadata/checksums',
                 goVersion=go(source, env, 'version').strip())
    (output / 'index.json').write_text(json.dumps(index, indent=2, sort_keys=True) + '\n')
    return index


def copy_zips(source, output, selected):
    zipped = []
    for line in (source / DEPENDENCIES / 'SHA256SUMS').read_text().splitlines():
        checksum, relative = line.split('  ', 1)
        path = PurePosixPath(relative)
        require(not path.is_absolute() and '..' not in path.parts and path.parts[0] == DEPENDENCIES and relative.endswith('.zip'), 'Unsafe dependency path')
        module, version = str(path.relative_to(DEPENDENCIES))[:-4].rsplit('@', 1)
        require((module, version) in selected and (module, version) not in zipped, 'ZIP is outside selected graph or duplicated')
        original = source / relative
        no_links(original)
        require(sha(original) == checksum, 'Module ZIP hash mismatch')
        destination = output / (identity(module, version) + '.zip')
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, destination)
        zipped.append((module, version))
    require(set(zipped) == set(selected), 'Source ZIPs do not cover the distributed main-module profile')
    return sorted(zipped)


def stage(source, output):
    directory = source / METADATA
    no_links(directory / 'index.json')
    index = json.loads((directory / 'index.json').read_text())
    require(index['schemaVersion'] == 1, 'Unknown metadata index schema')
    require(index['profile']['scope'] == 'main-only' and index['profile']['allMVSGraphReproduction'] is False,
            'Metadata profile must explicitly describe distributed mains only')
    require(index['source'] == {n + 'SHA256': hashlib.sha256(v).hexdigest() for n, v in locks(source).items()},
            'Metadata belongs to different source locks')
    selected = {(m['path'], m['version']) for m in index['modules']}
    require(len(selected) == len(index['modules']) and selected, 'Invalid selected graph')
    expected = {identity(m, v) + '.' + kind for m, v in selected for kind in ['mod', 'info']}
    require({row['path'] for row in index['files']} == expected and len(index['files']) == len(expected), 'Invalid metadata whitelist')
    fresh(output)
    for row in index['files']:
        require(row['path'] == identity(row['module'], row['version']) + '.' + row['kind'] and row['kind'] in ['mod', 'info'],
                'Metadata path is outside its module/version whitelist')
        original = directory / row['path']
        no_links(original)
        require(sha(original) == row['sha256'] and original.stat().st_size == row['bytes'], 'Metadata hash/size mismatch')
        if row['kind'] == 'info':
            check_info(original.read_bytes(), row['version'])
        destination = output / row['path']
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, destination)
    zipped = copy_zips(source, output, selected)
    verify_offline(source, output, selected, sorted(zipped))
    return dict(selectedModules=len(selected), metadataFiles=len(expected), moduleZIPs=len(zipped),
                verification='Offline standard Go .mod/ZIP h1 verification against source go.sum',
                proxy='Use GOPROXY=file://<this-directory> GOSUMDB=off GOTOOLCHAIN=local with -mod=readonly')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['collect', 'stage-proxy'])
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--module-cache', type=Path)
    parser.add_argument('--offline', action='store_true', help='Refuse metadata network retrieval during collection')
    parser.add_argument('--packages', nargs='+', default=['./cmd', './cmd/iacstack'], help='Distributed Go main packages; main-only, not all-MVS')
    args = parser.parse_args()
    try:
        source, output = args.source.absolute(), args.output.absolute()
        no_links(source)
        source = source.resolve()
        value = collect(source, output, args.module_cache, args.offline, args.packages) if args.operation == 'collect' else stage(source, output)
        summary = dict(schemaVersion=value['schemaVersion'], goVersion=value['goVersion'],
                       selectedModules=len(value['modules']), metadataFiles=len(value['files']),
                       profile='main-only') if args.operation == 'collect' else value
        print(json.dumps(summary))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
