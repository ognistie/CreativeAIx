"""
AutomationEngine — executa um passo por vez (rotina deterministica, UI Automation, visao como ultimo recurso),
sempre atras da porta de politica e de efeitos (execute -> action_policy.authorize, action_risk).

Os handlers moram por dominio: janelas, apps, visao e pilotos aqui; arquivos, projetos e codigo em
core/automation_files.py; o navegador proprio (legado) em core/automation_web.py. Codigo dinamico nunca roda
neste processo: run_python vai para o worker isolado (core/process_runner.py).
"""

import logging
import os
import random
import re
import shutil
import subprocess
import time
from datetime import datetime

import psutil
import pyautogui
import pygetwindow as gw

# Arquivos, projetos e codigo moram em core/automation_files.py (reexportados aqui para quem ja importa daqui)
from core.automation_files import BASE, BLOCKED_CMDS, USERNAME, FileActions, expand, safe  # noqa: F401
from core.automation_web import BrowserController, WebActions  # noqa: F401

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.1

# Prefixos que os handlers usam para sinalizar falha. Antes so "❌" contava:
# "⚠️ Confiança muito baixa", "⛔ Bloqueado" e "Timeout" viravam sucesso e
# a tarefa ia para a memoria como rota que funcionou.
FAILURE_PREFIXES = ("❌", "⛔", "⚠️", "Timeout", "Erro")
# Abaixo disso o palpite de coordenada da visao e chute: melhor falhar e cair no retry.
MIN_VISION_CONFIDENCE = 0.5
NEWLINE_REFUSED = ("⛔ A área de transferência falhou e o texto tem quebra de linha: digitar tecla a tecla "
                   "mandaria Enter (num app de mensagem, isso envia). Nada foi digitado.")


def keyboard_fallback(text: str) -> str:
    """Digita tecla a tecla quando colar falhou. Quebra de linha viraria Enter fora da porta de efeitos
    (hotkey_risk): recusa em vez de digitar. '' = digitado; senao, a recusa."""
    if "\n" in text or "\r" in text:
        return NEWLINE_REFUSED
    pyautogui.write(text)
    return ""


def _brain_hints(agent: str, goal: str) -> str:
    """Playbooks, licoes e termos do Obsidian para os pilotos (so referencia; falha nunca bloqueia)."""
    try:
        from core.brain import get_brain
        return get_brain().context_for(agent, goal, compact=True)
    except Exception:
        return ""


def human_move(x, y):
    sw, sh = pyautogui.size()
    x, y = max(10, min(int(x), sw-10)), max(10, min(int(y), sh-10))
    try: pyautogui.moveTo(x, y, duration=random.uniform(0.2,0.4), tween=pyautogui.easeOutQuad)
    except: pyautogui.moveTo(sw//2, sh//2, duration=0.1)

def vscode_exe():
    """Code.exe instalado (por usuario ou para todos). O code.cmd do PATH e trocado pelo .exe ao lado:
    rodar um .cmd com argumentos passaria pelo interpretador de comandos."""
    candidates = []
    found = shutil.which("code")
    if found:
        candidates.append(os.path.join(os.path.dirname(os.path.dirname(found)), "Code.exe"))
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", ""),
                 os.environ.get("ProgramFiles(x86)", "")):
        if base:
            candidates.append(os.path.join(base, "Programs", "Microsoft VS Code", "Code.exe"))
            candidates.append(os.path.join(base, "Microsoft VS Code", "Code.exe"))
    return next((c for c in candidates if os.path.isfile(c)), None)


def is_our_browser(title):
    t = title.lower()
    return "127.0.0.1" in t or "creative aix" in t or "ai farm" in t or "localhost:5000" in t

_UNTITLED = ("sem título", "sem titulo", "untitled", "novo documento", "documento1", "new tab", "nova guia")


# Office: "Pasta1 - Excel", "Book2 - Excel", "Documento1 - Word" (nunca "Pasta1.xlsx - Excel")
_OFFICE_NEW = re.compile(r"^(?:pasta|book|documento|document)\d+(?:\s+-\s+|$)")


def _is_untitled(title: str) -> bool:
    t = (title or "").lstrip("*• ").lower()
    return any(t.startswith(u) for u in _UNTITLED) or bool(_OFFICE_NEW.match(t))


def _window_title(hwnd) -> str:
    try:
        import ctypes
        u = ctypes.windll.user32
        n = u.GetWindowTextLengthW(int(hwnd))
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(int(hwnd), buf, n + 1)
        return buf.value
    except Exception:
        return ""


