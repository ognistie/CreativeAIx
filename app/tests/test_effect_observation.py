"""Provas sintéticas de pós-condição: não equivalem a navegador nativo."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from core.effect_observation import EffectObserver
from core.run_context import RunContext


class EffectObservationTests(unittest.TestCase):
    def test_uia_requires_exact_unique_non_password_identity_and_value(self):
        raw = Mock(CurrentIsPassword=False, CurrentProcessId=42)
        raw.GetRuntimeId.return_value = (1, 2, 3)
        edit = Mock()
        edit.is_visible.return_value = True
        edit.window_text.return_value = 'Mensagem'
        edit.element_info.element = raw
        edit.iface_value.CurrentValue = 'antes'
        window = Mock(handle=77)
        window.process_id.return_value = 42
        window.descendants.return_value = [edit]
        app = Mock()
        app.top_window.return_value = window
        driver = Mock()
        driver.connect_app.return_value = {'success': True, 'app': app}
        observer = EffectObserver(SimpleNamespace(il=SimpleNamespace(uia=driver)))
        params = {'app_name': 'fixture', 'field': 'Mensagem', 'text': 'novo'}
        before = observer.capture('uia_type', params)
        self.assertIsNone(observer.persistent_target('uia_type', {**params, 'text': 'antes'}, before))
        self.assertFalse(observer.check('uia_type', params, before)['ok'])
        edit.iface_value.CurrentValue = 'novo'
        self.assertTrue(observer.check('uia_type', params, before)['ok'])
        raw.GetRuntimeId.return_value = (1, 2, 4)
        self.assertFalse(observer.check('uia_type', params, before)['ok'])
        raw.CurrentIsPassword = True
        self.assertIsNone(observer.capture('uia_type', params))
        raw.CurrentIsPassword = False
        window.descendants.return_value = [edit, edit]
        self.assertIsNone(observer.capture('uia_type', params))

    def setup_page(self):
        page = Mock()
        page.is_closed.return_value = False
        page.url = 'http://fixture/old'
        engine = SimpleNamespace(browser=SimpleNamespace(page=page))
        return engine, page

    def step(self, engine, action, params, dispatch):
        run = RunContext('pedido sintético autorizado', lambda: False)
        run.effect_observer = EffectObserver(engine)
        return run.execute_step('WEB', action, params, dispatch,
                                authorize_patch=lambda _: False, allow_directory=lambda _: False)

    def test_navigation_is_verified_outside_handler(self):
        engine, page = self.setup_page()
        def dispatch(_):
            page.url = 'http://fixture/new'
            return {'success': True, 'verified': False}
        result = self.step(engine, 'web_goto', {'url': 'http://fixture/new'}, dispatch)
        self.assertTrue(result['verified'])
        self.assertEqual(result['evidence_level'], 3)
        self.assertNotIn('http://fixture', str(result['independent_check']))

    def test_wrong_url_and_substituted_page_remain_uncertain(self):
        engine, page = self.setup_page()
        result = self.step(engine, 'web_goto', {'url': 'http://fixture/new'},
                           lambda _: {'success': True, 'verified': True})
        self.assertEqual(result['status'], 'uncertain')
        self.assertFalse(result['verified'])
        before = EffectObserver(engine).capture('web_goto', {})
        other = Mock(url='http://fixture/new')
        other.is_closed.return_value = False
        engine.browser.page = other
        self.assertFalse(EffectObserver(engine).check('web_goto', {'url': other.url}, before)['ok'])

    def test_new_tab_requires_distinct_page(self):
        engine, page = self.setup_page()
        observer = EffectObserver(engine)
        before = observer.capture('web_new_tab', {})
        self.assertFalse(observer.check('web_new_tab', {'url': page.url}, before)['ok'])
        other = Mock(url=page.url)
        other.is_closed.return_value = False
        engine.browser.page = other
        self.assertTrue(observer.check('web_new_tab', {'url': page.url}, before)['ok'])

    def test_field_requires_unique_selector_and_exact_value(self):
        engine, page = self.setup_page()
        field = page.locator.return_value
        field.count.return_value = 2
        observer = EffectObserver(engine)
        self.assertIsNone(observer.capture('web_type', {'field': '#editor'}))
        field.count.return_value = 1
        field.input_value.return_value = 'anterior'
        before = observer.capture('web_type', {'field': '#editor'})
        self.assertFalse(observer.check('web_type', {'text': 'novo'}, before)['ok'])
        field.input_value.return_value = 'novo'
        self.assertTrue(observer.check('web_type', {'text': 'novo'}, before)['ok'])
        page.url += '/other'
        self.assertFalse(observer.check('web_type', {'text': 'novo'}, before)['ok'])

    def test_unsupported_click_cannot_invent_receipt(self):
        engine, page = self.setup_page()
        result = self.step(engine, 'browser_click', {}, lambda _: {
            'success': True, 'verified': True, 'independent_check': {'ok': True}})
        self.assertFalse(result['verified'])
        self.assertNotIn('independent_check', result)
