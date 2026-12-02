"""Exporta inventário CycloneDX 1.5 dos lockfiles locais, sem instalar pacotes."""
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[2]
PIN = re.compile(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9.+!-]+)")


def inventory(root):
    components = {}
    def add(ecosystem, name, version):
        purl = f"pkg:{ecosystem}/{quote(name, safe='/')}@{quote(version, safe='')}"
        components[purl] = {"type": "library", "name": name, "version": version,
                            "bom-ref": purl, "purl": purl}

    lock = root / "app/requirements-windows-py311.lock.txt"
    for line in lock.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = PIN.fullmatch(line)
        if not match:
            raise ValueError("Lock Python contém entrada sem pin exato.")
        add("pypi", re.sub(r"[-_.]+", "-", match[1]).lower(), match[2])

    lock = root / "ui/package-lock.json"
    packages = json.loads(lock.read_text(encoding="utf-8"))["packages"]
    for path, row in packages.items():
        if not path:
            continue
        name = row.get("name") or ("/" + path).rsplit("/node_modules/", 1)[-1]
        version = row.get("version")
        if not isinstance(version, str) or not version or row.get("link"):
            raise ValueError("Lock npm contém dependência sem versão resolvida.")
        add("npm", name, version)

    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "metadata": {"lifecycles": [{"phase": "pre-build"}],
                         "component": {"type": "application", "name": "Creative AIx"}},
            "components": [components[key] for key in sorted(components)]}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python app/scripts/export_sbom.py <arquivo.json>")
    Path(sys.argv[1]).write_text(json.dumps(inventory(ROOT), indent=2) + "\n", encoding="utf-8")
