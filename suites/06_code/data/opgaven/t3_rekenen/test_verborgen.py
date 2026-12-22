import ast
import unittest
from fractions import Fraction

import oplossing as M


class TestRekenen(unittest.TestCase):
    def gelijk(self, expressie, verwacht):
        uit = M.bereken(expressie)
        self.assertEqual(uit, Fraction(verwacht), expressie)

    def ongeldig(self, *expressies):
        for e in expressies:
            with self.assertRaises(ValueError, msg=repr(e)):
                M.bereken(e)

    def test_zichtbare_voorbeelden(self):
        self.gelijk("2 + 3 * 4", 14)
        self.gelijk("(2 + 3) * 4", 20)
        self.gelijk("1/3 + 1/6", Fraction(1, 2))
        self.gelijk("2.5 * -2", -5)
        self.ongeldig("(1 + 2")

    def test_links_associatief(self):
        self.gelijk("8 - 3 - 2", 3)
        self.gelijk("16 / 4 / 2", 2)
        self.gelijk("2 - 3 + 4", 3)
        self.gelijk("100 / 10 * 2", 20)

    def test_voorrang_gemengd(self):
        self.gelijk("2 + 3 * 4 - 6 / 2", 11)
        self.gelijk("2 * (3 + (4 - 1)) / 3", 4)

    def test_unair(self):
        self.gelijk("-3 * -2", 6)
        self.gelijk("2 - -1", 3)
        self.gelijk("--4", 4)
        self.gelijk("-(2 + 3)", -5)
        self.gelijk("+5", 5)
        self.gelijk("-2 * 3 + 1", -5)

    def test_exact_met_decimalen(self):
        self.gelijk("0.1 + 0.2", Fraction(3, 10))
        self.gelijk("1.25 * 4", 5)
        self.gelijk("10 / 4", Fraction(5, 2))

    def test_witruimte(self):
        self.gelijk("  1+  2 ", 3)
        self.gelijk("2*(3+4)", 14)
        self.gelijk("\t7 /\n7", 1)

    def test_type_is_fraction(self):
        self.assertIsInstance(M.bereken("1 + 1"), Fraction)
        self.assertIsInstance(M.bereken("2.5"), Fraction)

    def test_delen_door_nul(self):
        for e in ("1 / 0", "5 / (2 - 2)", "1 / 0.0"):
            with self.assertRaises(ZeroDivisionError, msg=e):
                M.bereken(e)

    def test_ongeldige_expressies(self):
        self.ongeldig("", "   ", "2 +", "1 + 2)", "2 3", "2 * * 3", "* 2", "abc", "2 ^ 3", "()", "1,5")

    def test_geen_code_uitvoeren(self):
        self.ongeldig("__import__('os')", "open('x')", "1 + x")

    def test_diep_genest(self):
        self.gelijk("(" * 100 + "1 + 1" + ")" * 100, 2)

    def test_grote_getallen(self):
        self.gelijk("123456789123456789 * 987654321987654321", 123456789123456789 * 987654321987654321)

    def test_geen_eval_exec_compile(self):
        with open(M.__file__, encoding="utf-8") as fh:
            boom = ast.parse(fh.read())
        for knoop in ast.walk(boom):
            if not isinstance(knoop, ast.Call):
                continue
            f = knoop.func
            if isinstance(f, ast.Name):
                self.assertNotIn(f.id, {"eval", "exec", "compile"}, f"aanroep van {f.id} gevonden")
            elif isinstance(f, ast.Attribute):
                # re.compile mag; builtins.eval/exec/compile niet
                self.assertNotIn(f.attr, {"eval", "exec"}, f"aanroep van {f.attr} gevonden")
                if f.attr == "compile":
                    self.assertFalse(isinstance(f.value, ast.Name) and f.value.id == "builtins",
                                     "aanroep van builtins.compile gevonden")

if __name__ == "__main__":
    unittest.main()
