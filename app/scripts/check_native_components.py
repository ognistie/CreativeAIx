"""Sondagens Windows com janela oculta, imagem sintética e áudio gravado em arquivo."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from queue import Queue
import json
import os
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def probe_uia():
    import win32con
    import win32gui
    from pywinauto import Desktop
    from core.browser_uia import element_state

    handles = Queue()
    def fixture():
        parent = None
        try:
            parent = win32gui.CreateWindowEx(win32con.WS_EX_NOACTIVATE, "STATIC", "CAIX Fixture",
                                            win32con.WS_POPUP, 0, 0, 200, 100, 0, 0, 0, None)
            child = win32gui.CreateWindowEx(0, "EDIT", "antes", win32con.WS_CHILD | win32con.WS_VISIBLE,
                                            0, 0, 100, 30, parent, 0, 0, None)
            handles.put((parent, child))
            win32gui.PumpMessages()
        except Exception as error:
            handles.put(error)
        finally:
            if parent and win32gui.IsWindow(parent):
                win32gui.DestroyWindow(parent)

    thread = Thread(target=fixture, daemon=True)
    thread.start()
    result = handles.get(timeout=5)
    if isinstance(result, Exception):
        raise result
    parent, child = result
    try:
        raw = Desktop(backend="uia").window(handle=child).element_info.element
        before = element_state(raw)
        win32gui.SendMessage(child, win32con.WM_SETTEXT, 0, "depois")
        after = element_state(raw)
        assert before and after and before[:3] == after[:3]
        assert (before[3], after[3]) == ("antes", "depois")
        return "identidade UIA preservada e valor conferido"
    finally:
        win32gui.PostThreadMessage(thread.native_id, win32con.WM_QUIT, 0, 0)
        thread.join(timeout=3)


def probe_voice():
    import win32com.client
    from core.voice.tts import clean_for_speech

    with TemporaryDirectory(prefix="caix-sapi-") as directory:
        path = str(Path(directory) / "fixture.wav")
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        target = win32com.client.Dispatch("SAPI.SpFileStream")
        target.Open(path, 3, False)
        try:
            voice.AudioOutputStream = target
            voice.Speak(clean_for_speech("Teste local de síntese."))
        finally:
            target.Close()
        with wave.open(path, "rb") as wav:
            assert wav.getnframes() > 1000 and wav.getframerate() > 8000
            return f"{wav.getnframes()} amostras a {wav.getframerate()} Hz"


def probe_ocr():
    from PIL import Image, ImageDraw, ImageFont
    from core.ocr_local import read_image_text

    font_file = Path(os.environ["SystemRoot"]) / "Fonts" / "arial.ttf"
    font = ImageFont.truetype(str(font_file), 56)
    image = Image.new("RGB", (620, 180), "white")
    ImageDraw.Draw(image).text((30, 35), "CREATIVE TEST", fill="black", font=font)
    words = [word for line in read_image_text(image) for word in line["words"]]
    assert "CREATIVE TEST" in " ".join(word["text"].upper() for word in words)
    assert all(0 <= word["bbox"][0] < word["bbox"][2] <= image.width for word in words)
    return "texto e limites detectados na imagem sintética"


def main():
    if sys.platform != "win32":
        raise SystemExit("Execute em Windows.")
    result = {}
    for name, run in (("uia", probe_uia), ("sapi", probe_voice), ("ocr", probe_ocr)):
        try:
            result[name] = {"ok": True, "evidence": run()}
        except Exception as error:
            result[name] = {"ok": False, "error": type(error).__name__, "detail": str(error)[:180]}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if all(row["ok"] for row in result.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
