#!/usr/bin/env python3
"""Inventory exact embedded Go modules from engine build metadata, without relabeling."""
# SPDX-License-Identifier: AGPL-3.0-only
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import urllib.request
import zipfile


def build_modules(text):
    modules = []
    for line in text.splitlines():
        fields = line.strip().split("\t")
        if fields[0] == "dep":
            modules.append({"module": fields[1], "version": fields[2],
                            "h1": fields[3] if len(fields) > 3 else None})
        elif fields[0] == "=>":
            modules[-1]["replacement"] = {"module": fields[1], "version": fields[2],
                                           "h1": fields[3] if len(fields) > 3 else None}
    return modules


def escaped(value):
    if not re.fullmatch(r"[A-Za-z0-9._/+~-]+", value) or ".." in PurePosixPath(value).parts:
        raise ValueError("Invalid public module path/version")
    return re.sub(r"[A-Z]", lambda m: "!"+m[0].lower(), value)


def verified_zip(path, module, version, expected):
    prefix = module+"@"+version+"/"
    digest = hashlib.sha256()
    legal = []
    with zipfile.ZipFile(path) as archive:
        files = [i for i in archive.infolist() if not i.is_dir()]
        names = [i.filename for i in files]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate module ZIP paths")
        for name in sorted(names):
            if (not name.startswith(prefix) or "\n" in name or "\\" in name or
                    ".." in PurePosixPath(name).parts or name[len(prefix):].startswith("/")):
                raise ValueError("Unsafe module ZIP path")
            content = archive.read(name)
            hashed = hashlib.sha256(content).hexdigest()
            digest.update((hashed+"  "+name+"\n").encode())
            relative = name[len(prefix):]
            if re.match(r"(?i)^(licen[sc]e|copying|copyright|notice|patents|authors)", PurePosixPath(relative).name):
                legal.append({"path": relative, "sha256": hashed, "bytes": len(content)})
        observed = "h1:"+base64.b64encode(digest.digest()).decode()
        if observed != expected:
            raise ValueError("Module ZIP h1 differs from engine build metadata")
    return legal


