"""Offline usa somente os artefatos locais do Piper."""
import unittest
from unittest.mock import patch


class PiperEgressTests(unittest.TestCase):
    def test_offline_marks_model_and_config_as_cache_only(self):
        from core.voice.tts import _Piper
        with patch("core.egress.offline", return_value=True), \
                patch("huggingface_hub.hf_hub_download", side_effect=["voice.onnx", "voice.onnx.json"]) as download, \
                patch("piper.PiperVoice.load") as load:
            _Piper("cadu", 1)
        self.assertEqual(download.call_count, 2)
        self.assertTrue(all(call.kwargs == {"local_files_only": True} for call in download.call_args_list))
        load.assert_called_once_with("voice.onnx")
