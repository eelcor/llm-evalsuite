import unittest

import oplossing as M


class TestPostcode(unittest.TestCase):
    def test_zichtbare_voorbeelden(self):
        self.assertEqual(M.normaliseer_postcode("1234ab"), "1234 AB")
        self.assertEqual(M.normaliseer_postcode("  9876  zx "), "9876 ZX")
        self.assertIsNone(M.normaliseer_postcode("0123 AB"))
        self.assertIsNone(M.normaliseer_postcode("1234 A"))

    def test_al_in_standaardvorm(self):
        self.assertEqual(M.normaliseer_postcode("4321 XY"), "4321 XY")

    def test_witruimte_rondom_en_tab(self):
        self.assertEqual(M.normaliseer_postcode(" \t5678 cd\n"), "5678 CD")
        self.assertEqual(M.normaliseer_postcode("5678\tCD"), "5678 CD")
        self.assertEqual(M.normaliseer_postcode("5678 \t cd"), "5678 CD")

    def test_eerste_cijfer_nul(self):
        self.assertIsNone(M.normaliseer_postcode("0999 AA"))
        self.assertIsNone(M.normaliseer_postcode("0000AA"))

    def test_verboden_lettercombinaties(self):
        for letters in ("SA", "SD", "SS", "sa", "Sd", "ss"):
            self.assertIsNone(M.normaliseer_postcode("1234 " + letters), letters)
            self.assertIsNone(M.normaliseer_postcode("1234" + letters), letters)

    def test_andere_combinaties_met_s_zijn_geldig(self):
        self.assertEqual(M.normaliseer_postcode("1234 SB"), "1234 SB")
        self.assertEqual(M.normaliseer_postcode("1234as"), "1234 AS")
        self.assertEqual(M.normaliseer_postcode("1234 DS"), "1234 DS")

    def test_aantal_cijfers(self):
        self.assertIsNone(M.normaliseer_postcode("12345 AB"))
        self.assertIsNone(M.normaliseer_postcode("123 AB"))

    def test_aantal_letters(self):
        self.assertIsNone(M.normaliseer_postcode("1234 ABC"))
        self.assertIsNone(M.normaliseer_postcode("1234"))

    def test_ander_scheidingsteken(self):
        for tekst in ("1234-AB", "1234.AB", "1234_AB", "1234/AB"):
            self.assertIsNone(M.normaliseer_postcode(tekst), tekst)

    def test_omgedraaid_of_tekst_eromheen(self):
        self.assertIsNone(M.normaliseer_postcode("AB 1234"))
        self.assertIsNone(M.normaliseer_postcode("postcode 1234 AB"))
        self.assertIsNone(M.normaliseer_postcode("1234 AB 5"))

    def test_leeg(self):
        self.assertIsNone(M.normaliseer_postcode(""))
        self.assertIsNone(M.normaliseer_postcode("   "))

    def test_letters_buiten_a_tot_z(self):
        self.assertIsNone(M.normaliseer_postcode("1234 ÄB"))
        self.assertIsNone(M.normaliseer_postcode("1234 A1"))


if __name__ == "__main__":
    unittest.main()
