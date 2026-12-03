"""Ensaio de retomada do Histórico no perfil temporário do Qt."""
import json
from pathlib import Path
from time import monotonic
from unittest.mock import patch


def start(view, root, report, finish, *, workbook=False):
    from PySide6.QtCore import QTimer
    from desktop import history_store
    from core.task_ledger import get_ledger

    key = "workbook_recovery" if workbook else "read_resume"
    marker = "document_resume_token" if workbook else "read_resume_token"
    button = "Conferir ou retomar planilha nesta conversa" if workbook else "Retomar leitura nesta conversa"

    # O runner cria o checkout e perfil temporários. A fixture não aceita pasta pessoal.
    if not root.name.startswith("caix-native-"):
        report[key] = "invalid_fixture"
        finish()
        return
    first = root / "primeiro.txt"
    second = root / "segundo.txt"
    injected = None
    publications = []
    if workbook:
        from core import document_workbook
        first.write_text("duas palavras\nmais três palavras", encoding="utf-8")
        task = f'Crie uma planilha de contagens do arquivo "{first}" com retomada'
        original_link = document_workbook.os.link

        def interrupt_after_link(source, destination):
            original_link(source, destination)
            target = Path(destination)
            if target.name == "ResumoDocumento.xlsx" and target.is_relative_to(root):
                publications.append(target)
                raise InterruptedError("Falha simulada depois da publicação")

        injected = patch.object(document_workbook.os, "link", interrupt_after_link)
        injected.start()
    else:
        second.write_text("leitura inicial", encoding="utf-8")
        task = f'Leia "{first}" e "{second}" com retomada'

    def done():
        if injected is not None:
            injected.stop()
        finish()
    page = view.page()
    deadline = monotonic() + 45

    def poll(check, ready, name):
        if monotonic() >= deadline:
            abort("timeout_" + name)
            return
        result = check()
        if result:
            ready(result)
        else:
            QTimer.singleShot(220, lambda: poll(check, ready, name))

    def begin():
        js = """(() => {
          const t = document.querySelector('textarea[aria-label="Pedido"]');
          if (!t) return false;
          Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(t, %s);
          t.dispatchEvent(new Event('input', { bubbles: true }));
          return true;
        })()""" % json.dumps(task)
        page.runJavaScript(js, 0, sent)

    def sent(found):
        if not found:
            page.runJavaScript("document.querySelector('nav button')?.click()", 0,
                               lambda _: QTimer.singleShot(400, begin) if monotonic() < deadline else abort("composer"))
            return
        QTimer.singleShot(250, lambda: page.runJavaScript(
            "document.querySelector('button[aria-label=\"Enviar pedido\"]')?.click()", 0,
            lambda _: poll(interrupted, open_history, "initial")))

    def abort(reason):
        report[key] = reason
        done()

    def interrupted():
        return next((row for row in history_store.list_all()
                     if row.get("task") == task and row.get("ended_at") and not row.get("success")
                     and row.get(marker)), None)

    def open_history(row):
        if not workbook:
            first.write_text("leitura retomada", encoding="utf-8")
        token = row[marker]
        js = """[...document.querySelectorAll('nav button')].find(
            b => b.textContent.trim().startsWith('Histórico'))?.click()"""
        page.runJavaScript(js, 0, lambda _: QTimer.singleShot(800, lambda: expand(token)))

    def expand(token):
        js = """(() => {
            const b = [...document.querySelectorAll('button[aria-expanded]')].find(
                b => b.textContent.includes('com retomada'));
            if (!b) return false;
            if (b.getAttribute('aria-expanded') === 'false') b.click();
            return true;
        })()"""
        page.runJavaScript(js, 0, lambda found: (
            QTimer.singleShot(400, lambda: click_resume(token)) if found else
            QTimer.singleShot(400, lambda: expand(token)) if monotonic() < deadline else abort("history_record")))

    def click_resume(token):
        js = """(() => {
            const b = [...document.querySelectorAll('button')].find(
                b => b.textContent.includes(%s));
            if (!b || b.disabled) return false;
            b.click();
            return true;
        })()""" % json.dumps(button)
        def clicked(found):
            if found:
                poll(lambda: completed(token), lambda _: passed(token), "resume")
            elif monotonic() < deadline:
                QTimer.singleShot(300, lambda: click_resume(token))
            else:
                abort("resume_button")
        page.runJavaScript(js, 0, clicked)

    def completed(token):
        return any(row.get(marker) == token and row.get("goal_verified") is True
                   for row in history_store.list_all())

    def passed(token):
        events = get_ledger().events(token, strict=True)
        nodes = [event["node"] for event in events if event["type"] == "graph_result"]
        if workbook:
            ok = (len(publications) == 1 and publications[0].is_file()
                  and events[-1].get("type") == "document_completed" and events[-1].get("reconciled") is True)
        else:
            ok = nodes == [2, 1]
        report[key] = "completed" if ok else "dispatch_mismatch"
        done()

    begin()
