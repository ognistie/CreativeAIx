"""Exporta inventário CycloneDX 1.5 dos lockfiles locais, sem instalar pacotes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import stat
import zipfile
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'app'))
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


def package_inventory(bundle: Path) -> dict:
    """Inventário dos bytes finais, sem alegar descoberta de dependências transitivas de binários.

    O SBOM fica fora do diretório de entrada para evitar autorreferência. O empacotador o inclui
    como sbom.json no ZIP e no diretório assinado; o manifesto liga ambos por SHA-256.
    """
    bundle = Path(bundle)
    from core.release_slots import _plain, _rel
    _plain(bundle, directory=True)
    components = []
    pending = list(bundle.iterdir())
    while pending:
        path = pending.pop()
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Pacote contém redirecionamento.')
        if path.is_dir():
            pending.extend(path.iterdir())
            continue
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or path.name == 'sbom.json'
                or path.name.lower().startswith('.env')):
            raise ValueError('Arquivo privado, especial ou autorreferente no pacote.')
        rel = _rel(path.relative_to(bundle).as_posix())
        components.append({'type': 'file', 'name': rel, 'bom-ref': 'file:' + rel,
                           'hashes': [{'alg': 'SHA-256', 'content': hashlib.sha256(path.read_bytes()).hexdigest()}]})
    if not components:
        raise ValueError('Pacote vazio.')
    return {'bomFormat': 'CycloneDX', 'specVersion': '1.5', 'version': 1,
            'metadata': {'lifecycles': [{'phase': 'post-build'}],
                         'component': {'type': 'application', 'name': 'Creative AIx'},
                         'properties': [{'name': 'creative-aix:coverage', 'value': 'final-files-only'}]},
            'components': sorted(components, key=lambda item: item['name'])}


def prepare_package(bundle: Path, destination: Path, *, sequence: int, version: str,
                    data_schema: int, migrations: list, entrypoint: str, health_entrypoint: str,
                    data_contract: str, health_timeout=30) -> dict:
    """Produz pacote final pronto para assinatura externa dos bytes exatos de manifest.json.

    Não recebe nem cria chave privada. manifest.sig só pode vir do assinante aprovado.
    """
    from core.release_slots import _plain, _rel, AuthenticatedDistribution
    bundle, destination = Path(bundle), _plain(destination, directory=True)
    if destination.resolve().is_relative_to(bundle.resolve()) or bundle.resolve().is_relative_to(destination.resolve()):
        raise ValueError('Pacote final e entrada precisam de diretórios separados.')
    if (type(sequence) is not int or sequence < 1 or not re.fullmatch(r'\d+\.\d+\.\d+', version)
            or type(data_schema) is not int or not 0 <= data_schema <= 100
            or data_contract != 'signed-managed-directory-v1'
            or type(health_timeout) is not int or not 1 <= health_timeout <= 120):
        raise ValueError('Metadados do pacote inválidos.')
    bom = package_inventory(bundle)
    names = {row['name'] for row in bom['components']}
    if _rel(entrypoint) not in names or _rel(health_entrypoint) not in names:
        raise ValueError('Pontos de entrada precisam estar no pacote.')
    manifest = {'product': 'Creative AIx', 'schema': 2, 'sequence': sequence, 'version': version,
                'data_contract': data_contract, 'data_schema': data_schema, 'migrations': migrations,
                'entrypoint': entrypoint, 'health': {'entrypoint': health_entrypoint, 'timeout_seconds': health_timeout}}
    AuthenticatedDistribution._validate_migrations(manifest)
    destination.mkdir(exist_ok=False)
    sbom = destination / 'sbom.json'
    sbom.write_text(json.dumps(bom, indent=2) + '\n', encoding='utf-8')
    payload = destination / 'release.zip'
    with zipfile.ZipFile(payload, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for row in bom['components']:
            path = _plain(bundle / row['name'])
            if hashlib.sha256(path.read_bytes()).hexdigest() != row['hashes'][0]['content']:
                raise ValueError('Entrada mudou durante o empacotamento.')
            archive.write(path, row['name'])
        archive.write(sbom, 'sbom.json')
    manifest['sbom_sha256'] = hashlib.sha256(sbom.read_bytes()).hexdigest()
    manifest['sha256'] = hashlib.sha256(payload.read_bytes()).hexdigest()
    (destination / 'manifest.json').write_bytes(
        json.dumps(manifest, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--bundle', type=Path, help='Inventariar os arquivos finais em vez dos lockfiles.')
    parser.add_argument('--package-directory', type=Path, help='Preparar ZIP e manifesto para assinatura externa.')
    parser.add_argument('--sequence', type=int)
    parser.add_argument('--release-version')
    parser.add_argument('--data-schema', type=int, default=0)
    parser.add_argument('--migration-plan', type=Path)
    parser.add_argument('--entrypoint')
    parser.add_argument('--health-entrypoint')
    parser.add_argument('--data-contract', choices=('signed-managed-directory-v1',))
    args = parser.parse_args(argv)
    if args.bundle and args.output.resolve().is_relative_to(args.bundle.resolve()):
        raise ValueError('Grave o SBOM fora do diretório inventariado.')
    if args.package_directory:
        if not all((args.bundle, args.sequence, args.release_version, args.entrypoint,
                    args.health_entrypoint, args.data_contract)):
            parser.error('Empacotamento exige bundle, sequência, versão, contrato e pontos de entrada.')
        migrations = json.loads(args.migration_plan.read_text(encoding='utf-8')) if args.migration_plan else []
        prepare_package(args.bundle, args.package_directory, sequence=args.sequence, version=args.release_version,
                        data_schema=args.data_schema, migrations=migrations, entrypoint=args.entrypoint,
                        health_entrypoint=args.health_entrypoint, data_contract=args.data_contract)
        result = json.loads((args.package_directory / 'sbom.json').read_text(encoding='utf-8'))
    else:
        result = package_inventory(args.bundle) if args.bundle else inventory(ROOT)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
