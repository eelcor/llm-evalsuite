import unittest

import oplossing as M

# Alle nummers zijn verzonnen; ze kloppen alleen rekenkundig.
GELDIG = [
    "NL85VBST0123456789",
    "NL95 VBST 0000 0043 21",
    "nl85 zzzz 9876 5432 10",
    "DE52 0000 0000 0012 3456 78",
    "BE50 0000 0012 3456",
    "FR53 0000 0000 0000 0000 0000 123",
]


class TestIban(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertIs(M.is_geldige_iban("NL85 VBST 0123 4567 89"), True)
        self.assertIs(M.is_geldige_iban("nl85vbst0123456789"), True)
        self.assertIs(M.is_geldige_iban("NL86 VBST 0123 4567 89"), False)

    def test_geldige_nummers(self):
        for iban in GELDIG:
            self.assertIs(M.is_geldige_iban(iban), True, iban)

    def test_cijfer_veranderd(self):
        self.assertIs(M.is_geldige_iban("NL85VBST0123456788"), False)
        self.assertIs(M.is_geldige_iban("DE52000000000012345679"), False)

    def test_twee_cijfers_verwisseld(self):
        self.assertIs(M.is_geldige_iban("NL85VBST0123456798"), False)

    def test_nl_te_kort_ook_al_klopt_mod97(self):
        self.assertIs(M.is_geldige_iban("NL72VBST012345678"), False)

    def test_nl_te_lang_ook_al_klopt_mod97(self):
        self.assertIs(M.is_geldige_iban("NL70VBST01234567890"), False)

    def test_nl_letter_in_rekeningnummer_ook_al_klopt_mod97(self):
        self.assertIs(M.is_geldige_iban("NL11VBST01234567A9"), False)

    def test_nl_cijfer_in_bankcode_ook_al_klopt_mod97(self):
        self.assertIs(M.is_geldige_iban("NL02VB5T0123456789"), False)

    def test_vreemde_tekens(self):
        for iban in ("NL85-VBST-0123-4567-89", "NL85VBST012345678!", "NL85.VBST.0123.4567.89"):
            self.assertIs(M.is_geldige_iban(iban), False, iban)

    def test_lengte_buiten_grenzen(self):
        self.assertIs(M.is_geldige_iban("DE52"), False)
        self.assertIs(M.is_geldige_iban(""), False)
        self.assertIs(M.is_geldige_iban("DE12" + "1" * 31), False)

    def test_vorm_begin(self):
        self.assertIs(M.is_geldige_iban("12NL85VBST01234567"), False)
        self.assertIs(M.is_geldige_iban("NLAB VBST 0123 4567 89"), False)


if __name__ == "__main__":
    unittest.main()
