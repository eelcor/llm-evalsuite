import unittest

import oplossing as M


class TestCsv(unittest.TestCase):
    def test_zichtbaar_voorbeeld(self):
        tekst = 'nummer;wijk;bedrag\n1;Oosterhaven;12,50\n2;"De Weiden";"1.000"\n3;Oosterhaven;7,5\n'
        self.assertEqual(M.groepeer_meldingen(tekst), {
            "Oosterhaven": {"aantal": 2, "totaal_centen": 2000},
            "De Weiden": {"aantal": 1, "totaal_centen": 100000}})

    def test_puntkomma_binnen_aanhalingstekens(self):
        tekst = ('id;omschrijving;wijk;bedrag\n'
                 '1;"Lamp kapot; paal 12";Kanaalzone;5,00\n'
                 '2;"Afval; grof";Kanaalzone;10,00\n')
        self.assertEqual(M.groepeer_meldingen(tekst), {"Kanaalzone": {"aantal": 2, "totaal_centen": 1500}})

    def test_regeleinde_binnen_aanhalingstekens(self):
        tekst = ('id;omschrijving;wijk;bedrag\n'
                 '1;"Eerste regel\ntweede regel";Polderzicht;3,25\n'
                 '2;Kort;Polderzicht;1,75\n')
        self.assertEqual(M.groepeer_meldingen(tekst), {"Polderzicht": {"aantal": 2, "totaal_centen": 500}})

    def test_verdubbelde_aanhalingstekens(self):
        tekst = ('id;omschrijving;wijk;bedrag\n'
                 '1;"Bewoner zegt ""dringend""; graag snel";Bloemenbuurt;2,00\n')
        self.assertEqual(M.groepeer_meldingen(tekst), {"Bloemenbuurt": {"aantal": 1, "totaal_centen": 200}})

    def test_andere_kolomvolgorde_en_kopnamen(self):
        tekst = ' Bedrag ;categorie; WIJK \n4,00;groen;Oude Centrum\n6,00;afval;Oude Centrum\n'
        self.assertEqual(M.groepeer_meldingen(tekst), {"Oude Centrum": {"aantal": 2, "totaal_centen": 1000}})

    def test_bedragnotaties(self):
        tekst = ('wijk;bedrag\n'
                 'A;12.345,67\n'
                 'B;12,5\n'
                 'C;40\n'
                 'D; 3,25 \n'
                 'E;0,05\n')
        uit = M.groepeer_meldingen(tekst)
        self.assertEqual(uit["A"]["totaal_centen"], 1234567)
        self.assertEqual(uit["B"]["totaal_centen"], 1250)
        self.assertEqual(uit["C"]["totaal_centen"], 4000)
        self.assertEqual(uit["D"]["totaal_centen"], 325)
        self.assertEqual(uit["E"]["totaal_centen"], 5)

    def test_leeg_bedrag_telt_wel_mee(self):
        tekst = 'wijk;bedrag\nDe Weiden;\nDe Weiden;2,00\n'
        self.assertEqual(M.groepeer_meldingen(tekst), {"De Weiden": {"aantal": 2, "totaal_centen": 200}})

    def test_witruimte_rond_wijk(self):
        tekst = 'wijk;bedrag\n  De Weiden ;1,00\n"De Weiden  ";1,00\n'
        self.assertEqual(M.groepeer_meldingen(tekst), {"De Weiden": {"aantal": 2, "totaal_centen": 200}})

    def test_lege_regels(self):
        tekst = 'wijk;bedrag\n\nOosterhaven;1,00\n\n\nOosterhaven;1,00\n\n'
        self.assertEqual(M.groepeer_meldingen(tekst), {"Oosterhaven": {"aantal": 2, "totaal_centen": 200}})

    def test_crlf(self):
        tekst = 'wijk;bedrag\r\nOosterhaven;1,10\r\nKanaalzone;2,20\r\n'
        self.assertEqual(M.groepeer_meldingen(tekst), {
            "Oosterhaven": {"aantal": 1, "totaal_centen": 110},
            "Kanaalzone": {"aantal": 1, "totaal_centen": 220}})

    def test_alleen_kop(self):
        self.assertEqual(M.groepeer_meldingen("wijk;bedrag\n"), {})

    def test_veel_regels(self):
        regels = ["id;wijk;bedrag"] + [f"{i};Wijk {i % 7};1,01" for i in range(7000)]
        uit = M.groepeer_meldingen("\n".join(regels) + "\n")
        self.assertEqual(len(uit), 7)
        self.assertEqual(uit["Wijk 3"], {"aantal": 1000, "totaal_centen": 101000})


if __name__ == "__main__":
    unittest.main()
