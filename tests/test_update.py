import contextlib, io, json, sys, tempfile, unittest, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import update_data as u

FIX = ROOT / "tests" / "fixtures"


def village(county, ym, **kw):
    r = {"statistic_yyymm": ym, "site_id": county + "測試區", "people_total": "1000000", "birth_total": "400", "death_m": "500", "death_f": "400"}
    r.update({f"people_age_{a:03d}_{s}": "0" for a in range(65) for s in "mf"})
    r.update({k: "2000" for k in u.OLD_KEYS})
    r["people_age_030_m"] = str(1000000 - 2000 * len(u.OLD_KEYS))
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

    def test_income(self):
        names = [c for c in u.COUNTIES if c not in ("金門縣", "連江縣")]
        head = '"年","臺灣地區-元",' + ",".join(f'"{c}-元"' for c in names)
        y, v = u.parse_income(head + '\n"2025","1529000",' + ",".join('"1000000"' for _ in names) + "\n")
        self.assertEqual((y, v["臺灣地區"], v["嘉義市"]), (2025, 1529000, 1000000))


    def test_causes(self):
        rows = u.parse_causes((FIX / "causes_sample.zip").read_bytes())
        d = {(r["county"], r["cause"]): r["deaths"] for r in rows}
        # 與衛福部 114 年公布的總數及癌症死亡人數相符
        self.assertEqual((d["全國", "所有死因"], d["全國", "惡性腫瘤（癌症）"]), (199576, 54838))
        self.assertEqual(sum(d[c, "所有死因"] for c in u.COUNTIES), 199576)

    def test_unemployment(self):
        area = [c for c in u.COUNTIES if c not in ("金門縣", "連江縣")]
        def row(t, v):
            f = lambda n: f"<{n}_X_百分比>{v}</{n}_X_百分比>" if v else f"<{n}_X_百分比/>"
            return f"<縣市別失業率><年月別_Year_and_month>{t}</年月別_Year_and_month>" + "".join(map(f, ["臺灣地區", "北部地區", *area, "臺中縣"])) + "</縣市別失業率>"
        xml = "<DataCollection>" + "".join(row(y, 3.5) + row(f"{y}Jan.-June", 3.4) + row(f"{y}July-Dec.", 3.6) for y in range(2014, 2026)) + row("2026", "") + row("2026Jan.-June", 3.3) + "</DataCollection>"
        d = u.parse_unemployment(xml)
        self.assertEqual((len(d), d[0][0], d[-1][0], d[-1][1]["全國"]), (12, "2015", "2026上半年", 3.3))

    def test_life(self):
        # 版面與內政部 114 年檔案相同：各縣市生命表左右並排，每表 7 欄
        T = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
        cell = lambda x: f"<t:table-cell><p>{x}</p></t:table-cell>"
        line = lambda n, f: "<t:table-row>" + "".join(cell(x) for i in range(n) for x in (list(f(i)) + [""] * 7)[:7]) + "</t:table-row>"
        def sheet(names, k0):
            n, out = len(names), line(len(names), lambda i: [f"表{k0 + i} {names[i]}簡易生命表"]) + line(len(names), lambda i: ["民國114年"])
            for s, v in (("全體", 80.1), ("男性", 77.2), ("女性", 83.3)):
                out += line(n, lambda i: [s]) + line(n, lambda i: ["年齡", "死亡機率", "生存數", "死亡數", "定 常 人 口", "", "平均餘命"])
                out += line(n, lambda i: ["0", "0.004", "100,000", "400", "99,650", "8,010,000", f"{v + i / 100:.2f}"]) + line(n, lambda i: ["1", "0.001", "99,600", "99", "99,550", "7,910,000", "79.00"])
            return "<t:table>" + out + "</t:table>"
        body = sheet(["全國", "全國(不含金門縣及連江縣)"], 1) + sheet([c for c in u.COUNTIES if c not in ("金門縣", "連江縣")], 3)
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("content.xml", f'<doc xmlns:t="{T}">{body}</doc>')
        d = u.parse_life(b.getvalue())
        self.assertEqual((len(d), d["全國"], d["臺北市"]), (21, {"total": 80.1, "male": 77.2, "female": 83.3}, {"total": 80.11, "male": 77.21, "female": 83.31}))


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
        h = {(r["year"], r["county"]): r for r in self.rows("history.csv")}
        self.assertEqual(h["2026", "南投縣"], {"year": "2026", "county": "南投縣", "population": "1000000", "elderly_share": "14.40", "birth_rate": "4.80", "death_rate": "10.80"})
        self.assertEqual(h["2024", "南投縣"]["birth_rate"], "5.08")
        a = self.rows("age.csv")
        self.assertEqual((len(a), a[6]), (462, {"county": "新北市", "age": "30", "male": "856000", "female": "0"}))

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
