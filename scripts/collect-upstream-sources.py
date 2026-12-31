#!/usr/bin/env python3
"""Copy pinned public component sources without executing or unpacking them.

The cache is optional and content-addressed. Every use rechecks size and SHA256.
Only explicitly requested anonymous HTTPS fetches are permitted.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_FILE = 512 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024 * 1024
MAX_FILES = 2048
MAX_INDEX = 4 * 1024 * 1024
HOSTS = {'proxy.golang.org', 'codeload.github.com', 'deb.debian.org',
         'security.debian.org', 'snapshot.debian.org'}
TARGETS = {'controller', 'runner-terraform', 'runner-opentofu'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def path_parts(value):
    require(isinstance(value, str) and 0 < len(value) <= 512, 'Invalid source path')
    parts = value.split('/')
    require(not value.startswith('/') and all(re.fullmatch(r'[A-Za-z0-9_@+~.-]+', x)
            and not x.startswith('.') for x in parts), 'Unsafe source path')
    return parts


def public_url(value, *, redirect=False, origin=None, native=False):
    require(isinstance(value, str) and len(value) <= 8192
            and not any(ord(x) < 32 or ord(x) == 127 for x in value), 'Invalid public URL')
    parsed = urllib.parse.urlsplit(value)
    require(parsed.scheme == 'https' and parsed.username is None and parsed.password is None
            and parsed.port in {None, 443} and not parsed.fragment, 'Anonymous HTTPS required')
    host = (parsed.hostname or '').lower()
    cdn = (redirect and origin == 'proxy.golang.org' and host == 'storage.googleapis.com'
           and parsed.path.startswith('/proxy-golang-org-prod/'))
    python_source = native and (
        (host == 'files.pythonhosted.org' and parsed.path.startswith('/packages/'))
        or (host == 'www.python.org' and parsed.path == '/ftp/python/3.12.16/Python-3.12.16.tar.xz'))
    kubectl_go = native and value == 'https://dl.google.com/go/go1.26.12.src.tar.gz'
    require(host in HOSTS or cdn or python_source or kubectl_go, 'Public source host is not allowlisted')
    require(not parsed.query or cdn, 'Unexpected public source query')
    return value


def no_links(path):
    path = Path(path)
    require('..' not in path.parts, 'Parent traversal is not permitted')
    for item in [*reversed(path.absolute().parents), path.absolute()]:
        if item.exists() or item.is_symlink():
            require(not item.is_symlink(), 'Symlink in source/output/cache path')


def regular(path):
    no_links(path)
    info = Path(path).lstat()
    require(stat.S_ISREG(info.st_mode), 'Expected a regular source file')
    return info


def load_index(path, *, native=False):
    info = regular(path)
    require(info.st_size <= MAX_INDEX, 'Oversized source index')
    raw = Path(path).read_bytes()
    value = json.loads(raw)
    require(value.get('schema') == (2 if native else 1) and value.get('project') == 'iac-stack-controller'
            and value.get('platform') == ('linux/amd64,linux/arm64' if native else 'linux/amd64'), 'Unsupported source index')
    files = value.get('files')
    require(isinstance(files, list) and 0 < len(files) <= MAX_FILES, 'Invalid source file list')
    paths, total = set(), 0
    for row in files:
        require(isinstance(row, dict), 'Invalid source row')
        path_parts(row.get('path'))
        require(row['path'].split('/')[0] not in {'SOURCEINDEX.json', 'SHA256SUMS', 'DELIVERY.json'},
                'Reserved source metadata path')
        require(row['path'] not in paths, 'Duplicate source path')
        paths.add(row['path'])
        require(isinstance(row.get('sha256'), str)
                and re.fullmatch('[a-f0-9]{64}', row['sha256']) is not None, 'Invalid SHA256')
        require(type(row.get('bytes')) is int and 0 < row['bytes'] <= MAX_FILE, 'Invalid source size')
        public_url(row.get('url'), native=native)
        require(isinstance(row.get('targets'), list) and row['targets']
                and all(isinstance(x, str) for x in row['targets'])
                and set(row['targets']) <= (TARGETS | {'runner-ansible'} if native else TARGETS) and len(set(row['targets'])) == len(row['targets']),
                'Invalid component target scope')
        total += row['bytes']
    require(total <= MAX_TOTAL, 'Source payload exceeds total byte budget')
    require(not any('/'.join(path_parts(path)[:i]) in paths
                    for path in paths for i in range(1, len(path_parts(path)))),
            'Source path is also a parent directory')
    return value, raw


class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        origin = getattr(request, 'source_origin', urllib.parse.urlsplit(request.full_url).hostname)
        public_url(newurl, redirect=True, origin=origin)
        redirected = urllib.request.Request(newurl, headers={
            'User-Agent': 'IaCStackUpstreamSources/1', 'Accept-Encoding': 'identity'})
        redirected.source_origin = origin
        return redirected


def copy_checked(stream, destination, row, guard=lambda: None):
    digest, count, deadline = hashlib.sha256(), 0, time.monotonic() + 300
    with Path(destination).open('xb') as output:
        while True:
            guard()
            require(time.monotonic() <= deadline, 'Source transfer exceeded time budget')
            chunk = stream.read(min(1024 * 1024, row['bytes'] - count + 1))
            if not chunk:
                break
            count += len(chunk)
            require(count <= row['bytes'], 'Source exceeds indexed size')
            digest.update(chunk)
            output.write(chunk)
    require(count == row['bytes'], 'Source size differs from index')
    require(digest.hexdigest() == row['sha256'], 'Source SHA256 differs from index')


def verify_file(path, row):
    info = regular(path)
    require(info.st_size == row['bytes'], 'Cached source size differs from index')
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    require(digest.hexdigest() == row['sha256'], 'Cached source SHA256 differs from index')


def collect(index, output, cache=None, fetch=False, opener=None, *, native=False):
    value, raw = load_index(index, native=native)
    output = Path(output).absolute()
    no_links(output)
    require(not output.exists(), 'Refusing an existing source output')
    require(output.parent.is_dir(), 'Source output parent must exist')
    if cache is not None:
        cache = Path(cache).absolute()
        no_links(cache)
        require(cache.is_dir(), 'Cache directory must already exist')
        require(cache != output and not cache.is_relative_to(output)
                and not output.is_relative_to(cache), 'Cache/output overlap')
    # No environment proxy, cookies, netrc, credentials or authorization handler.
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}), PublicRedirect())
    stopped, deadline = threading.Event(), time.monotonic() + 900
    def guard():
        require(not stopped.is_set(), 'Collection stopped after an earlier source failure')
        require(time.monotonic() <= deadline, 'Collection exceeded total time budget')
    with tempfile.TemporaryDirectory(prefix='.iacstack-upstream-', dir=output.parent) as scratch:
        stage = Path(scratch)
        def transfer_one(row):
            guard()
            target = stage.joinpath(*path_parts(row['path']))
            target.parent.mkdir(parents=True, exist_ok=True)
            cached = cache / row['sha256'] if cache is not None else None
            if cached is not None and (cached.exists() or cached.is_symlink()):
                verify_file(cached, row)
                with cached.open('rb') as source:
                    copy_checked(source, target, row, guard)
                return
            require(fetch, 'Source not in verified cache; explicit --fetch is required')
            request = urllib.request.Request(public_url(row['url'], native=native), headers={
                'User-Agent': 'IaCStackUpstreamSources/1', 'Accept-Encoding': 'identity'})
            request.source_origin = urllib.parse.urlsplit(row['url']).hostname
            try:
                with opener.open(request, timeout=30) as response:
                    guard()
                    length = response.headers.get('Content-Length')
                    require(length is None or int(length) == row['bytes'], 'Unexpected HTTP source size')
                    copy_checked(response, target, row, guard)
            except (urllib.error.URLError, OSError) as error:
                # Do not log an expiring public CDN query or a local cache path.
                raise ValueError('Public source transfer failed for ' + row['path']) from error
        def transfer(row):
            try:
                return transfer_one(row)
            except BaseException:
                stopped.set()
                raise
        with ThreadPoolExecutor(max_workers=2) as workers:
            list(workers.map(transfer, value['files']))
        (stage / 'SOURCEINDEX.json').write_bytes(raw)
        rows = sorted(value['files'], key=lambda x: x['path'])
        (stage / 'SHA256SUMS').write_text(''.join(x['sha256'] + '  ' + x['path'] + '\n' for x in rows))
        (stage / 'DELIVERY.json').write_text(json.dumps({
            'schema': 1, 'platform': value['platform'], 'indexSHA256': hashlib.sha256(raw).hexdigest(),
            'files': len(rows), 'bytes': sum(x['bytes'] for x in rows),
            'scope': 'Verified copies only; not artifact applicability, public availability or release approval',
        }, sort_keys=True, indent=2) + '\n')
        # Reserve a fresh destination atomically; do not replace any preexisting path.
        output.mkdir(mode=0o700)
        identity = output.stat()
        try:
            for child in stage.iterdir():
                require(not (output / child.name).exists(), 'Source output collision')
                child.rename(output / child.name)
        except BaseException:
            current = output.lstat()
            if current.st_dev == identity.st_dev and current.st_ino == identity.st_ino:
                shutil.rmtree(output)
            raise
    return {'status': 'verified-source-copies', 'files': len(value['files']),
            'bytes': sum(x['bytes'] for x in value['files']),
            'indexSHA256': hashlib.sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='Fresh output; archives remain opaque')
    parser.add_argument('--cache', type=Path, help='Existing read-only CAS: filenames are SHA256 values')
    parser.add_argument('--fetch', action='store_true', help='Allow anonymous public HTTPS on cache misses')
    args = parser.parse_args()
    try:
        print(json.dumps(collect(args.index, args.output, args.cache, args.fetch), sort_keys=True))
    except OSError:
        parser.exit(1, 'Upstream source collection refused: local source/output I/O failed\n')
    except (ValueError, json.JSONDecodeError) as error:
        parser.exit(1, 'Upstream source collection refused: ' + str(error) + '\n')


if __name__ == '__main__':
    main()
