"""Prepare engine fixtures in the disposable tree without installing a default release."""
import os
from pathlib import Path

root = Path("tests/e2e")
if Path.cwd() != Path(os.environ["D"]) / "tree" or os.environ["GROUP"] != "clean_install":
    raise RuntimeError("Expected the disposable clean installation fixture")


def replace(path, old, new):
    f = root / path
    s = f.read_text()
    if s.count(old) != 1:
        raise RuntimeError("Ambiguous fixture call in " + path)
    f.write_text(s.replace(old, new))


# The ordinary bootstrap renders the engine aliases and immediately installs
# the controller. Keep just the aliases until the selected profile is ready.
for lab, marker in (("parity/lab.py", "    for m in yaml.safe_load_all("),
                    ("parity/benchmark.py", '    save(\n        "profile",')):
    replace(lab, '    install(cfg)\n' + marker,
            '    (D / "bootstrap.json").write_text(json.dumps(cfg))\n' + marker)
replace("variants/variant.py", 'command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout',
        '(v.D / "bootstrap.json").read_text()')
replace("platform/live.py", "    install(cfg)\n\n\ndef downstream", "    return cfg\n\n\ndef downstream")
catalog = root / "platform/composition.py"
source = catalog.read_text()
start = source.index("    install(cfg)\n\n    def available():")
finish = source.index("    return commit", start)
catalog.write_text(source[:start] + source[finish:])
