"""Offline regressions for lazy-route discovery and cyclic dependency traversal."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/audit"))
from v5_stage1 import dep_names, effective_routes


class InventoryHelpersTests(unittest.TestCase):
    def test_includes_effective_lazy_routes_and_eager_routes(self):
        direct, expanded = object(), [object(), object()]
        lazy = SimpleNamespace(effective_route_contexts=lambda: iter(expanded))
        self.assertEqual(list(effective_routes([direct, lazy])), [direct, *expanded])

    def test_nested_dependency_names_terminate_on_cycle(self):
        def authenticate():
            return None

        first = SimpleNamespace(call=authenticate, dependencies=[])
        second = SimpleNamespace(call=authenticate, dependencies=[first])
        first.dependencies.append(second)
        names = dep_names(SimpleNamespace(dependencies=[first]))
        self.assertEqual(len(names), 1)
        self.assertIn("authenticate", names[0])

    def test_no_dependant_is_not_an_authorization_verdict(self):
        self.assertEqual(dep_names(None), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
