import contextlib, io, json, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import update_data as u

FIX = ROOT / "tests" / "fixtures"


def village(county, ym, **kw):
    r = {"statistic_yyymm": ym, "site_id": county + "測試區", "people_total": "1000000", "birth_total": "400", "death_m": "500", "death_f": "400"}
    r.update({k: "2000" for k in u.OLD_KEYS})
    r.update(kw)
    return r


class Parsers(unittest.TestCase):
    def test_housing(self):
        y, q, d = u.parse_housing((FIX / "affordability_115Q2.pdf").read_bytes())
        self.assertEqual((y, q, len(d)), (115, 2, 22))
        self.assertEqual((d["全國"], d["臺北市"], d["澎湖縣"]), ((9.69, 42.37), (15.2, 66.5), (8.02, 35.07)))

    def test_cpi(self):
        t, m, i = u.parse_cpi((FIX / "cpi_sample.xml").read_text(encoding="utf-8"))
        self.assertEqual((t, m[-1]["cpi"], m[-1]["eatout"]), ("2026-11", "2.53", "3.16"))
        self.assertEqual({r["item"]: r["yoy"] for r in i}["交通及通訊"], "4.68")

    def test_core_table(self):
        # 同一系列的 CPI 銜接表，版面與核心物價表相同
        rows = u.parse_core((FIX / "cpi_table_sample.xls").read_bytes())
        self.assertEqual((len(rows), rows[-1]), (36, {"month": "2026-11", "core": "2.53"}))

    def test_income(self):
        names = [c for c in u.COUNTIES if c not in ("金門縣", "連江縣")]
        head = '"年","臺灣地區-元",' + ",".join(f'"{c}-元"' for c in names)
        y, v = u.parse_income(head + '\n"2025","1529000",' + ",".join('"1000000"' for _ in names) + "\n")
        self.assertEqual((y, v["臺灣地區"], v["嘉義市"]), (2025, 1529000, 1000000))


class EndToEnd(unittest.TestCase):
    """用假的官方回應跑完整流程，不連網路。"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for p in (ROOT / "tests" / "seed").glob("*.csv"):
            (Path(self.tmp.name) / p.name).write_bytes(p.read_bytes())
        self.old = (u.DATA, u.get, u.NOW)
        u.DATA, u.NOW = Path(self.tmp.name), u.datetime(2027, 1, 12, tzinfo=u.TAIPEI)

    def tearDown(self):
        u.DATA, u.get, u.NOW = self.old
        self.tmp.cleanup()

    def fake(self, latest):
        def get(url, tries=4):
            if "ris.gov.tw" in url:
                ym, page = url.split("/")[-1].split("?PAGE=")
                if int(ym) > latest:
                    return b'{"responseCode":"OD-0102-S"}'
                rows = [village(c, ym) for c in u.COUNTIES]
                return json.dumps({"responseCode": "OD-0101-S", "totalPage": "2", "totalDataSize": "22",
                                   "responseData": rows[:11] if page == "1" else rows[11:]}).encode()
            raise RuntimeError("連線被拒")
        return get

    def rows(self, n):
        return u.read(n)

    def test_new_month_and_failures(self):
        u.get = self.fake(11512)
        housing = (u.DATA / "housing.csv").read_bytes()
        self.assertEqual(u.main(), 0)
        log = {r["key"]: r for r in self.rows("updates.csv")}
        self.assertEqual((log["population"]["period"], log["births"]["period"], log["rates"]["period"]), ("2026年12月底", "2026年12月", "2026年"))
        self.assertIn("失敗", log["cpi"]["status"])
        self.assertEqual((u.DATA / "housing.csv").read_bytes(), housing)
        self.assertEqual(self.rows("population.csv")[0]["elderly"], "144000")
        self.assertEqual(self.rows("rates.csv")[0], {"county": "新北市", "birth_rate": "4.8", "death_rate": "10.8"})

    def test_waits_for_december(self):
        u.get = self.fake(11511)
        u.main()
        log = {r["key"]: r for r in self.rows("updates.csv")}
        self.assertEqual((log["population"]["period"], log["rates"]["period"], log["rates"]["status"]), ("2026年11月底", "2025年", "正常"))

    def test_all_fail(self):
        def bad(url, tries=4):
            raise RuntimeError("斷線")
        u.get = bad
        before = (u.DATA / "population.csv").read_bytes()
        self.assertEqual(u.main(), 1)
        self.assertEqual((u.DATA / "population.csv").read_bytes(), before)


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):  # 測試中的假警告不要顯示在執行紀錄
        unittest.main()
