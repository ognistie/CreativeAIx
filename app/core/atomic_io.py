"""Bounded recovery for Windows sharing violations; old data stays intact on failure."""
import logging
import os
import shutil
import stat
import time
from pathlib import Path


def replace_file(source, destination, attempts=10):
    for attempt in range(attempts):
        try:
            os.replace(source, destination)
            return
        except PermissionError as error:
            if getattr(error, 'winerror', None) not in (5, 32, 33) or attempt + 1 == attempts:
                raise
            time.sleep(min(0.025 * (attempt + 1), 0.15))


def remove_tree(path, attempts=3) -> bool:
    """Apaga uma pasta temporária por inteiro. No Windows, arquivo somente leitura (objetos do git) e
    trava rápida do OneDrive/antivírus fazem rmtree(ignore_errors=True) deixar sobras em silêncio: aqui
    o atributo é tirado e a remoção tenta de novo. Sobra que persiste vai para o log; nunca levanta."""
    path = Path(path)

    def writable(func, target, _info):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass                                    # fica para a próxima tentativa / aviso final

    for attempt in range(attempts):
        if not path.exists():
            return True
        try:
            shutil.rmtree(path, onerror=writable)
        except OSError:
            pass
        if not path.exists():
            return True
        time.sleep(0.05 * (attempt + 1))
    logging.getLogger('atomic_io').warning('Pasta temporária não removida: %s', path)
    return False
