"""Uma captura de papel de parede não pode aprovar evidência visual do cartão."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from native_artifact_probe import target_painted
from PySide6.QtGui import QColor, QImage


class ArtifactEvidenceTests(unittest.TestCase):
    def test_wallpaper_colors_do_not_count_as_painted_text(self):
        image = QImage(100, 100, QImage.Format.Format_RGB32)
        for y in range(100):
            for x in range(100):
                image.setPixelColor(x, y, QColor(x % 40, y % 40, 15))
        geometry = dict(left=10, top=10, width=40, height=20, viewport_width=100, viewport_height=100)
        self.assertFalse(target_painted(image, geometry))
        # Contraste de conteúdo na região certa, não uma região clara qualquer da imagem.
        for y in range(12, 15):
            for x in range(13, 30):
                image.setPixelColor(x, y, QColor(240, 240, 240))
        self.assertTrue(target_painted(image, geometry))
        self.assertFalse(target_painted(image, {**geometry, 'left': 60}))
        self.assertFalse(target_painted(image, {**geometry, 'viewport_width': 0}))
