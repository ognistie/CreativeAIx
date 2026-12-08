import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:   # "app.scripts" vem da raiz do repositório, rodando de qualquer pasta
    sys.path.append(str(REPO))

from app.scripts.export_sbom import ROOT, inventory  # noqa: E402


class SupplyChainInventoryTests(unittest.TestCase):
    def test_lockfile_inventory_stable_and_includes_both_ecosystems(self):
        first = inventory(ROOT)
        self.assertEqual(first, inventory(ROOT))
        self.assertEqual(first["bomFormat"], "CycloneDX")
        refs = [component["purl"] for component in first["components"]]
        self.assertEqual(refs, sorted(set(refs)))
        self.assertTrue(any(ref.startswith("pkg:pypi/pyside6@") for ref in refs))
        self.assertTrue(any(ref.startswith("pkg:npm/react@") for ref in refs))