def collect(entry, cache, fetch, notices=None):
    effective = entry.get("replacement", entry)
    module, version, expected = effective["module"], effective["version"], effective["h1"]
    result = entry | {"licenseConcluded": "NOASSERTION"}
    if module.startswith("./"):
        result.update(sourceKind="engine-source-archive", sourcePath=module[2:],
                      status="requires-exact-engine-source", legalFiles=[])
        return result
    if not expected or not expected.startswith("h1:"):
        raise ValueError("Missing checksum for public linked module")
    path = cache/escaped(module)/"@v"/(escaped(version)+".zip")
    url = "https://proxy.golang.org/"+escaped(module)+"/@v/"+escaped(version)+".zip"
    if not path.exists():
        if not fetch:
            raise FileNotFoundError("Missing cached public module: "+module+"@"+version)
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = path.with_suffix(".download")
        request = urllib.request.Request(url, headers={"User-Agent": "IaCStack-license-inventory"})
        try:
            with urllib.request.urlopen(request, timeout=90) as response, pending.open("wb") as output:
                while block := response.read(1024*1024):
                    output.write(block)
            verified_zip(pending, module, version, expected)
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
    legal = verified_zip(path, module, version, expected)
    if not legal:
        raise ValueError("No legal files identified for "+module)
    result.update(sourceKind="public-go-module", effectiveModule=module, effectiveVersion=version,
                  verifiedH1=expected, archiveSHA256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  sourceURL=url, legalFiles=legal, status="verified-public-module")
    if notices:
        with zipfile.ZipFile(path) as archive:
            for item in legal:
                target = notices/"modules"/(module+"@"+version)/item["path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(module+"@"+version+"/"+item["path"]))
    return result


def source_archive(path, expected, commit, entries, notices=None):
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Engine source identity/hash differs")
    with zipfile.ZipFile(path) as archive:
        names = [i.filename for i in archive.infolist() if not i.is_dir()]
        roots = {name.split("/")[0] for name in names}
        if (len(roots) != 1 or not next(iter(roots)) or len(names) != len(set(names)) or
                any(".." in PurePosixPath(n).parts or "\\" in n or n.startswith("/") for n in names)):
            raise ValueError("Unsafe engine source archive")
        prefix = next(iter(roots))+"/"
        # Validate every post-root path before any legal-file write. A doubled
        # slash can become an absolute path after removing the archive root.
        for name in names:
            relative = name[len(prefix):]
            if any(part in ("", ".", "..") for part in relative.split("/")):
                raise ValueError("Unsafe engine source relative path")
        legal = []
        for name in names:
            relative = name[len(prefix):]
            if re.match(r"(?i)^(licen[sc]e|copying|copyright|notice|patents|authors)", PurePosixPath(relative).name):
                content = archive.read(name)
                legal.append({"path": relative, "sha256": hashlib.sha256(content).hexdigest()})
                if notices:
                    target = notices/"engine-source"/relative
                    if not target.resolve().is_relative_to(notices.resolve()):
                        raise ValueError("Engine notice destination escapes output")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
        if not legal:
            raise ValueError("No upstream engine legal files identified")
        for entry in entries:
            if entry.get("sourceKind") == "engine-source-archive":
                module_file = prefix+entry["sourcePath"]+"/go.mod"
                declaration = archive.read(module_file).decode()
                if not re.search(r"(?m)^module\s+"+re.escape(entry["module"])+r"\s*$", declaration):
                    raise ValueError("Local engine module path differs")
                entry.update(status="verified-engine-source-path", sourceCommit=commit,
                             sourceArchiveSHA256=expected, legalFiles=legal)
    return {"commit": commit, "sha256": expected, "legalFiles": legal,
            "sourceKind": "public-engine-source-archive", "licenseConcluded": "NOASSERTION"}


def notice_bundle(directory, output, expected):
    if output.exists():
        raise FileExistsError("Refusing to overwrite a notice bundle")
    if any(p.is_symlink() for p in directory.rglob("*")):
        raise ValueError("Symlinks are not permitted in verified notices")
    files = {p.relative_to(directory).as_posix():p for p in directory.rglob("*") if p.is_file()}
    if set(files) != set(expected):
        raise ValueError("Notice file set differs from verified inventory")
    payload = bytearray(b"Generated upstream notices. Each section retains its original terms; no relicensing is asserted.\n")
    for name in sorted(files):
        body = files[name].read_bytes()
        if hashlib.sha256(body).hexdigest() != expected[name]:
            raise ValueError("Notice bytes differ from verified inventory")
        payload += ("\n\n=== UPSTREAM FILE: "+name+" SHA256 "+expected[name]+" ===\n").encode()
        payload += body
        payload += b"\n=== END UPSTREAM FILE ===\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    return {"sha256":hashlib.sha256(payload).hexdigest(), "verbatimFiles":len(files)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buildinfo", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--engine-source", type=Path)
    parser.add_argument("--engine-source-sha256")
    parser.add_argument("--engine-source-commit")
    parser.add_argument("--engine-source-url")
    parser.add_argument("--engine")
    parser.add_argument("--engine-version")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--notices-directory", type=Path)
    parser.add_argument("--source-bundle", type=Path)
    parser.add_argument("--go-license", type=Path)
    parser.add_argument("--go-patents", type=Path)
    parser.add_argument("--notice-bundle", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite an existing inventory")
    if args.source_bundle and (args.source_bundle.exists() or not args.notices_directory or not args.engine_source or not args.engine_version):
        raise SystemExit("A fresh source bundle needs engine source/version and a fresh notices directory")
    if args.source_bundle and not args.go_license:
        raise SystemExit("An engine source bundle needs its actual Go runtime LICENSE")
    if args.notice_bundle and (args.notice_bundle.exists() or not args.notices_directory):
        raise SystemExit("A fresh notice bundle needs a fresh notices directory")
    if args.notices_directory:
        args.notices_directory.mkdir(parents=True, exist_ok=False)
    entries = build_modules(args.buildinfo.read_text())
    rows, errors = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(collect, e, args.cache, args.fetch, args.notices_directory): e for e in entries}
        for index, future in enumerate(as_completed(jobs), 1):
            try:
                rows.append(future.result())
            except Exception as error:
                errors.append({"module": jobs[future]["module"], "error": str(error)})
            if index % 20 == 0:
                print(f"Checked {index}/{len(entries)} public module records", flush=True)
    engine_source = None
    if args.engine_source:
        engine_source = source_archive(args.engine_source, args.engine_source_sha256,
                                       args.engine_source_commit, rows, args.notices_directory)
        engine_source["sourceURL"] = args.engine_source_url
    unresolved = [e["module"] for e in rows if e["status"] == "requires-exact-engine-source"]
    result = {"schema": 1, "scope": "Embedded engine modules; evidence only, not legal approval",
              "buildinfoSHA256": hashlib.sha256(args.buildinfo.read_bytes()).hexdigest(),
              "modules": sorted(rows, key=lambda e: e["module"]), "errors": errors,
              "engineSource": engine_source, "unresolvedLocalModules": unresolved,
              "releaseApproval": False}
    if args.binary:
        tags = {}
        for line in args.buildinfo.read_text().splitlines():
            fields = line.strip().split("\t")
            if fields[0] == "build" and len(fields) > 1 and "=" in fields[1]:
                key, value = fields[1].split("=", 1)
                tags[key] = value
        result.update(engine=args.engine, engineVersion=args.engine_version,
                      platform=tags.get("GOOS", "unknown")+"/"+tags.get("GOARCH", "unknown"),
                      binarySHA256=hashlib.sha256(args.binary.read_bytes()).hexdigest())
    if args.go_license:
        version = re.search(r"go[0-9]+\.[0-9]+(?:\.[0-9]+)?", args.buildinfo.read_text().splitlines()[0]).group()
        result["goRuntime"] = {"version":version, "sourceURL":"https://go.dev/dl/"+version+".src.tar.gz",
            "licenseSHA256":hashlib.sha256(args.go_license.read_bytes()).hexdigest(),
            "licenseURL":"https://raw.githubusercontent.com/golang/go/"+version+"/LICENSE"}
        if args.go_patents:
            result["goRuntime"]["patentsSHA256"] = hashlib.sha256(args.go_patents.read_bytes()).hexdigest()
        if args.notices_directory:
            runtime = args.notices_directory/"go-runtime"
            runtime.mkdir()
            (runtime/"LICENSE").write_bytes(args.go_license.read_bytes())
            if args.go_patents:
                (runtime/"PATENTS").write_bytes(args.go_patents.read_bytes())
    if args.notice_bundle and not errors and not unresolved:
        expected = {}
        for entry in rows:
            if entry["sourceKind"] == "public-go-module":
                prefix = "modules/"+entry["effectiveModule"]+"@"+entry["effectiveVersion"]+"/"
                expected.update({prefix+item["path"]:item["sha256"] for item in entry["legalFiles"]})
        if engine_source:
            expected.update({"engine-source/"+item["path"]:item["sha256"] for item in engine_source["legalFiles"]})
        if args.go_license:
            expected["go-runtime/LICENSE"] = result["goRuntime"]["licenseSHA256"]
        if args.go_patents:
            expected["go-runtime/PATENTS"] = result["goRuntime"]["patentsSHA256"]
        result["noticeBundle"] = notice_bundle(args.notices_directory, args.notice_bundle, expected)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({"records": len(rows), "errors": errors}), flush=True)
    if errors or unresolved:
        raise SystemExit(1)
    if args.source_bundle:
        args.source_bundle.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(args.source_bundle, "w:gz") as archive:
            archive.add(args.output, arcname="source/inventory.json")
            archive.add(args.engine_source, arcname="source/upstream/engine-source.zip")
            archive.add(args.notices_directory, arcname="source/notices")
            archive.add(args.go_license, arcname="source/go-runtime/LICENSE")
            if args.go_patents:
                archive.add(args.go_patents, arcname="source/go-runtime/PATENTS")
            notes = ("Engine component sources, not a legal approval or an executed upstream-engine rebuild.\n"
                     "Extract upstream/engine-source.zip. It is pinned to commit "+args.engine_source_commit+".\n"
                     "Use the exact Go version in inventory.json/goRuntime and upstream build instructions in that source tree.\n"
                     "modules/ contains complete public Go module ZIPs verified against the engine's embedded h1 metadata.\n"
                     "Preserve notices/ and go-runtime/. Local Terraform replacement modules are in the engine source archive.\n"
                     "Building may require proxy metadata or test-only dependencies not embedded in the executable.\n"
                     "No offline upstream-engine build is claimed. Compiler/system-library treatment and distribution method require artifact review.\n").encode()
            info = tarfile.TarInfo("source/SOURCE_BUILD_NOTES"); info.size = len(notes)
            archive.addfile(info, io.BytesIO(notes))
            for entry in rows:
                if entry["sourceKind"] == "public-go-module":
                    module, version = entry["effectiveModule"], entry["effectiveVersion"]
                    path = args.cache/escaped(module)/"@v"/(escaped(version)+".zip")
                    archive.add(path, arcname="source/modules/"+module+"@"+version+".zip")
        print(json.dumps({"sourceBundleSHA256":hashlib.sha256(args.source_bundle.read_bytes()).hexdigest()}),flush=True)


if __name__ == "__main__":
    main()
