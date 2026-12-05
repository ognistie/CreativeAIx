"""Dados mutáveis da distribuição ficam na geração selecionada; checkout conserva seus caminhos."""
import os
from pathlib import Path, PurePosixPath
import re
import stat


def managed_root():
    value = os.environ.get('CREATIVE_AIX_DATA_DIR', '')
    release = os.environ.get('CREATIVE_AIX_RELEASE_ID', '')
    if not value and not release:
        return None
    if not value or not re.fullmatch('[a-f0-9]{64}', release):
        raise ValueError('Distribuição sem identidade e geração de dados válidas.')
    if value.replace('/', '\\').startswith('\\\\'):
        raise ValueError('Geração de dados deve ser local.')
    root = Path(value)
    if not root.is_absolute():
        raise ValueError('Geração de dados deve ter caminho absoluto.')
    for parent in (*reversed(root.parents), root):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Geração de dados redirecionada.')
    if not root.is_dir():
        raise ValueError('Geração de dados ausente.')
    return root


def state_path(relative, legacy):
    root = managed_root()
    if root is None:
        return Path(legacy)
    relative = relative.replace('\\', '/')
    parts = PurePosixPath(relative).parts
    if not parts or PurePosixPath(relative).is_absolute() or any(p in ('.', '..') or ':' in p for p in parts):
        raise ValueError('Caminho interno de estado inválido.')
    target = root.joinpath(*parts)
    parent = root
    for part in parts:
        parent = parent / part
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Estado interno redirecionado.')
    return target


def configure_managed_environment():
    root = managed_root()
    if root is None:
        return False
    for name, relative in (('APPDATA', 'profile/roaming'), ('LOCALAPPDATA', 'profile/local'),
                           ('USERPROFILE', 'profile/home'), ('HOME', 'profile/home')):
        folder = state_path(relative, root)
        folder.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(folder)
    os.environ['CREATIVE_AIX_LEARNED_PLANS'] = str(state_path('memory/learned_plans.json', root))
    os.environ['CREATIVE_AIX_ACTION_LOG'] = str(state_path('logs/actions.jsonl', root))
    work = state_path('work', root)
    work.mkdir(exist_ok=True)
    os.chdir(work)
    return True
