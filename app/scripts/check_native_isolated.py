"""Valida QtWebEngine real fora da tela. Usa checkout temporário e nenhum perfil pessoal."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    if sys.platform != "win32":
        raise SystemExit("Esta validação usa Windows.")
    repo = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix="caix-native-") as temp:
        root = Path(temp)
        folders = ("app/agents", "app/core", "app/desktop", "app/design", "app/state_maps", "vault", "ui/dist")
        for folder in folders:
            shutil.copytree(repo / folder, root / folder,
                            ignore=shutil.ignore_patterns("data", "__pycache__", ".git", ".obsidian", ".env"))
        (root / "app/scripts").mkdir()
        (root / "app/memory").mkdir()
        for file in ("app/scripts/snapshot_web_ui.py", "app/mcp_server.py",
                     "app/memory/__init__.py", "app/memory/workflow_store.py"):
            shutil.copy2(repo / file, root / file)
        (root / "config.yaml").write_text("privacy:\n  offline: true\n", encoding="utf-8")
        profile = root / "profile"
        for name in ("local", "roaming", "docs"):
            (profile / name).mkdir(parents=True)
        keys = {"SYSTEMROOT", "WINDIR", "PATH", "COMSPEC", "SYSTEMDRIVE",
                "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS"}
        env = {k: v for k, v in os.environ.items() if k.upper() in keys}
        env.update(APPDATA=str(profile / "roaming"), LOCALAPPDATA=str(profile / "local"),
                   USERPROFILE=str(profile), HOME=str(profile), USERNAME="caix-teste",
                   TMP=temp, TEMP=temp, PYTHONIOENCODING="utf-8", QT_QPA_PLATFORM="offscreen")
        args = [str(root / "app/scripts/snapshot_web_ui.py"), str(root / "shots")]
        script = (
            "import sys,runpy; "
            f"sys.path.insert(0,{str(root / 'app')!r}); "
            "from core import paths; "
            f"paths.known_folder=lambda key:{str(profile / 'docs')!r}; "
            f"sys.argv={args!r}; "
            "runpy.run_path(sys.argv[0],run_name='__main__')"
        )
        try:
            result = subprocess.run([sys.executable, "-X", "utf8", "-c", script],
                                    env=env, cwd=root, timeout=145)
        except subprocess.TimeoutExpired:
            print("Validação nativa excedeu o prazo.")
            return 1
        captures = sum(path.stat().st_size > 100 for path in (root / "shots").glob("*.png"))
        print("CAPTURAS_VÁLIDAS", captures, flush=True)
        return result.returncode or (0 if captures >= 9 else 1)


if __name__ == "__main__":
    raise SystemExit(main())