def _norm_name(name: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", (name or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c)).strip()


# Nome falado -> programa (abre direto, sem digitar no menu Iniciar)
_KNOWN_EXE = {
    "bloco de notas": "notepad.exe", "notepad": "notepad.exe",
    "calculadora": "calc.exe", "calculator": "calc.exe",
    "paint": "mspaint.exe", "explorador de arquivos": "explorer.exe", "explorer": "explorer.exe",
    "excel": "excel", "microsoft excel": "excel", "word": "winword", "microsoft word": "winword",
    "powerpoint": "powerpnt", "outlook": "outlook",
    "visual studio code": "code", "vs code": "code", "vscode": "code",
    "configuracoes": "ms-settings:", "configuracoes do windows": "ms-settings:", "settings": "ms-settings:",
    "prompt de comando": "cmd.exe", "terminal": "wt.exe", "gerenciador de tarefas": "taskmgr.exe",
}


# Nome de app digitado na busca do Iniciar: caminho, argumento ("cmd /c", "-Command") ou
# simbolo de shell transformaria a busca num comando.
_UNSAFE_APP_NAME = re.compile(r"[\\/:*?\"<>|&^%;`$]|\s[-/]\w|\.(?:exe|bat|cmd|ps1|vbs|js|msi|lnk)\b", re.I)


def _is_blank_doc(title: str) -> bool:
    """Documento novo E sem alteracoes: '*Sem titulo' e texto nao salvo do usuario."""
    return _is_untitled(title) and not (title or "").lstrip().startswith("*")


def _same_doc(a: str, b: str) -> bool:
    """Mesmo documento? Ignora o '*' de nao salvo e o sufixo do app."""
    norm = lambda s: (s or "").lstrip("*• ").split(" - ")[0].strip().lower()
    return bool(norm(a)) and norm(a) == norm(b)


def _is_front(hwnd) -> bool:
    """A janela (ou uma janela dela, ex.: dialogo) esta em primeiro plano?"""
    try:
        import ctypes
        u = ctypes.windll.user32
        fg = u.GetForegroundWindow()
        if not fg:
            return False
        root = lambda h: u.GetAncestor(h, 3) or h          # GA_ROOTOWNER
        return int(fg) == int(hwnd) or root(fg) == root(int(hwnd))
    except Exception:
        return False


def _bring_to_front(hwnd) -> bool:
    """Traz a janela para frente e CONFERE. O Windows nega o foco a quem esta em segundo
    plano (ex.: conversa por voz com o usuario em outro app); por isso anexa a fila de
    entrada da janela da frente antes de pedir o foco. Devolve se ficou mesmo na frente."""
    try:
        import ctypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        h = int(hwnd)
        if not u.IsWindow(h):
            return False
        if u.IsIconic(h):
            u.ShowWindow(h, 9)                              # SW_RESTORE
        for _ in range(3):
            if _is_front(h):
                return True
            fg = u.GetForegroundWindow()
            me = k.GetCurrentThreadId()
            other = u.GetWindowThreadProcessId(fg, None) if fg else 0
            attached = bool(other and other != me and u.AttachThreadInput(me, other, True))
            try:
                u.BringWindowToTop(h)
                u.SetForegroundWindow(h)
            finally:
                if attached:
                    u.AttachThreadInput(me, other, False)
            for _ in range(8):
                if _is_front(h):
                    return True
                time.sleep(0.05)
        return _is_front(h)
    except Exception:
        return False


def _activate_hwnd(hwnd):
    """Traz para frente a janela guardada na conversa. Devolve o titulo ou None (fechou)."""
    if not hwnd:
        return None
    try:
        import ctypes
        h = int(hwnd)
        if not ctypes.windll.user32.IsWindow(h):
            return None
        _bring_to_front(h)
        time.sleep(0.15)
        return _window_title(h) or "janela"
    except Exception:
        return None


_SHELL_PROCESSES = {"cmd.exe", "powershell.exe", "pwsh.exe", "wt.exe", "windowsterminal.exe", "conhost.exe",
                    "openconsole.exe", "searchhost.exe", "searchapp.exe", "searchui.exe",
                    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "taskmgr.exe", "mmc.exe"}
_RUN_DIALOG = re.compile(r"^(?:executar|run|criar nova tarefa|create new task)$", re.I)
_SHELL_TITLE = re.compile(r'\b(cmd|powershell|terminal|command prompt)\b', re.I)


def _shell_surface(hwnd) -> bool:
    """Janela onde texto + Enter executa: terminal, Executar (Win+R), busca do Iniciar, Gerenciador de
    Tarefas. Decide pelo processo e pela classe da janela (o titulo sozinho e facil de nao bater)."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(int(hwnd)), ctypes.byref(pid))
        if psutil.Process(pid.value).name().casefold() in _SHELL_PROCESSES:
            return True
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(wintypes.HWND(int(hwnd)), cls, 64)
        if cls.value == "#32770" and _RUN_DIALOG.match(_window_title(hwnd).strip()):
            return True
    except Exception:
        return True                     # sem como conferir: nao digita
    return bool(_SHELL_TITLE.search(_window_title(hwnd)))


# Resultado de clique por visao parado pela porta de efeito; os pilotos transformam em NeedsConfirmation.
EFFECT_STOP = "⛔ [efeito] "


def names_at_point(x, y, depth: int = 3) -> list:
    """Nomes UIA do elemento na tela em (x, y) e de ate `depth` ancestrais (o texto 'Enviar' costuma
    estar no botao pai do icone clicado). Lista vazia se nada for legivel."""
    try:
        from pywinauto import Desktop
        w = Desktop(backend="uia").from_point(int(x), int(y))
    except Exception:
        return []
    names = []
    for _ in range(depth + 1):
        try:
            name = (w.element_info.name or "").strip()
            if name:
                names.append(name[:80])
            w = w.parent()
        except Exception:
            break
        if w is None:
            break
    return names


def _uia_point_state(x, y):
    try:
        from pywinauto import Desktop
        from core.browser_uia import element_state
        wrapper = Desktop(backend="uia").from_point(int(x), int(y))
        return element_state(wrapper.element_info.element)
    except Exception:
        return None


def _paste_front(hwnd, text: str) -> bool:
    """Cola o texto SO se a janela certa esta na frente (senao o Ctrl+V cairia em outro app)."""
    if not _bring_to_front(hwnd):
        return False
    if _shell_surface(hwnd):
        return False
    time.sleep(0.1)
    if not _is_front(hwnd):
        return False
    try:
        from core.clipboard import paste_text
        paste_text(text)
    except Exception:
        pyautogui.write(text)
    return True


_NO_FOCUS = ("⛔ O Windows não deixou trazer a janela '{t}' para frente. "
             "Nada foi digitado (para não escrever em outro app).")


def focus_away():
    try:
        active = gw.getActiveWindow()
        if active and is_our_browser(active.title):
            for w in gw.getAllWindows():
                if w.visible and w.title and not is_our_browser(w.title) and w.title.strip():
                    try: w.activate(); time.sleep(0.3); return True
                    except: pass
    except: pass
    return False


# ── Prontidao de janela (espera adaptativa) ───────────────────────────
def _process_matches(hwnd, exe):
    try:
        import ctypes
        from ctypes import wintypes
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        return psutil.Process(pid.value).name().casefold() == exe.casefold()
    except Exception:
        return False


def _app_windows(name):
    """Janelas visiveis do app: pelo processo quando conhecido, senao pelo titulo."""
    exe = _KNOWN_EXE.get(_norm_name(name))
    hints = _title_hints(name)
    matches = []
    for window in gw.getAllWindows():
        if not window.visible or not window.title or is_our_browser(window.title):
            continue
        identity = _process_matches(window._hWnd, exe) if exe and exe.endswith('.exe') else any(h in window.title.lower() for h in hints)
        if identity:
            matches.append(window._hWnd)
    return matches


def _resolve_app_window(name, known=()):
    """Find an app even when Windows denied foreground activation; never guess a document.
    `known`: windows that existed before opening; a single new one is what was just opened."""
    matches = _app_windows(name)
    front, _ = _fg_state()
    if front in matches:
        return front
    new = [hwnd for hwnd in matches if hwnd not in known]
    if len(new) == 1:
        return new[0]
    return matches[0] if len(matches) == 1 else None


def _opened_without_focus(name, known, started):
    """O Windows pode abrir o app sem dar o primeiro plano a ele. Sem isto a espera ia ate o fim
    (12 s) com a janela ja aberta atras. Janela nova na frente segue a espera normal de pronta."""
    first_seen = []

    def check():
        found = set(_app_windows(name))
        new = found - set(known)
        now = time.time()
        if new:
            if _fg_state()[0] in new:
                return False
            first_seen.append(now)
            return now - first_seen[0] >= OPENED_SETTLE_S
        return bool(found) and now - started >= REUSED_WINDOW_S    # abriu aba na janela que ja existia
    return check


def _title_hints(name: str) -> tuple:
    """Trechos de titulo que identificam a janela do app ('Bloco de Notas' -> 'bloco de notas',
    'notepad'; 'Microsoft Teams' -> 'microsoft teams', 'teams')."""
    n = (name or "").strip().lower()
    if not n:
        return ()
    hints = {n}
    try:
        from core.observer import APP_TITLES
        known = set(APP_TITLES.get(_norm_name(n), ()))
    except Exception:
        known = set()
    hints |= known
    last = n.split()[-1]
    if not known and len(last) > 3:
        hints.add(last)              # "Microsoft Teams" -> "teams" (app fora da tabela)
    return tuple(sorted(hints))


# As rotinas pedem "aguardar N s" depois de abrir algo. N e o TETO: a espera
# acaba assim que a janela nova esta pronta. Sem mudanca de janela, espera N.
READY_MIN_S = 0.3        # nunca menos que isso (o app ainda pinta a janela)
READY_STABLE_S = 0.4     # titulo parado por esse tempo = carregou
READY_SETTLED_S = 1.0    # app que nunca fica "ocioso" (WhatsApp, apps UWP): estavel e respondendo basta
OPENED_SETTLE_S = 0.6    # janela nova atras: tempo para o foco ainda chegar
REUSED_WINDOW_S = 3.0    # nenhuma janela nova: o app reaproveitou a que ja estava aberta


def _fg_state():
    """(hwnd, titulo) da janela em primeiro plano."""
    try:
        import ctypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return int(h or 0), buf.value
    except Exception:
        return 0, ""


def _stable_window_label(label):
    # O contador inicial do WhatsApp é apresentação. Nome da conversa e outros
    # prefixos permanecem na identidade.
    if re.fullmatch(r"\(\d+\)\s+WhatsApp", label, re.IGNORECASE):
        return label.split(")", 1)[1].strip()
    return label


def _effect_window():
    hwnd, title = _fg_state()
    return hwnd, _stable_window_label(title)


def _point_window(x, y):
    """HWND raiz sob o ponto, inclusive quando o pixel pertence a um filho."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.WindowFromPoint.argtypes = (wintypes.POINT,)
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
        user32.GetAncestor.restype = wintypes.HWND
        hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        return int(user32.GetAncestor(hwnd, 2) or 0)
    except Exception:
        return 0


def _responsive(hwnd: int) -> bool:
    """Janela visivel, de outro processo e respondendo (sem exigir 'ocioso')."""
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        if not hwnd or not u.IsWindowVisible(hwnd) or u.IsHungAppWindow(hwnd):
            return False
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value != os.getpid()
    except Exception:
        return False


def _window_ready(hwnd: int) -> bool:
    """Janela visivel, respondendo, de outro processo, e com o app ocioso para entrada."""
    try:
        import ctypes
        from ctypes import wintypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        if not hwnd or not u.IsWindowVisible(hwnd) or u.IsHungAppWindow(hwnd):
            return False
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False                       # a propria janela do Creative AIx nao conta
        hp = k.OpenProcess(0x00100000 | 0x1000, False, pid.value)   # SYNCHRONIZE | QUERY_LIMITED
        if not hp:
            return True                        # sem acesso (app elevado): nao bloqueia
        try:
            # 0 = ocioso; WAIT_FAILED (app sem fila de mensagens) tambem conta como pronto
            return u.WaitForInputIdle(hp, 0) in (0, 0xFFFFFFFF)
        finally:
            k.CloseHandle(hp)
    except Exception:
        return False


class AutomationEngine(FileActions, WebActions):
    def __init__(self, *, headless=False):
        self.executed_steps = []
        self.dry_run = False
        # Janela em primeiro plano ANTES da ultima acao (base da espera adaptativa)
        self._fg_before = None
        self._expect = None      # titulos aceitos depois de abrir um app ("obsidian", "bloco de notas")
        self.should_stop = None
        self._target_hwnd = None
        self.vision = None
        self.browser = BrowserController()
        self.workspace = {}  # Contexto compartilhado entre passos
        self.il = None
        if headless:
            return
        try:
            from core.vision import VisionEngine
            self.vision = VisionEngine()
            print("  Visao ativada")
        except Exception as e: print(f"  Visao: {e}")

        # Interaction Layer (UIA + Vision)
        self.il = None
        try:
            from core.interaction_layer import InteractionLayer
            self.il = InteractionLayer(self.vision)
            print("  UIA + InteractionLayer ativados")
        except Exception as e: print(f"  InteractionLayer: {e}")

        # Repeticao: so cliques, uma vez, no controller (RETRY_ACTIONS). O RetryEngine (core/retry_engine.py) nao
        # e usado no caminho de execucao: trocar a acao (MUTATE) poderia mudar o efeito pedido.

    def execute(self, action, params, dry_run=False):
        self.dry_run = dry_run
        ts = datetime.now().isoformat()
        start_time = time.time()
        MAP = {
            "run_python":self._run_python, "pip_install":self._pip_install,
            "excel_write":self._excel_write, "app_search":self._app_search, "app_type":self._app_type,
            "list_files":self._list_files,"move_file":self._move_file,"copy_file":self._copy_file,
            "create_folder":self._create_folder,"delete_file":self._delete_file,
            "read_file":self._read_file,"write_file":self._write_file,"find_files":self._find_files,
            "open_app":self._app_search,"close_app":self._close_app,"focus_window":self._focus_window,
            "open_in_editor":self._open_in_editor,"ext_code_task":self._ext_code_task,
            "run_command":self._run_command,"type_text":self._type_text,"hotkey":self._hotkey,
            "click":self._click,"screenshot":self._screenshot,"wait":self._wait,
            "vision_click":lambda p: self._vision_click(p, structured=True),"vision_type":self._vision_type,
            "vision_analyze":self._vision_analyze,"vision_verify":self._vision_verify,
            "web_goto":self._web_goto,"web_click":self._web_click,"web_type":self._web_type,
            "web_key":self._web_key,"web_screenshot":self._web_screenshot,"web_read":self._web_read,"web_new_tab":self._web_new_tab,
            # Novas acoes v2
            "uia_click":self._uia_click,"uia_type":self._uia_type,
            "wait_for_window":self._wait_for_window,"wait_for_element":self._wait_for_element,
            "browser_click":self._browser_click,"browser_read":self._browser_read,"browser_task":self._browser_task,
            "edit_project":self._edit_project,"revert_project":self._revert_project,
            "blank_document":self._blank_document,"app_task":self._app_task,"open_path":self._open_path,
            "create_project":self._create_project,"create_workbook":self._create_workbook,
            "create_document":self._create_document,
            "create_source_report":self._create_source_report,
            "open_url":self._open_url,
        }
        handler = MAP.get(action)
        if not handler:
            return {"success":False,"status":"rejected","verified":False,"action":action,"result":f"Acao desconhecida: {action}","timestamp":ts}
        if not isinstance(params, dict):
            return {"success":False,"status":"rejected","verified":False,"action":action,"result":"Parametros devem ser um objeto.","timestamp":ts}
        self.last_say = ""               # frase final do piloto (vira a resposta ao usuario)
        # Central invariant: simulation cannot invoke ANY handler (including reads/captures).
        if dry_run:
            rec = {"success":True,"status":"simulated","verified":False,"action":action,
                   "params":params,"result":f"[SIM] {action}","timestamp":ts,"dry_run":True}
            self.executed_steps.append(rec)
            return rec
        if callable(getattr(self, "should_stop", None)) and self.should_stop():
            return {"success":False,"status":"cancelled","verified":False,"action":action,
                    "result":"Cancelado antes da acao.","timestamp":ts}
        if action in ('run_python', 'run_command', 'pip_install'):
            return {"success":False,"status":"rejected","verified":False,"action":action,
                    "result":"Execucao arbitraria desativada. Use ferramentas declarativas.","timestamp":ts}
        if action in ("vision_click", "click"):
            # Metadado interno de um clique que já passou pela porta de efeitos.
            # O plano do agente não pode fornecê-lo.
            params = {key: value for key, value in params.items() if key not in ("_effect_checked", "_still_current", "hwnd")}
        from core.action_policy import authorize
        denied = authorize(getattr(self, 'current_agent', ''), getattr(self, 'authorized_task', ''), action, params)
        if denied:
            return {"success":False,"status":"rejected","verified":False,"action":action,"result":denied,"timestamp":ts}
        from core.action_risk import step_risk
        front = _effect_window() if action == "hotkey" else (0, "")
        # Cliques por coordenada são autorizados depois de localizar o alvo.
        risk = None if action in ("click", "vision_click", "uia_click") else step_risk(action, params, window_title=front[1])
        foreground = front if risk and action == "hotkey" else None
        label = str(params.get("description") or params.get("element") or "")
        if action == "hotkey" and risk:
            from core.action_risk import norm_keys
            label = "+".join(norm_keys(params.get("keys"))) + (f" em '{front[1][:40]}'" if front[1] else "")
        file_before = None
        if action == "delete_file" and callable(getattr(self, "confirm_effect", None)):
            from core.verification import file_identity
            path = expand(params["path"])
            file_before = file_identity(path)
            if file_before is None:
                return {"success": False, "status": "failed", "effect_started": False, "action": action,
                        "verified": False, "result": "Arquivo ausente ou sem identidade verificável.", "timestamp": ts}
        if risk:
            def effect_target():
                if file_before is not None:
                    return file_identity(path)
                return (params, _effect_window() if foreground else None)
            ask = self._authorize_ui(risk, action, label, target=effect_target)
        else:
            ask = ""
        if not ask and foreground and (not foreground[0] or _effect_window() != foreground):
            ask = "A janela alvo mudou antes da ação."
        if not ask and file_before is not None and file_identity(path) != file_before:
            ask = "O arquivo mudou antes da ação."
        if ask:
            return {"success":False,"status":"needs_confirmation","verified":False,"action":action,"result":"⛔ " + ask,
                    "timestamp":ts}
        if callable(getattr(self, "should_stop", None)) and self.should_stop():
            return {"success": False, "status": "cancelled", "verified": False,
                    "action": action, "result": "Cancelado antes da acao.", "timestamp": ts}
        if action != "wait" and not dry_run:
            self._fg_before = _fg_state()
            self._expect = None          # o app esperado vale so ate a proxima acao
        try:
            result = handler(params)
            if isinstance(result, dict):
                rec = {**result, "success": result.get("success") is True,
                       "verified": result.get("verified") is True and result.get("success") is True}
            elif isinstance(result, str) and result.startswith(EFFECT_STOP):
                rec = {"success": False, "status": "needs_confirmation", "verified": False,
                       "result": "⛔ " + result[len(EFFECT_STOP):]}
            else:
                ok = not (isinstance(result,str) and result.lstrip().startswith(FAILURE_PREFIXES))
                rec = {"success":ok,"result":result,"verified":False}
            rec.update(action=action, params=params, timestamp=ts, dry_run=False)
            rec.setdefault("status", "succeeded" if rec["success"] else "failed")
        except pyautogui.FailSafeException:
            rec = {"success":False,"action":action,"params":params,"result":"FailSafe","timestamp":ts}
        except Exception as e:
            rec = {"success":False,"action":action,"params":params,"result":f"Erro: {e}","timestamp":ts}
        rec.setdefault("status", "failed")
        rec.setdefault("verified", False)

        # Log da acao
        duration = int((time.time() - start_time) * 1000)
        try:
            from core.action_logger import log_action
            log_action("ENGINE", action, params, rec, duration_ms=duration)
        except Exception:                      # a trilha de auditoria falhou: avisa, sem derrubar a ação
            logging.getLogger("automation").warning("Registro da ação %s não gravado", action, exc_info=True)

        self.executed_steps.append(rec)
        self.workspace[f"step_{len(self.executed_steps)}"] = rec
        return rec

    # === UIA (novo v2) ===
    def _uia_click(self, p):
        app_name = p.get("app_name", "")
        element = p.get("element", "")
        if self.dry_run: return f"[SIM] UIA click: {element}"
        if not self.il or not app_name or not element:
            return "❌ UIA indisponível ou alvo incompleto"
        result = self.il.click_element(
            app_name, element, authorize=lambda name, identity: self._authorize_resolved_click(
                "uia_click", element, name, identity))
        if result.get("success"):
            return f"✅ UIA click: {element} [{result.get('method','')}]"
        if result.get("blocked"):
            return EFFECT_STOP + result["error"]
        if result.get("effect_started") is not False:
            return {"success": False, "status": "uncertain", "effect_started": True, "result": result["error"]}
        if result.get("hwnd") and self.vision:
            return self._vision_click({"description": element, "hwnd": result["hwnd"]}, structured=True)
        return {"success": False, "status": "failed", "effect_started": False, "result": result["error"]}

    def _authorize_resolved_click(self, action, description, name, identity):
        from core.action_risk import label_risk
        stop = getattr(self, "should_stop", None)
        if callable(stop) and stop():
            return "Tarefa cancelada antes do clique."
        kind = label_risk(name) or label_risk(description)
        return self._authorize_ui(kind, action, name, target=identity)

    def _uia_type(self, p):
        app_name = p.get("app_name", "")
        field = p.get("field", "")
        text = p.get("text", "")
        if self.dry_run: return f"[SIM] UIA type: {text[:30]}"
        if self.il:
            stopped = getattr(self, "should_stop", None) or (lambda: False)
            result = self.il.type_in_field(app_name, field, text, stopped=stopped)
            if result.get("success"):
                return f"✅ UIA type: '{text[:30]}' [{result.get('method','')}]"
            if result.get("effect_started") is True:
                return {"success": False, "status": "uncertain", "result": result["error"]}
            if result.get("effect_started") is False and result.get("hwnd") and not stopped():
                return self._vision_type({"description": field, "text": text}, hwnd=result["hwnd"])
            return f"❌ {field}: {result.get('error','')}"
        return "❌ InteractionLayer nao disponivel"

    def _wait_for_window(self, p):
        title = p.get("title", "")
        timeout = p.get("timeout", 15)
        if self.dry_run: return f"[SIM] Aguardar: {title}"
        from core.wait_engine import wait_for_window
        result = wait_for_window(title, timeout, should_stop=getattr(self, "should_stop", None))
        if result.get("success"):
            return f"✅ {title} apareceu ({result.get('elapsed',0)}s)"
        return f"❌ {result.get('error','Timeout')}"

    def _wait_for_element(self, p):
        app_name = p.get("app_name", "")
        element = p.get("element", "")
        timeout = p.get("timeout", 10)
        if self.dry_run: return f"[SIM] Aguardar elemento: {element}"
        from core.wait_engine import wait_for_element
        result = wait_for_element(app_name, element, timeout, should_stop=getattr(self, "should_stop", None))
        if result.get("success"):
            return f"✅ {element} visivel ({result.get('elapsed',0)}s)"
        return f"❌ {result.get('error','Timeout')}"


    def _open_url(self, p):
        import webbrowser
        from core.egress import web_url
        url = p.get('url', '')
        if web_url(url) is None:
            return '⛔ Apenas URLs HTTP/HTTPS sem credenciais sao permitidas.'
        opened = webbrowser.open_new_tab(url)
        return {'success': bool(opened), 'verified': False, 'result': 'Abertura solicitada: ' + url,
                'artifacts': {'url': url}}


    def _app_search(self, p):
        name = p.get("name","") or p.get("app_name","")
        if not name: return "❌ Nome vazio"
        # Apps conhecidos abrem pelo programa (rapido e sem depender do menu Iniciar)
        exe = _KNOWN_EXE.get(_norm_name(name)) or _KNOWN_EXE.get(_norm_name(name).removesuffix(".exe"))
        if not exe and _UNSAFE_APP_NAME.search(name):
            # a busca do Iniciar + Enter EXECUTA o que for digitado: so nome de app, nunca comando/caminho
            return f"⛔ '{name[:40]}' não parece nome de aplicativo (tem caminho, argumento ou símbolo de comando)."
        if self.dry_run: return f"[SIM] {name}"
        before = _fg_state()
        self._expect = _title_hints(name)
        if exe:
            try:
                known = _app_windows(name)
                subprocess.Popen(["cmd", "/c", "start", "", exe], creationflags=0x08000000)
                self._await_ready(before, 12.0, early=_opened_without_focus(name, known, time.time()))
                hwnd, title = _fg_state()
                if not any(hint in title.lower() for hint in self._expect):
                    hwnd = _resolve_app_window(name, known)
                    if not hwnd:
                        return f'❌ Janela do aplicativo {name} nao confirmada ou ambigua.'
                    _activate_hwnd(hwnd)
                self._target_hwnd = hwnd
                return f"✅ {name}"
            except Exception:
                pass                     # cai na busca do menu Iniciar
        pyautogui.press("win"); time.sleep(0.8)
        try:
            from core.clipboard import paste_text; paste_text(name)
        except: pyautogui.typewrite(name, interval=0.04) if name.isascii() else pyautogui.write(name)
        time.sleep(1.5); before = _fg_state(); pyautogui.press("enter")
        self._await_ready(before, 12.0)
        hwnd, title = _fg_state()
        if not any(hint in title.lower() for hint in self._expect):
            hwnd = _resolve_app_window(name)
            if not hwnd:
                return f'❌ Janela do aplicativo {name} nao confirmada.'
            _activate_hwnd(hwnd)
        self._target_hwnd = hwnd
        return f"✅ {name}"

    def _app_type(self, p):
        title, text = p.get("window_title",""), p.get("text","")
        if self.dry_run: return f"[SIM] Digitar em '{title}'"
        # Janela da conversa (handle): o titulo muda ("*Sem titulo"), o handle nao
        got = _activate_hwnd(p.get("hwnd"))
        if got:
            # Mesma janela, mas a ABA ativa pode ser outro documento do usuario
            expect = p.get("expect_title")
            if expect and not _same_doc(got, expect):
                return (f"⛔ A aba ativa mudou para '{got[:40]}' (a conversa usava '{expect[:40]}'). "
                        "Não vou escrever no documento errado.")
            if not _paste_front(p.get("hwnd"), text):
                return _NO_FOCUS.format(t=got[:40])
            return f"✅ '{got[:25]}': {text[:40]}"
        # Documento em branco garantido por blank_document: digita NELE
        doc = getattr(self, "_doc_hwnd", None)
        if p.get("require_untitled") and doc:
            got = _activate_hwnd(doc)
            if got and _is_untitled(got):
                if not _paste_front(doc, text):
                    return _NO_FOCUS.format(t=got[:40])
                self._doc_hwnd = None
                return f"✅ '{got[:25]}': {text[:40]}"
        search = title.lower()
        for _ in range(8):
            try:
                for w in gw.getAllWindows():
                    if search in w.title.lower() and w.visible and w.title and not is_our_browser(w.title):
                        if p.get("require_untitled") and not _is_blank_doc(w.title):
                            continue   # nunca digitar num documento que o usuario ja tinha aberto
                        if not _paste_front(w._hWnd, text):
                            return _NO_FOCUS.format(t=w.title[:40])
                        return f"✅ '{title[:25]}': {text[:40]}"
            except: pass
            time.sleep(0.4)
        return f"❌ Janela: '{title}'"

    def _blank_document(self, p):
        """Garante um documento NOVO e sem alteracoes NA JANELA DO APP antes de digitar.
        O Bloco de Notas do Win11 (com abas) reabre o ultimo documento; e a janela da
        frente logo apos abrir pode nem ser o app. Por isso: acha a janela pelo titulo,
        traz para frente e, se a aba ativa nao for nova, abre uma (Ctrl+N)."""
        if self.dry_run: return "[SIM] Documento em branco"
        from core.observer import _app_window
        key = p.get("app", "notepad")
        found = None
        for _ in range(12):
            found = _app_window(key)
            if found:
                break
            time.sleep(0.5)
        if not found:
            return f"❌ A janela do {key} não abriu"
        hwnd = found[0]
        if not _is_blank_doc(found[1]):
            # Ja existe uma janela DESTE app em branco? usa ela (nada de Ctrl+N a mais)
            suffix = found[1].rsplit(" - ", 1)[-1].strip().lower()
            try:
                blank = next((w for w in gw.getAllWindows()
                              if w.title.rsplit(" - ", 1)[-1].strip().lower() == suffix
                              and _is_blank_doc(w.title)), None)
            except Exception:
                blank = None
            if blank is not None:
                hwnd = blank._hWnd
        title = _activate_hwnd(hwnd) or _window_title(hwnd) or found[1]
        if not _is_blank_doc(title) and " - " not in title and key in ("excel", "word", "powerpoint"):
            # Tela inicial do Office ("Excel", sem documento): Esc fecha a tela e abre o
            # documento em branco (o Ctrl+N nessa tela nem sempre funciona)
            _activate_hwnd(hwnd)
            pyautogui.press("escape")
            for _ in range(10):
                time.sleep(0.3)
                again = _app_window(key)
                if again and _is_blank_doc(again[1]):
                    hwnd, title = again
                    break
        for attempt in range(2):
            if _is_blank_doc(title):
                break
            # O Windows pode negar o foco (outro app na frente): reativa antes de cada Ctrl+N
            _activate_hwnd(hwnd)
            time.sleep(0.3)
            pyautogui.hotkey("ctrl", "n")
            time.sleep(1.0)
            # Win11: aba nova na mesma janela; versoes antigas: janela nova
            title = _window_title(hwnd)
            if not _is_blank_doc(title):
                again = _app_window(key)
                if again and _is_blank_doc(again[1]):
                    hwnd, title = again
                    _activate_hwnd(hwnd)
        if not _is_blank_doc(title):
            return (f"⛔ Não consegui um documento em branco (ativo: '{title[:40]}'). "
                    "Não vou digitar em documento existente.")
        self._doc_hwnd = hwnd
        return f"✅ Documento em branco: {title[:40]}"

    # === FOCUS ===
    def _focus_window(self, p):
        title = p.get("title","")
        if self.dry_run: return f"[SIM] {title}"
        got = _activate_hwnd(p.get("hwnd"))
        if got and _is_front(p.get('hwnd')):
            self._target_hwnd = p['hwnd']
            return f"🎯 {got[:40]}"
        if not title:
            return '⛔ Focar exige titulo ou handle confirmado.'
        # Apps pesados (Obsidian, Teams, Spotify) levam alguns segundos para criar a janela
        try:
            limit = min(float(p.get("timeout", 8)), 20.0)
        except (TypeError, ValueError):
            limit = 8.0
        end, seen = time.time() + limit, ""
        while time.time() < end:
            try:
                for w in gw.getAllWindows():
                    if title.lower() in w.title.lower() and w.visible and w.title and not is_our_browser(w.title):
                        seen = w.title
                        if _bring_to_front(w._hWnd):
                            self._target_hwnd = w._hWnd
                            time.sleep(0.2)
                            return f"🎯 {w.title[:40]}"
            except Exception:
                pass
            stop = getattr(self, "should_stop", None)
            if stop and stop():
                break
            time.sleep(0.4)
        if seen:
            return _NO_FOCUS.format(t=seen[:40]).replace("Nada foi digitado (para não escrever em outro app).",
                                                        "A janela existe, mas ficou atrás.")
        return f"❌ A janela '{title}' não apareceu em {limit:.0f}s"

    # === VISION ===
    def _ensure_app_focus(self):
        """Fail closed: never guess an unrelated foreground window."""
        hwnd = getattr(self, '_target_hwnd', None)
        return bool(hwnd and _bring_to_front(hwnd) and _is_front(hwnd))

    def _vision_request_window(self):
        """Usa a janela à frente somente se corresponder ao único app nomeado no pedido."""
        from core.lexicon import get_lexicon
        from core.observer import APP_TITLES, _foreground
        apps = {target for _, target in get_lexicon().apps_in(getattr(self, "authorized_task", ""))}
        if len(apps) != 1:
            return None
        app = apps.pop()
        if not app.startswith("app:"):
            return None
        hints = APP_TITLES.get(app.removeprefix("app:"), ())
        front = _foreground()
        if front and any(hint in front[1].lower() for hint in hints):
            return front[0]
        return None

    def _effect_at_point(self, x, y, action: str = "vision_click", description: str = "") -> str:
        """Porta de efeito para um clique por coordenada: '' segue; texto = pergunta/recusa."""
        from core.action_risk import label_risk
        names = names_at_point(x, y)
        hits = [(label_risk(n), n) for n in names]
        kind, label = next(((k, n) for k, n in hits if k), (None, ""))
        if not kind:
            kind, label = label_risk(description), description
        if not kind:
            return ""
        def target():
            state = _uia_point_state(x, y)
            if state is None:
                return None
            return (x, y, _effect_window(), state,
                    [_stable_window_label(n) for n in names_at_point(x, y)])
        return self._authorize_ui(kind, action, label, target=target)

    def _vision_click(self, p, *, structured=False):
        desc = p.get("description","")
        if self.dry_run: return f"[SIM] {desc}"
        if not self.vision: return "⚠️ Sem visão"

        if p.get('hwnd'):
            self._target_hwnd = p['hwnd']
        elif not getattr(self, "_target_hwnd", None):
            self._target_hwnd = self._vision_request_window()
        if not self._ensure_app_focus():
            return '⛔ Janela alvo nao confirmada para visao.'

        # Tenta até 2 vezes
        for attempt in range(2):
            r = self.vision.find_element(desc)
            if r.get("error") or not r.get("found"):
                if attempt == 0:
                    time.sleep(1)  # espera e tenta de novo
                    continue
                message = f"❌ {desc}: {r.get('reason', r.get('message','não encontrado'))}"
                if structured:
                    return {"success": False, "status": "failed", "effect_started": False, "result": message}
                return message

            x, y, c = r.get("x",0), r.get("y",0), r.get("confidence",0)

            # PROTEÇÃO: se Y está na zona da taskbar (últimos 50px), rejeita
            sw, sh = pyautogui.size()
            if not (0 <= x < sw and 0 <= y <= sh - 60):
                if attempt == 0:
                    time.sleep(1); continue
                return f"⚠️ Coordenada na taskbar ({x},{y}) — elemento errado"

            local_text = r.get("method") == "ocr_local"
            if not local_text and c < MIN_VISION_CONFIDENCE:
                if attempt == 0: time.sleep(1); continue
                return f"⚠️ Confiança muito baixa: {c:.0%}"

            # O efeito vem do elemento REAL sob o ponto (UIA), nao da descricao escrita pelo modelo:
            # "botao azul no canto" podia ser o Enviar e passava sem confirmacao.
            terminal = getattr(self, "should_stop", None)
            before = _effect_window()
            if not before[0] or before[0] != getattr(self, "_target_hwnd", None) or _point_window(x, y) != before[0]:
                return EFFECT_STOP + "Janela alvo não confirmada antes do clique."
            point_before = _uia_point_state(x, y)
            ask = self._effect_at_point(x, y, description=desc)
            if ask:
                return EFFECT_STOP + ask
            human_move(x, y)
            time.sleep(0.15)
            still_current = p.get("_still_current")
            if (_effect_window() != before or _point_window(x, y) != before[0] or (callable(terminal) and terminal())
                    or (point_before is not None and _uia_point_state(x, y) != point_before)
                    or (callable(still_current) and not still_current())):
                return EFFECT_STOP + "A janela mudou ou a execução foi cancelada."
            pyautogui.click()
            time.sleep(0.4)
            return f"👁️ ({x},{y}) [OCR local]" if local_text else f"👁️ ({x},{y}) [{c:.0%}]"

        return f"❌ Falhou após 2 tentativas: {desc}"

    # === NAVEGADOR DO USUARIO (UIA) ===
    def _browser_click(self, p):
        """Clica num link da pagina aberta: UIA (texto/URL reais) -> visao conferida."""
        desc = p.get("description", "") or p.get("target", "")
        if self.dry_run: return f"[SIM] Clicar no navegador: {desc}"
        if not desc: return "❌ Descrição do link vazia"
        try:
            from core import browser_uia
        except ImportError:
            return "❌ UIA do navegador indisponível"
        r = browser_uia.click(desc, authorize=lambda name, identity: self._authorize_resolved_click(
            "browser_click", desc, name, identity))
        if r.get("ok"):
            result = f"✅ Link '{r.get('name','')[:60]}' → {r.get('url','')[:90]} [UIA {r.get('method','')}]"
            return {"success": True, "verified": r.get("destination_verified") is True, "result": result}
        if r.get("blocked"):
            return EFFECT_STOP + r["error"]
        if r.get("effect_started") is not False:
            return {"success": False, "status": "uncertain", "effect_started": True, "result": r["error"]}
        # Visao como ultimo recurso, mas CONFERIDA: sem mudanca de pagina = falha
        win = browser_uia.browser_window() if r.get("hwnd") else None
        if win is None or win.handle != r["hwnd"]:
            return {"success": False, "status": "failed", "effect_started": False, "result": r["error"]}
        before = browser_uia._signature(win) if win else None
        vdesc = desc if "navegador" in desc else desc + " (dentro da pagina do navegador)"
        res = self._vision_click({"description": vdesc, "hwnd": win.handle,
                                  "_still_current": lambda: browser_uia._signature(win) == before},
                                 structured=True)
        if isinstance(res, dict):
            return res
        if res.startswith("👁️") and win is not None:
            if browser_uia.wait_change(win, before):
                return f"{res} → página mudou (visão; UIA: {r.get('error','')[:60]})"
            return {"success": False, "status": "uncertain", "effect_started": True,
                    "result": f"⚠️ Clique por visão sem mudança observada: {desc[:60]}"}
        return res

    def _browser_task(self, p):
        """Objetivo livre em qualquer site: o piloto le a pagina, age e confere, turno a turno."""
        goal = p.get("goal") or p.get("task", "")
        if self.dry_run: return f"[SIM] Piloto do navegador: {goal}"
        if not goal: return "❌ Objetivo vazio"
        try:
            from core.browser_pilot import BrowserPilot, format_result
        except Exception as e:
            return f"⚠️ Piloto do navegador indisponível: {e}"
        hints = _brain_hints("WEB", goal)
        pilot = BrowserPilot(vision_click=self._vision_click,
                             should_stop=getattr(self, "should_stop", None),
                             on_progress=getattr(self, "on_progress", None),
                             authorize_ui=self._authorize_ui,
                             request=getattr(self, "authorized_task", "") or "")
        r = pilot.run(goal, p.get("start_url", ""), hints, resume=p.get("resume"))
        self.last_say = r.get("say", "")
        if r["status"] in ("needs_confirmation", "uncertain"):
            return {"success": False, "status": r["status"],
                    "result": r["result"] if r["status"] == "uncertain" else format_result(r)}
        return format_result(r)

    def effects_done_in(self, scope) -> list:
        """Efeitos confirmados e feitos na tarefa `scope` (vazio se a tarefa e outra)."""
        if scope is None or getattr(self, "_effects_scope", object()) != scope:
            return []
        return list(getattr(self, "_effects_done", []))

    def _authorize_ui(self, kind, action, label="", *, target=None):
        """Porta de efeito para passos e pilotos. '' segue; texto = pergunta de confirmacao."""
        if not kind:
            return ""
        from core.action_risk import authorize_once, requested, _record
        # Efeitos ja feitos NESTA tarefa (o controller troca effect_scope a cada tarefa)
        scope = getattr(self, "effect_scope", None) or getattr(self, "authorized_task", "")
        if getattr(self, "_effects_scope", object()) != scope:
            self._effects_scope, self._effects_done = scope, []
        confirm_effect = getattr(self, "confirm_effect", None)
        from core.action_risk import mode
        policy = mode()
        task = getattr(self, "authorized_task", "") or ""
        task_id = getattr(self, "effect_scope", "")
        session_id = getattr(self, "effect_session", "")
        agent = getattr(self, "current_agent", "")
        if not callable(confirm_effect) and policy == "enforce":
            return authorize_once(kind, self._effects_done, task=task,
                                  agent=getattr(self, "current_agent", ""), action=action, label=label,
                                  current=policy, accept_inline=False)
        expires = time.monotonic() + 180
        def binding():
            import json
            resource = target() if target else None
            if target and resource is None:
                raise ValueError("Alvo indisponível")
            return json.dumps([scope, getattr(self, "effect_scope", ""), getattr(self, "effect_session", ""),
                               getattr(self, "current_agent", ""), getattr(self, "authorized_task", ""),
                               action, kind, label, mode(),
                               resource], sort_keys=True)

        try:
            bound = binding()
        except (ValueError, TypeError, OSError):
            return "Não foi possível identificar o alvo do efeito."
        # O caminho interativo usado pelo Controller e pelos pilotos exige uma trilha
        # durável própria para CADA tentativa, inclusive quando a política está em shadow/off.
        from core.task_ledger import get_ledger
        from uuid import uuid4
        effect_id = uuid4().hex

        def persist(phase):
            journal.effect(task_id, effect_id, phase, agent=agent, action=action, kind=kind,
                           session_id=session_id, policy=f"effects-v1:{policy}")

        try:
            journal = get_ledger()
            persist("intent")
        except Exception:
            return "Registro durável indisponível. O efeito sensível foi bloqueado antes de executar."
        stop = getattr(self, "should_stop", None)
        if callable(stop) and stop():
            return "Tarefa cancelada antes do efeito."
        done = list(self._effects_done)
        ask = authorize_once(kind, done, task=task,
                             agent=getattr(self, "current_agent", ""), action=action, label=label,
                             current=policy, accept_inline=False)
        if ask and callable(confirm_effect):
            approved = confirm_effect(ask)
            stop = getattr(self, "should_stop", None)
            approved = approved and time.monotonic() < expires and not (callable(stop) and stop())
            if approved:
                try:
                    approved = binding() == bound
                except (ValueError, TypeError, OSError):
                    approved = False
            try:
                persist("approved" if approved else "declined")
            except Exception:
                return "Registro durável indisponível. O efeito sensível foi bloqueado antes de executar."
            _record({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": getattr(self, "current_agent", ""),
                     "action": action, "kind": kind, "requested": requested(kind, task),
                     "task_id": getattr(self, "effect_scope", None),
                     "decision": "approved_once" if approved else "declined"})
            if approved:
                if callable(stop) and stop():
                    return "Tarefa cancelada antes do efeito."
                if kind not in self._effects_done:
                    self._effects_done.append(kind)
                return ""
            return "Ação não autorizada. A execução foi interrompida antes desse efeito."
        if not ask:
            try:
                stop = getattr(self, "should_stop", None)
                if (callable(stop) and stop()) or binding() != bound or time.monotonic() >= expires:
                    persist("cancelled")
                    return "Tarefa cancelada ou alvo alterado antes do efeito."
                persist("approved")
            except Exception:
                return "Registro durável indisponível. O efeito sensível foi bloqueado antes de executar."
            self._effects_done = done
        return ask

    def _app_task(self, p):
        """Objetivo livre dentro de uma janela de app ja aberta (piloto de apps)."""
        goal = p.get("goal", "")
        if self.dry_run: return f"[SIM] Piloto do app: {goal}"
        if not goal: return "❌ Objetivo vazio"
        from core.app_pilot import AppPilot
        from core.browser_pilot import format_result
        hwnd, title = p.get("hwnd"), p.get("title", "")
        if not hwnd and p.get("app"):
            # App recem-aberto pela rotina: acha a janela pelo titulo esperado
            from core.observer import _app_window
            for _ in range(12):
                found = _app_window(p["app"])
                if found:
                    hwnd, title = found
                    break
                time.sleep(0.5)
            if not hwnd:
                return f"❌ Não achei a janela do {p['app']} para continuar"
        pilot = AppPilot(vision_click=self._vision_click,
                         should_stop=getattr(self, "should_stop", None),
                         on_progress=getattr(self, "on_progress", None),
                         authorize_ui=self._authorize_ui)
        r = pilot.run(goal, hwnd, title, hints=_brain_hints("DESKTOP", goal))
        self.last_say = r.get("say", "")
        if r["status"] in ("needs_confirmation", "uncertain"):
            return {"success": False, "status": r["status"],
                    "result": r["result"] if r["status"] == "uncertain" else format_result(r)}
        return format_result(r)

    def _browser_read(self, p):
        """Le titulo, URL, texto e links da pagina aberta no navegador do usuario."""
        if self.dry_run: return "[SIM] Ler página do navegador"
        expected_url = p.get("_expected_url", "")
        try:
            from core import browser_uia
            max_chars = max(1, min(12000, int(p.get("max_chars", 1500))))
            options = {"expected_url": expected_url, "view": p.get("_read_view", "document"),
                       "expected_window": p.get("_read_window")} if expected_url else {}
            r = browser_uia.read(max_chars=max_chars, **options)
        except Exception as e:
            return f"⚠️ Leitura do navegador indisponível: {e}"
        if not r.get("ok"):
            if r.get("target_changed"):
                return {"success": False, "status": "rejected", "result": r["error"]}
            return f"⚠️ {r.get('error','')}"
        if r.get("blocked"):
            return {"success": False, "status": "rejected", "result": r["blocked"]}
        if expected_url and r["url"] != expected_url:
            return {"success": False, "status": "rejected", "result": "Leitura fora da URL pedida."}
        if expected_url and not r["text"].strip():
            return {"success": False, "status": "failed", "effect_started": False,
                    "failure_reason": "web_empty", "observed_url": r["url"],
                    "observed_window": r.get("window"), "result": "Página sem texto observado."}
        marker = p.get("_expected_text")
        if expected_url and marker and " ".join(marker.split()) not in " ".join(r["text"].split()):
            return {"success": False, "status": "failed", "effect_started": False,
                    "failure_reason": "web_marker_missing", "observed_url": r["url"],
                    "observed_window": r.get("window"), "result": "Trecho pedido ausente na leitura observada."}
        links = "\n".join(f"- {l['name']}: {l['url']}" for l in r["links"][:10])
        text = f"🌐 {r['title']}\n{r['url']}\n{r['text']}" + (f"\nLinks:\n{links}" if links else "")
        if not expected_url:
            return text
        return {"success": True, "verified": True, "result": text,
                "evidence": {"verifier": "browser_uia_url_and_text", "url": r["url"]}}

    def _open_path(self, p):
        """Abre pasta/arquivo direto (sem digitar no menu Iniciar). Nunca executa programas."""
        from core.paths import resolve_path, is_network_path, OPEN_REFUSED_EXT, launch_extension, is_alternate_stream
        raw = p.get("path", "")
        if re.match(r"^ms-settings:[\w-]*$", raw.strip()):
            # Paginas das Configuracoes do Windows (esquema fixo e seguro)
            if self.dry_run: return f"[SIM] Abrir {raw}"
            os.startfile(raw.strip()); time.sleep(1.2)
            return f"⚙️ Configurações do Windows abertas ({raw.strip()})"
        from core.obsidian_vaults import URI_PATTERN
        if re.match(URI_PATTERN, raw.strip()):
            if self.dry_run: return f"[SIM] Abrir {raw}"
            os.startfile(raw.strip())
            return "📓 Cofre do Obsidian solicitado"
        if re.match(r"^https?://", raw.strip()):
            if self.dry_run: return f"[SIM] Abrir {raw}"
            import webbrowser; webbrowser.open(raw.strip()); return f"🌐 {raw.strip()}"
        path = resolve_path(raw)
        if not path: return "❌ Caminho vazio"
        if is_network_path(raw) or is_network_path(path):
            # antes de os.path.exists: so consultar o caminho ja autentica no servidor remoto
            return "⛔ Não abro caminhos de rede (\\\\servidor\\...) por aqui."
        if not os.path.exists(path): return f"❌ Caminho não existe: {path}"
        if is_alternate_stream(path): return "⛔ Caminho com fluxo alternativo (:) recusado."
        if os.path.isfile(path) and launch_extension(path) in OPEN_REFUSED_EXT:
            return f"⛔ Não abro executáveis/scripts por aqui: {os.path.basename(path)}"
        if self.dry_run: return f"[SIM] Abrir {path}"
        os.startfile(path)
        time.sleep(1)
        return f"📂 {path}"

    def _open_in_editor(self, p):
        """Abre uma pasta (ou arquivo) no VS Code passando o caminho ao editor: sem digitar no dialogo
        de abrir pasta, que gastava o limite de acoes. So pastas e arquivos que existem; nunca executaveis."""
        from core.paths import resolve_path, is_network_path, EXECUTABLE_EXT, launch_extension, is_alternate_stream
        raw = str(p.get("path", ""))
        path = resolve_path(raw)
        if not path: return "❌ Caminho vazio"
        if is_network_path(raw) or is_network_path(path):
            return "⛔ Não abro caminhos de rede (\\\\servidor\\...) por aqui."
        if not os.path.exists(path): return f"❌ Caminho não existe: {path}"
        if is_alternate_stream(path): return "⛔ Caminho com fluxo alternativo (:) recusado."
        if os.path.isfile(path) and launch_extension(path) in EXECUTABLE_EXT:
            return f"⛔ Não abro executáveis/scripts por aqui: {os.path.basename(path)}"
        exe = vscode_exe()
        if not exe: return "❌ VS Code não encontrado neste computador"
        if self.dry_run: return f"[SIM] Abrir {path} no VS Code"
        subprocess.Popen([exe, path], close_fds=True)
        time.sleep(1.5)
        return f"🧩 {os.path.basename(path.rstrip(os.sep)) or path} aberto no VS Code"

    def _ext_code_task(self, p):
        """Claude Code ou Codex trabalhando na pasta escolhida pela pessoa (core/coding_agents.py). O progresso
        vai linha a linha para a tela e o registro; Parar e o atalho matam o processo (Job Object)."""
        from core.coding_agents import run
        return run(p.get("tool", ""), p.get("prompt", ""), p.get("folder", ""),
                   on_progress=getattr(self, "on_progress", None), should_stop=getattr(self, "should_stop", None))

    def _vision_type(self, p, *, hwnd=None):
        desc, text = p.get("description",""), p.get("text","")
        if self.dry_run: return f"[SIM]"
        if not self.vision: return "⚠️ Sem visão"
        if not text: return "❌ Texto vazio"

        if hwnd is None:
            hwnd = getattr(self, "_target_hwnd", None) or self._vision_request_window()
        if not hwnd or not _bring_to_front(hwnd) or not _is_front(hwnd) or _shell_surface(hwnd):
            return '⛔ Janela alvo nao confirmada para digitacao.'

        stopped = getattr(self, "should_stop", None) or (lambda: False)
        for attempt in range(2):
            if stopped():
                return {"success": False, "status": "cancelled", "result": "Tarefa cancelada."}
            r = self.vision.find_element(desc)
            if r.get("error") or not r.get("found"):
                if attempt == 0: time.sleep(1); continue
                return f"❌ {desc}"

            x, y, c = r.get("x",0), r.get("y",0), r.get("confidence",0)

            # PROTEÇÃO taskbar
            sw, sh = pyautogui.size()
            if not (0 <= x < sw and 0 <= y <= sh - 60):
                if attempt == 0: time.sleep(1); continue
                return f"⚠️ Campo na taskbar ({x},{y})"

            if r.get("method") != "ocr_local" and c < MIN_VISION_CONFIDENCE:
                if attempt == 0: time.sleep(1); continue
                return f"⚠️ Confiança: {c:.0%}"

            if _point_window(x, y) != hwnd:
                return EFFECT_STOP + "Campo está fora da janela alvo."
            from core.uia_driver import paste_edit
            try:
                from pywinauto import Desktop
                field = Desktop(backend="uia").from_point(int(x), int(y))
                outcome = paste_edit(hwnd, field, text, stopped)
            except Exception:
                return EFFECT_STOP + "Campo de edição não pôde ser identificado."
            if outcome.get("effect_started"):
                return {"success": False, "status": "uncertain", "result": outcome["error"]}
            if not outcome["success"]:
                return EFFECT_STOP + outcome["error"]
            return f"👁️ ({x},{y}): '{text[:40]}' [{c:.0%}]"

        return f"❌ Falhou após 2 tentativas: {desc}"

    def _vision_analyze(self, p):
        if not self.vision: return "⚠️"
        r = self.vision.analyze_screen(); self.vision.restore_browser()
        return f"👁️ {r.get('screen_description','')}" if not r.get("error") else f"❌"

    def _vision_verify(self, p):
        if not self.vision: return "⚠️"
        r = self.vision.verify_state(p.get("expected","")); self.vision.restore_browser()
        return f"{'✅' if r.get('verified') else '❌'} {r.get('actual_state','')}" if not r.get("error") else "❌"


    # === CONTROL ===
    def _close_app(self, p):
        name = str(p.get('app_name') or '').strip().lower()
        if not name:
            return '⛔ Aplicativo alvo ausente.'
        window = gw.getActiveWindow()
        if not window or name not in (window.title or '').lower():
            return '⛔ A janela ativa nao corresponde ao aplicativo solicitado.'
        if not _bring_to_front(window._hWnd) or not _is_front(window._hWnd):
            return '⛔ Nao foi possivel confirmar a janela alvo.'
        pyautogui.hotkey('alt', 'f4')  # preserve native save/confirmation dialogs; never terminate processes
        return {'success': True, 'verified': False, 'result': 'Fechamento solicitado; confirme eventuais dialogos do aplicativo.'}


    def _type_text(self, p):
        text = p.get("text","")
        hwnd = p.get('hwnd') or getattr(self, '_doc_hwnd', None) or getattr(self, '_target_hwnd', None)
        if not hwnd or not _bring_to_front(hwnd) or not _is_front(hwnd):
            return '⛔ Digitar exige uma janela alvo confirmada.'
        if _shell_surface(hwnd):
            return '⛔ Execucao de comandos por digitacao desativada.'
        try:
            from core.clipboard import paste_text
            paste_text(text)
        except Exception:
            refused = keyboard_fallback(text)
            if refused:
                return refused
        return f"Digitado: {text[:60]}"

    def _hotkey(self, p):
        keys = p.get("keys",[])
        if isinstance(keys,str): keys = [k.strip() for k in keys.split("+")] if "+" in keys else [keys]
        try: pyautogui.hotkey(*keys); return f"⌨️ {'+'.join(keys)}"
        except Exception as e: return f"❌ {e}"

    def _click(self, p):
        try: x,y = int(p.get("x",0)),int(p.get("y",0))
        except: return "❌"
        sw,sh = pyautogui.size()
        if x<=0 or y<=0 or x>=sw or y>=sh: return f"❌ ({x},{y})"
        # A descricao do passo e escrita pelo modelo: o efeito vem do elemento REAL sob o ponto (UIA),
        # como no vision_click. "Ponto inicial" sobre o botao Enviar pedia nada e enviava.
        before = _effect_window()
        point_before = _uia_point_state(x, y)
        ask = self._effect_at_point(x, y, action="click", description=p.get("description", ""))
        if ask:
            return EFFECT_STOP + ask
        try:
            human_move(x,y)
            stop = getattr(self, "should_stop", None)
            if (_effect_window() != before or (callable(stop) and stop())
                    or (point_before is not None and _uia_point_state(x, y) != point_before)):
                return EFFECT_STOP + "A janela mudou ou a execução foi cancelada."
            pyautogui.click()
            return f"({x},{y})"
        except: return "❌ FailSafe"

    def _screenshot(self, p):
        """Captura a tela inteira na Area de Trabalho real do Windows (mesmo redirecionada ao OneDrive).
        O destino e fixo: nenhum caminho vem do plano. reveal=True mostra o arquivo no Explorer."""
        from core.paths import known_folder
        folder = known_folder("Desktop")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"captura_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        pyautogui.screenshot().save(path)
        ok = os.path.isfile(path)
        if ok and p.get("reveal") is True:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        return {"success": ok, "verified": ok, "result": f"Captura salva na Área de Trabalho: {os.path.basename(path)}"
                if ok else "❌ A captura não foi gravada.", "artifacts": {"files": [path] if ok else []},
                "evidence": {"verifier": "filesystem", "file": path}}

    def _await_ready(self, baseline, max_s: float, min_s: float = READY_MIN_S, early=None):
        """Espera a janela que a acao anterior trouxe para frente ficar pronta (no maximo
        max_s). Devolve (segundos, pronta?). Sem janela nova, espera o tempo todo.
        Depois de abrir um app, so conta a janela DELE (o menu Iniciar fechando devolve a
        frente para outra janela por um instante; antes isso encerrava a espera cedo)."""
        expect = getattr(self, "_expect", None)
        t0 = time.time()
        last, since = None, t0
        while True:
            el = time.time() - t0
            if el >= max_s:
                return el, False
            cur = _fg_state()
            if cur != last:
                last, since = cur, time.time()
            changed = baseline is not None and cur != baseline and cur[1].strip()
            if changed and expect:
                changed = any(h in cur[1].lower() for h in expect)
            stable = time.time() - since
            if changed and el >= min_s and (
                    (stable >= READY_STABLE_S and _window_ready(cur[0]))
                    or (stable >= READY_SETTLED_S and _responsive(cur[0]))):
                return el, True
            stop = getattr(self, "should_stop", None)
            if stop and stop():
                return el, False
            if early is not None and early():
                return el, True
            time.sleep(0.1)

    def _wait(self, p):
        try:
            s = min(float(p.get("seconds", 1)), 30.0)
        except (TypeError, ValueError):
            s = 1.0
        if self.dry_run:
            return f"[SIM] ⏳ {s}s"
        if p.get("fixed") or self._fg_before is None:
            time.sleep(s); return f"⏳ {s}s"
        took, ready = self._await_ready(self._fg_before, s)
        return f"⏳ {took:.1f}s (pronto)" if ready else f"⏳ {s}s"
