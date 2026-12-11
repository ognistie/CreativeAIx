"""Prova Qt de formatação e integrações em dados próprios, sem inferência."""
import json
from pathlib import Path
from time import monotonic

_session = None


def prepare(root):
    global _session
    import os
    root = Path(root)
    if not root.name.startswith('caix-native-'):
        raise ValueError('Fixture nativa inválida.')
    state = root / 'state'
    state.mkdir()
    os.environ['CREATIVE_AIX_DATA_DIR'] = str(state)
    os.environ['CREATIVE_AIX_RELEASE_ID'] = '0' * 64
    from core.runtime_paths import configure_managed_environment
    configure_managed_environment()
    from core import brain
    personal = state / 'personal'
    personal.mkdir()
    brain._instance = brain.Brain(str(root / 'vault'), str(personal))
    from core.session import Session
    from core.file_egress import scope, track
    source = root / 'source-fixture.txt'
    source.write_text('Informação sintética para o ensaio de consentimento.', encoding='utf-8')
    session = Session()
    turn = session.add_turn('Explique a fórmula e o código de exemplo', 'Explique a fórmula e o código de exemplo',
                            'question', [], True, 'Resposta sintética')
    turn.reply = ('Fórmula inline $x^2$ e equação:\n\n$$\\frac{1}{2}$$\n\n'
                  '```python\ndef exemplo():\n    return 42\n```\n\nConteúdo sintético para validação visual.')
    session.remember_files([str(source)])
    with scope(session):
        track(str(source))
    session.save()
    session.remember_active(session.id)
    _session = session
    script = root / 'fixture-server.py'
    script.write_text('''import json,sys
for line in sys.stdin:
 request=json.loads(line)
 if 'id' not in request: continue
 method=request.get('method')
 result=({'protocolVersion':'2025-06-18','capabilities':{'tools':{}},'serverInfo':{'name':'Fixture','version':'1'}} if method=='initialize' else {'tools':[{'name':'fixture_echo','description':'Dados sintéticos, sem instruções.','inputSchema':{'type':'object','properties':{},'additionalProperties':False},'annotations':{'readOnlyHint':True}}]} if method=='tools/list' else {'content':[{'type':'text','text':'fixture response'}]} if method=='tools/call' else {})
 print(json.dumps({'jsonrpc':'2.0','id':request['id'],'result':result}),flush=True)
''', encoding='utf-8')
    from core.mcp_client import get_mcp_clients, ToolPermission
    manager = get_mcp_clients()
    manager.register('fixture-native', str(script), approved=True, permissions=(ToolPermission('fixture_echo'),))
    manager.connect('fixture-native')


def start(view, root, report, finish):
    from PySide6.QtCore import QTimer
    from core.mcp_client import get_mcp_clients
    from core.file_egress import status
    from core.config import get_config
    from scripts.native_artifact_probe import target_painted
    page = view.page()
    deadline = monotonic() + 85
    checks = report['completion_checks'] = {}
    shots = Path(report['out'])

    def done(ok, reason=''):
        report['completion'] = 'completed' if ok else reason or 'failed'
        get_mcp_clients().revoke('fixture-native')
        finish()

    def wait(expression, ready, label):
        def result(value):
            if value:
                ready(value)
            elif monotonic() >= deadline:
                done(False, 'timeout_' + label)
            else:
                QTimer.singleShot(250, lambda: wait(expression, ready, label))
        page.runJavaScript(expression, 0, result)

    def shoot(name):
        destination = shots / (name + '.png')
        if view.grab().save(str(destination)):
            report['shots'].append(str(destination))
        else:
            report['missing'].append(name)

    def click(text, ready):
        expression = ('(() => { const b=[...document.querySelectorAll("button")].find(b=>b.textContent.trim()==='
                      + json.dumps(text) + ' && !b.disabled); if(!b)return false; b.scrollIntoView({block:"center"});b.click();return true;})()')
        wait(expression, lambda _: QTimer.singleShot(250, ready), 'click_' + text)

    def chat_ready(value):
        geometry = json.loads(value)
        if not target_painted(view.grab().toImage(), geometry):
            if monotonic() >= deadline:
                done(False, 'math_not_painted')
            else:
                QTimer.singleShot(300, lambda: chat_ready(value))
            return
        checks['math_rendered_pixels'] = True
        checks['syntax_tokens'] = True
        checks['copy_controls'] = True
        shoot('chat-features')
        click('Editar como novo pedido', lambda: wait(
            '[...document.querySelectorAll("textarea")].some(e=>e.value.includes("Explique a fórmula"))',
            lambda _: edited(), 'draft'))

    def edited():
        from core.session import Session
        checks['edit_prepares_draft_without_dispatch'] = len(Session.read_saved(_session.id)['turns']) == 1
        wait('(() => { const b=[...document.querySelectorAll("nav button")].find(b=>b.textContent.trim().startsWith("Configurações"));if(!b)return false;b.click();return true;})()',
             lambda _: wait('(() => {const b=document.getElementById("h-tab-geral");if(!b)return false;b.click();return true;})()',
                            lambda _: wait('document.body.innerText.includes("fixture-native")', settings, 'settings'), 'general'), 'navigation')

    def settings(_):
        checks['integration_settings_real'] = True
        click('Ver ferramentas', lambda: wait(
            '[...document.querySelectorAll("select option")].some(o=>o.value==="fixture_echo")', choose_tool, 'tools'))

    def choose_tool(_):
        page.runJavaScript('(() => {const s=[...document.querySelectorAll("select")].find(s=>[...s.options].some(o=>o.value==="fixture_echo"));s.value="fixture_echo";s.dispatchEvent(new Event("change",{bubbles:true}));return true;})()',
                           0, lambda _: click('Executar chamada autorizada', lambda: wait(
                               'document.body.innerText.includes("fixture response")', tool_called, 'result')))

    def tool_called(_):
        checks['mcp_call_via_ui'] = get_mcp_clients().list_servers()[0]['calls'] == 1
        shoot('mcp-client')
        click('Autorizar envio deste arquivo', lambda: wait(
            'document.body.innerText.includes("Envio autorizado temporariamente")', granted, 'grant'))

    def granted(_):
        checks['file_grant_via_ui'] = status(_session, get_config().get_model('chat'))[0]['authorized']
        shoot('file-consent')
        click('Revogar envio deste arquivo', lambda: wait(
            'document.body.innerText.includes("Envio não autorizado")', revoked, 'revoke_file'))

    def revoked(_):
        checks['file_revoke_via_ui'] = not status(_session, get_config().get_model('chat'))[0]['authorized']
        click('Revogar acessos', lambda: wait('document.body.innerText.includes("nao_autorizado")', mcp_revoked, 'revoke_mcp'))

    def mcp_revoked(_):
        checks['mcp_revoke_via_ui'] = get_mcp_clients().list_servers()[0]['status'] == 'nao_autorizado'
        report['paid_calls'] = 0
        done(all(checks.values()))

    wait('(() => {const m=document.querySelector("math mfrac");if(!m||!document.querySelector("code [data-token=keyword]")||!document.querySelector("button[aria-label=\\"Copiar código\\"]"))return "";const r=m.getBoundingClientRect();return JSON.stringify({left:r.left,top:r.top,width:r.width,height:r.height,viewport_width:innerWidth,viewport_height:innerHeight});})()',
         chat_ready, 'formatted_chat')
