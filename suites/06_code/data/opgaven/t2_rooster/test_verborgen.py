import datetime as dt
import unittest

import oplossing as M


def afspraak(ident, medewerker, start, eind, dag="2027-03-03"):
    return {"id": ident, "medewerker": medewerker, "start": f"{dag} {start}", "eind": f"{dag} {eind}"}


class TestRooster(unittest.TestCase):
    def test_zichtbaar_voorbeeld(self):
        rooster = [afspraak("a1", "Thijs", "09:00", "10:00"), afspraak("a2", "Thijs", "09:30", "11:00"),
                   afspraak("a3", "Thijs", "11:00", "12:00"), afspraak("b1", "Lotte", "09:15", "09:45")]
        self.assertEqual(M.vind_overlap(rooster), [("a1", "a2")])

    def test_leeg(self):
        self.assertEqual(M.vind_overlap([]), [])

    def test_aansluitend_is_geen_overlap(self):
        rooster = [afspraak("x", "Noor", "09:00", "10:00"), afspraak("y", "Noor", "10:00", "11:00")]
        self.assertEqual(M.vind_overlap(rooster), [])

    def test_lange_afspraak_omvat_meerdere(self):
        rooster = [afspraak("lang", "Noor", "08:00", "17:00"), afspraak("k1", "Noor", "09:00", "09:30"),
                   afspraak("k2", "Noor", "13:00", "13:30"), afspraak("k3", "Noor", "16:00", "16:30")]
        self.assertEqual(M.vind_overlap(rooster), [("k1", "lang"), ("k2", "lang"), ("k3", "lang")])

    def test_gelijke_tijden(self):
        rooster = [afspraak("p", "Ruben", "14:00", "15:00"), afspraak("q", "Ruben", "14:00", "15:00")]
        self.assertEqual(M.vind_overlap(rooster), [("p", "q")])

    def test_andere_medewerker_geen_conflict(self):
        rooster = [afspraak("p", "Ruben", "14:00", "15:00"), afspraak("q", "Priya", "14:00", "15:00")]
        self.assertEqual(M.vind_overlap(rooster), [])

    def test_over_middernacht(self):
        rooster = [{"id": "n1", "medewerker": "Joost", "start": "2027-03-03 22:00", "eind": "2027-03-04 02:00"},
                   {"id": "n2", "medewerker": "Joost", "start": "2027-03-04 01:00", "eind": "2027-03-04 03:00"},
                   {"id": "n3", "medewerker": "Joost", "start": "2027-03-04 02:00", "eind": "2027-03-04 04:00"}]
        self.assertEqual(M.vind_overlap(rooster), [("n1", "n2"), ("n2", "n3")])

    def test_ongesorteerde_invoer_en_volgorde_in_paar(self):
        rooster = [afspraak("z", "Femke", "11:00", "12:00"), afspraak("b", "Femke", "09:00", "10:00"),
                   afspraak("a", "Femke", "11:30", "13:00")]
        self.assertEqual(M.vind_overlap(rooster), [("a", "z")])

    def test_drie_tegelijk(self):
        rooster = [afspraak("c", "Gerrit", "10:00", "12:00"), afspraak("a", "Gerrit", "10:30", "11:00"),
                   afspraak("b", "Gerrit", "10:45", "11:30")]
        self.assertEqual(M.vind_overlap(rooster), [("a", "b"), ("a", "c"), ("b", "c")])

    def test_stringvergelijking_van_ids(self):
        rooster = [afspraak("a9", "Lotte", "09:00", "10:00"), afspraak("a10", "Lotte", "09:30", "10:30")]
        self.assertEqual(M.vind_overlap(rooster), [("a10", "a9")])

    def test_andere_dagen(self):
        rooster = [afspraak("d1", "Lotte", "09:00", "10:00", dag="2027-03-03"),
                   afspraak("d2", "Lotte", "09:00", "10:00", dag="2027-03-04")]
        self.assertEqual(M.vind_overlap(rooster), [])

    def test_duizenden_afspraken(self):
        begin = dt.datetime(2027, 1, 1)
        rooster = []
        for i in range(3000):
            s, e = begin + dt.timedelta(minutes=30 * i), begin + dt.timedelta(minutes=30 * i + 30)
            rooster.append({"id": f"r{i:04d}", "medewerker": "Thijs",
                            "start": s.strftime("%Y-%m-%d %H:%M"), "eind": e.strftime("%Y-%m-%d %H:%M")})
        rooster.append({"id": "x", "medewerker": "Thijs", "start": "2027-01-10 10:15", "eind": "2027-01-10 10:45"})
        rooster.reverse()
        # 10 januari 10:15-10:45 raakt de blokken 10:00-10:30 en 10:30-11:00 van die dag.
        blok = (9 * 24 * 60 + 10 * 60) // 30
        self.assertEqual(M.vind_overlap(rooster), [(f"r{blok:04d}", "x"), (f"r{blok + 1:04d}", "x")])

if __name__ == "__main__":
    unittest.main()
