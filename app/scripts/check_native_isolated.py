"""Valida QtWebEngine real fora da tela. Usa checkout temporário e nenhum perfil pessoal."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import monotonic, sleep


@contextmanager
def native_workspace(parent=None):
    directory = tempfile.TemporaryDirectory(prefix="caix-native-", dir=parent)
    try:
        yield directory.name
    finally:
        if parent is not None and Path(directory.name).resolve().parent != Path(parent).resolve():
            raise ValueError('Fixture fora do workspace indicado; limpeza recusada.')
        deadline = monotonic() + 8
        while True:
            try:
                directory.cleanup()
                break
            except PermissionError:
                # O processo auxiliar do Qt pode liberar a pasta logo após o host sair.
                if monotonic() >= deadline:
                    raise
                sleep(0.2)


def main():
    if sys.platform != "win32":
        raise SystemExit("Esta validação usa Windows.")
    repo = Path(__file__).resolve().parents[2]
    completion = '--completion' in sys.argv
    with native_workspace(repo if completion else None) as temp:
        root = Path(temp)
        folders = ("app/agents", "app/core", "app/desktop", "app/design", "vault", "ui/dist")
        for folder in folders:
            shutil.copytree(repo / folder, root / folder,
                            ignore=shutil.ignore_patterns("data", "__pycache__", ".git", ".obsidian", ".env"))
        (root / "app/scripts").mkdir()
        (root / "app/memory").mkdir()
        for file in ("app/scripts/snapshot_web_ui.py", "app/scripts/native_read_resume_probe.py", "app/scripts/native_artifact_probe.py", "app/scripts/cleanup_old_files.py", "app/mcp_server.py",
                     "app/memory/__init__.py", "app/memory/workflow_store.py"):
            shutil.copy2(repo / file, root / file)
        if completion:
            shutil.copy2(repo / 'app/scripts/native_completion_probe.py', root / 'app/scripts/native_completion_probe.py')
        (root / "config.yaml").write_text("privacy:\n  offline: true\n", encoding="utf-8")
        profile = root / "profile"
        for name in ("local", "roaming", "docs"):
            (profile / name).mkdir(parents=True)
        keys = {"SYSTEMROOT", "WINDIR", "PATH", "COMSPEC", "SYSTEMDRIVE",
                "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS"}
        env = {k: v for k, v in os.environ.items() if k.upper() in keys}
        env.update(APPDATA=str(profile / "roaming"), LOCALAPPDATA=str(profile / "local"),
                   USERPROFILE=str(profile), HOME=str(profile), USERNAME="caix-teste",
                   TMP=temp, TEMP=temp, PYTHONIOENCODING="utf-8", QT_QPA_PLATFORM="offscreen",
                   HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        args = [str(root / "app/scripts/snapshot_web_ui.py"), str(root / "shots")]
        args.extend(flag for flag in ("--read-resume", "--workbook-recovery", "--artifact-delivery", '--completion') if flag in sys.argv)
        script = (
            "import sys,runpy; "
            f"sys.path.insert(0,{str(root / 'app')!r}); "
            "from core.voice import hotkey; "
            "hotkey.GlobalHotkey.start_and_wait=lambda self,timeout=2.0:False; "
            "from core import paths; "
            f"paths.known_folder=lambda key:{str(profile / 'docs')!r}; "
            + (f"from scripts.native_completion_probe import prepare; prepare({str(root)!r}); " if completion else '') +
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
        if "--evidence" in sys.argv:
            output = Path(sys.argv[sys.argv.index("--evidence") + 1]).resolve()
            output.mkdir(parents=True, exist_ok=True)
            report = json.loads((root / "shots/result.json").read_text(encoding="utf8"))
            report["out"] = "perfil sintético descartável"
            report["shots"] = [Path(path).name for path in report["shots"]]
            for screenshot in (root / "shots").glob("*.png"):
                shutil.copy2(screenshot, output / screenshot.name)
            receipt = report.get("artifact_receipt")
            if receipt:
                pdfs = list((profile / "local/CreativeAIx/artifacts").glob("*/*/*/*.pdf"))
                if len(pdfs) != 1 or hashlib.sha256(pdfs[0].read_bytes()).hexdigest() != receipt["sha256"]:
                    raise ValueError("Artefato da fixture divergiu do recibo.")
                shutil.copy2(pdfs[0], output / "relatorio_fixture.pdf")
            (output / "native-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        return result.returncode or (0 if captures >= 9 else 1)


if __name__ == "__main__":
    raise SystemExit(main())
