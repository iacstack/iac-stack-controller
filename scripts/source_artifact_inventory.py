"""Read Debian control fields and selected files from a Docker-flattened export.

This handles a plain exported root filesystem, never OCI layers/whiteouts and
never filesystem extraction. It cannot execute the selected image or archives.
"""
# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import PurePosixPath
import posixpath
import re
import tarfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controls(text):
    """Deb822 headers include an empty `Field:`; continuations belong to that field."""
    fields, key = {}, None
    for line in text.splitlines():
        require('\x00' not in line, 'NUL in package metadata')
        if not line:
            if fields:
                yield fields
            fields, key = {}, None
        elif line.startswith((' ', '\t')):
            require(key is not None, 'Orphan control continuation')
            fields[key] += '\n' + line[1:]
        else:
            require(':' in line, 'Malformed control header')
            key, value = line.split(':', 1)
            require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9-]*', key) is not None,
                    'Invalid control field name')
            key = key.lower()
            require(key not in fields, 'Duplicate control field')
            fields[key] = value.lstrip(' \t')
    if fields:
        yield fields


def source_pairs(value):
    result = []
    for part in value.split(',') if value else []:
        match = re.fullmatch(r'\s*([a-z0-9][a-z0-9+.-]*)\s*\(=\s*([0-9][A-Za-z0-9.+:~_-]*)\)\s*', part)
        require(match is not None, 'Invalid Built-Using source identity')
        pair = {'sourcePackage': match[1], 'sourceVersion': match[2]}
        require(pair not in result, 'Duplicate Built-Using source identity')
        result.append(pair)
    return sorted(result, key=lambda x: (x['sourcePackage'], x['sourceVersion']))


def control_path(name):
    # Distroless also retains status.d/<package>.md5sums; those are not Deb822.
    return (name == 'var/lib/dpkg/status' or
            name.startswith('var/lib/dpkg/status.d/') and not name.endswith('.md5sums'))


def package_rows(text, notice, *, allow_missing_status=False, arch="amd64"):
    rows = []
    for fields in controls(text):
        require('status' in fields or allow_missing_status, 'Missing installed package status')
        if fields.get('status', 'install ok installed') != 'install ok installed':
            continue
        package, version = fields.get('package', ''), fields.get('version', '')
        require(re.fullmatch('[a-z0-9][a-z0-9+.-]*', package) is not None, 'Invalid package name')
        require(re.fullmatch('[0-9][A-Za-z0-9.+:~_-]*', version) is not None, 'Invalid package version')
        architecture = fields.get('architecture')
        require(arch in {'amd64', 'arm64'} and architecture in {'all', arch}, 'Unexpected package architecture')
        source = re.fullmatch(r'([a-z0-9][a-z0-9+.-]*)(?:\s+\(([0-9][A-Za-z0-9.+:~_-]*)\))?',
                              fields.get('source', package))
        require(source is not None, 'Invalid package source identity')
        raw = notice(package)
        require(isinstance(raw, bytes), 'Missing installed package copyright')
        rows.append({'package': package, 'version': version, 'architecture': architecture,
            'sourcePackage': source[1], 'sourceVersion': source[2] or re.sub(r'\+b[0-9]+$', '', version),
            'copyrightSHA256': hashlib.sha256(raw).hexdigest(),
            'builtUsing': source_pairs(fields.get('built-using')),
            'staticBuiltUsing': source_pairs(fields.get('static-built-using'))})
    require(len({x['package'] for x in rows}) == len(rows), 'Duplicate installed package')
    return rows


class FlatExport:
    """Selected-byte reader adapted from the reviewed private `base_notices` helper."""
    def __init__(self, stream, binary_paths=()):
        self.data, self.hashes, self.links, self.types = {}, {}, {}, {}
        retained, members = 0, 0
        with tarfile.open(fileobj=stream, mode='r|') as archive:
            for member in archive:
                members += 1
                require(members <= 200000, 'Oversized rootfs member inventory')
                name = member.name.removeprefix('./').rstrip('/')
                if name in {'', '.'} and member.isdir():
                    continue
                require(name and not name.startswith('/') and '..' not in PurePosixPath(name).parts
                        and '\\' not in name and '\x00' not in name, 'Unsafe rootfs member')
                # A later entry owns its type; stale link/file maps must not survive replacement.
                self.data.pop(name, None)
                self.hashes.pop(name, None)
                self.links.pop(name, None)
                self.types[name] = 'directory' if member.isdir() else 'other'
                if member.issym() or member.islnk():
                    self.links[name] = (member.linkname, member.islnk())
                    self.types[name] = 'link'
                elif member.isfile():
                    self.types[name] = 'file'
                    selected = (name == 'var/lib/dpkg/status' or name.startswith('var/lib/dpkg/status.d/')
                        or name.startswith('usr/share/doc/') and name.endswith('/copyright')
                        or name.startswith('usr/share/licenses/iacstack/'))
                    if selected:
                        require(member.size <= 8 * 1024 * 1024, 'Oversized notice/control metadata')
                        retained += member.size
                        require(retained <= 64 * 1024 * 1024, 'Notice memory budget exceeded')
                        self.data[name] = archive.extractfile(member).read()
                    elif name in binary_paths:
                        require(member.size <= 512 * 1024 * 1024, 'Oversized engine binary')
                        digest = hashlib.sha256()
                        source = archive.extractfile(member)
                        for block in iter(lambda: source.read(1024 * 1024), b''):
                            digest.update(block)
                        self.hashes[name] = digest.hexdigest()

    def resolve(self, path, seen=()):
        require(path not in seen and len(seen) < 24, 'Rootfs link cycle')
        parts = PurePosixPath(path).parts
        for i in range(1, len(parts) + 1):
            prefix = '/'.join(parts[:i])
            if prefix in self.links:
                target, hard = self.links[prefix]
                target = target.lstrip('/') if hard or target.startswith('/') else posixpath.join(posixpath.dirname(prefix), target)
                target = posixpath.normpath(posixpath.join(target, *parts[i:]))
                require(target != '..' and not target.startswith(('../', '/')) and '\\' not in target,
                        'Rootfs link escapes image')
                return self.resolve(target, seen + (path,))
            if i < len(parts) and prefix in self.types:
                require(self.types[prefix] == 'directory', 'Non-directory rootfs prefix')
        return path

    def read(self, path):
        return self.data.get(self.resolve(path))

    def digest(self, path):
        return self.hashes.get(self.resolve(path))

    def packages(self, *, arch="amd64"):
        result = []
        for name, content in sorted(self.data.items()):
            if name.startswith('var/lib/dpkg/status.d/') and name.endswith('.md5sums'):
                require(name.removesuffix('.md5sums') in self.data, 'Orphan status.d checksum sidecar')
            if control_path(name):
                result.extend(package_rows(content.decode(),
                    lambda package: self.read('usr/share/doc/' + package + '/copyright'),
                    arch=arch, allow_missing_status=name.startswith('var/lib/dpkg/status.d/')))
        require(result and len({x['package'] for x in result}) == len(result),
                'Missing or duplicate installed package inventory')
        return sorted(result, key=lambda x: x['package'])
