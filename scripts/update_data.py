"""抓取官方最新統計，寫入 data/*.csv。每個來源各自獨立：失敗時沿用舊資料，不寫入推估值。

來源
  人口、老人人口、出生、死亡：內政部戶政司開放資料 API（ODRP014、ODRP061）
  物價：主計總處消費者物價基本分類指數（政府資料開放平臺 6019）
  核心物價：主計總處消費者物價指數（不含蔬果及能源）統計表
  每戶年所得：主計總處家庭收支調查（政府資料開放平臺 9418）
  房價負擔：內政部不動產資訊平台，每季 PDF
"""
import csv, io, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TAIPEI = timezone(timedelta(hours=8))
NOW = datetime.now(TAIPEI)
TODAY = NOW.strftime("%Y-%m-%d")
UA = "taiwan-dashboard/1.0 (GitHub Actions; educational use)"
COUNTIES = ("新北市 臺北市 桃園市 臺中市 臺南市 高雄市 宜蘭縣 新竹縣 苗栗縣 彰化縣 南投縣 雲林縣 "
            "嘉義縣 屏東縣 臺東縣 花蓮縣 澎湖縣 基隆市 新竹市 嘉義市 金門縣 連江縣").split()
RIS = "https://www.ris.gov.tw/rs-opendata/api/v1/datastore/{code}/{ym}?PAGE={page}"
PIP = "https://pip.moi.gov.tw/Upload/CustomFile/Doc/"
MAJOR = {"一.食物類": "食物", "二.衣著類": "衣著", "三.居住類": "居住", "四.交通及通訊類": "交通及通訊",
         "五.醫藥保健類": "醫藥保健", "六.教養娛樂類": "教養娛樂", "七.雜項類": "雜項"}
MINOR = {"17.外食費": "外食費", "7.蔬菜": "蔬菜", "9.水果": "水果", "4.蛋類": "蛋類", "2.肉類": "肉類",
         "5.水產品": "水產品", "1.房租": "房租", "(3)電費": "電費", "(1)燃氣": "燃氣", "2.油料費": "油料費"}


class NoData(Exception):
    """官方尚未公布這一期。"""


# ---------- 檔案 ----------
def read(name):
    p = DATA / name
    return list(csv.DictReader(io.StringIO(p.read_text(encoding="utf-8")))) if p.exists() else []


def write(name, rows):
    with (DATA / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def get(url, tries=4):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NoData(url)
            err = e
        except Exception as e:
            err = e
        if i + 1 < tries:
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"讀取失敗 {url}：{err!r}")


def set_nation(values, period):
    rows = {r["key"]: r for r in read("nation.csv")}
    for k, v in values.items():
        rows[k] = {"key": k, "value": v, "period": period}
    write("nation.csv", list(rows.values()))


# ---------- 戶政司 ----------
def ym_label(ym):
    return f"{int(ym[:-2]) + 1911}年{int(ym[-2:])}月"


def label_ym(label):
    m = re.search(r"(\d{4})年(\d+)月", label)
    return f"{int(m[1]) - 1911}{int(m[2]):02d}" if m else "0"


def back(ym, n=1):
    k = int(ym[:-2]) * 12 + int(ym[-2:]) - 1 - n
    return f"{k // 12}{k % 12 + 1:02d}"


def ris(code, ym):
    page, total, out = 1, 1, []
    while page <= total:
        j = json.loads(get(RIS.format(code=code, ym=ym, page=page)).decode("utf-8-sig"))
        if j.get("responseCode") == "OD-0102-S":
            raise NoData(f"{code} {ym}")
        if j.get("responseCode") != "OD-0101-S":
            raise RuntimeError(f"戶政司 {code} {ym}：{j.get('responseMessage')}")
        total = int(j["totalPage"])
        out += j["responseData"]
        page += 1
    if len(out) != int(j["totalDataSize"]):
        raise ValueError(f"{code} {ym} 筆數不符：{len(out)} / {j['totalDataSize']}")
    return out


def by_county(rows, fields):
    """fields：{輸出名: 計算一列數值的函式}，依縣市加總。"""
    out = {c: dict.fromkeys(fields, 0) for c in COUNTIES}
    for r in rows:
        c = r["site_id"][:3].replace("台", "臺")
        if c not in out:
            raise ValueError(f"未知縣市：{r['site_id']}")
        for k, fn in fields.items():
            out[c][k] += fn(r)
    if any(not v["people"] for v in out.values()):
        raise ValueError("有縣市人口為 0")
    return out


def num(r, k):
    return int(r.get(k) or 0)


OLD_KEYS = [f"people_age_{a:03d}_{s}" for a in range(65, 100) for s in "mf"] + ["people_age_100up_m", "people_age_100up_f"]


def population(ym):
    rows = ris("ODRP014", ym)
    missing = [k for k in OLD_KEYS if k not in rows[0]]
    if missing:
        raise ValueError(f"欄位改名：{missing[:3]}")
    return by_county(rows, {"people": lambda r: num(r, "people_total"), "elderly": lambda r: sum(num(r, k) for k in OLD_KEYS)})


def vital_month(ym):
    rows = ris("ODRP061", ym)
    for k in ("birth_total", "death_m", "death_f"):
        if k not in rows[0]:
            raise ValueError(f"欄位改名：{k}")
    return by_county(rows, {"people": lambda r: num(r, "people_total"), "births": lambda r: num(r, "birth_total"),
                            "deaths": lambda r: num(r, "death_m") + num(r, "death_f")})


def newest(have, fn):
    """從上個月往回找，回傳第一個官方已公布、且比現有資料新的月份。"""
    ym = back(f"{NOW.year - 1911}{NOW.month:02d}")
    while int(ym) > int(have):
        try:
            return ym, fn(ym)
        except NoData:
            ym = back(ym)
    return None, None


def up_population(old):
    # 初始資料標有「推算」，視為沒有資料，先換成正式數字
    ym, d = newest(back(label_ym(old)) if "推算" in old else label_ym(old), population)
    if not d:
        return None
    share = lambda e, p: round(e / p * 100, 2)
    rows = [{"county": c, "population": v["people"], "elderly": v["elderly"], "elderly_share": share(v["elderly"], v["people"])} for c, v in d.items()]
    p, e = sum(r["population"] for r in rows), sum(r["elderly"] for r in rows)
    if not (15e6 < p < 30e6 and 10 < share(e, p) < 50):
        raise ValueError(f"全國人口或老人比率不合理：{p}, {e}")
    write("population.csv", rows)
    set_nation({"population": p, "elderly": e, "elderly_share": share(e, p)}, ym_label(ym) + "底")
    return ym_label(ym) + "底"


def up_births(old):
    ym, d = newest(label_ym(old), vital_month)
    if not d:
        return None
    b, x = sum(v["births"] for v in d.values()), sum(v["deaths"] for v in d.values())
    if not (1000 < b < 40000 and 5000 < x < 60000):
        raise ValueError(f"全國出生或死亡數不合理：{b}, {x}")
    write("births.csv", [{"county": c, "births": v["births"], "deaths": v["deaths"]} for c, v in d.items()])
    set_nation({"births": b, "deaths": x}, ym_label(ym))
    return ym_label(ym)


def rate_rows(births, deaths, p0, p1):
    """粗率＝全年登記數 ÷ 年中人口（前一年底與當年底平均）× 1000。"""
    out = {}
    for c in list(COUNTIES) + ["全國"]:
        s = COUNTIES if c == "全國" else [c]
        mid = sum(p0[k] + p1[k] for k in s) / 2
        out[c] = (round(sum(births[k] for k in s) / mid * 1000, 2), round(sum(deaths[k] for k in s) / mid * 1000, 2))
    return out


def up_rates(old):
    y = NOW.year - 1
    if int(old[:4]) >= y:
        return None
    roc = y - 1911
    last = vital_month(f"{roc}12")  # 尚未公布會丟出 NoData
    months = [vital_month(f"{roc}{m:02d}") for m in range(1, 12)] + [last]
    prev = vital_month(f"{roc - 1}12")
    tot = lambda k: {c: sum(m[c][k] for m in months) for c in COUNTIES}
    r = rate_rows(tot("births"), tot("deaths"), {c: prev[c]["people"] for c in COUNTIES}, {c: last[c]["people"] for c in COUNTIES})
    write("rates.csv", [{"county": c, "birth_rate": r[c][0], "death_rate": r[c][1]} for c in COUNTIES])
    set_nation({"birth_rate": r["全國"][0], "death_rate": r["全國"][1]}, f"{y}年")
    return f"{y}年"


# ---------- 主計總處 ----------
def opendata_url(dataset, must):
    """向政府資料開放平臺查目前的下載網址，避免官方搬移檔案後失效。"""
    t = get(f"https://data.gov.tw/api/v2/rest/dataset/{dataset}").decode("utf-8")
    for u in re.findall(r'"resourceDownloadUrl"\s*:\s*"([^"]+)"', t):
        u = json.loads(f'"{u}"')
        if must in urllib.parse.unquote(u) and urllib.parse.urlparse(u).hostname == "ws.dgbas.gov.tw":
            return urllib.parse.quote(u, safe=":/%?=&")
    raise RuntimeError(f"資料集 {dataset} 找不到下載網址")


def parse_cpi(xml):
    d = {}
    for m in re.finditer(r"<Obs>\s*<Item>(.*?)</Item>\s*<TIME_PERIOD>(\d{4})M(\d{2})</TIME_PERIOD>\s*<FREQ>M</FREQ>\s*<TYPE>年增率\(%\)</TYPE>\s*<Item_VALUE>\s*([-\d.]+)\s*</Item_VALUE>", xml):
        d.setdefault(m[1].split("(指數基期")[0].strip(), {})[f"{m[2]}-{m[3]}"] = float(m[4])
    need = ["總指數", *MAJOR, *MINOR]
    lost = [k for k in need if k not in d]
    if lost:
        raise ValueError(f"物價檔缺少項目：{lost}")
    t = max(d["總指數"])
    month = [{"month": m, "cpi": f"{d['總指數'][m]:.2f}", "eatout": f"{d['17.外食費'][m]:.2f}"} for m in sorted(d["總指數"])[-36:]]
    item = [{"kind": k, "item": n, "yoy": f"{d[s][t]:.2f}"} for k, g in (("大類", MAJOR), ("細項", MINOR)) for s, n in g.items()]
    return t, month, item


def up_cpi(old):
    t, month, item = parse_cpi(get(opendata_url(6019, "pr0101a1m")).decode("utf-8-sig"))
    if abs(float(month[-1]["cpi"])) > 30:
        raise ValueError("通膨率不合理")
    before = read("cpi_month.csv")
    write("cpi_month.csv", month)  # 官方會回溯修正，每次都整份更新
    write("cpi_item.csv", item)
    new = f"{t[:4]}年{int(t[5:])}月"
    return new if new != old or before != read("cpi_month.csv") else None


def parse_core(xls):
    """主計總處「消費者物價指數(不含蔬果及能源)及其年增率」：每列一個民國年，欄位為 1 至 12 月。"""
    import xlrd
    for sheet in xlrd.open_workbook(file_contents=xls).sheets():
        grid = [sheet.row_values(i) for i in range(sheet.nrows)]
        title = sheet.name + "".join(str(c) for row in grid[:5] for c in row)
        head = next((i for i, row in enumerate(grid[:8]) if str(row[0]).strip() in ("民國年", "年")), None)
        if "年增率" not in title or head is None:
            continue
        cols = {m: j for m in range(1, 13) for j, c in enumerate(grid[head]) if str(c).strip() == f"{m}月"}
        out = []
        for row in grid[head + 1:]:
            if isinstance(row[0], float) and row[0] > 60:
                out += [{"month": f"{int(row[0]) + 1911}-{m:02d}", "core": f"{row[j]:.2f}"} for m, j in sorted(cols.items()) if isinstance(row[j], float)]
        if len(cols) == 12 and len(out) > 36:
            return out[-36:]
    book = xlrd.open_workbook(file_contents=xls)
    seen = [(sh.name, sh.nrows, sh.ncols, [sh.row_values(i) for i in [*range(min(6, sh.nrows)), *range(max(0, sh.nrows - 4), sh.nrows)]]) for sh in book.sheets()]
    raise ValueError(f"核心物價檔格式改變：{seen}")


def up_core(old):
    rows = parse_core(get("https://ws.dgbas.gov.tw/001/Upload/463/relfile/10315/2729/cpisplexvfe.xls"))
    if any(abs(float(r["core"])) > 30 for r in rows):
        raise ValueError("核心通膨率不合理")
    before = read("cpi_core.csv")
    write("cpi_core.csv", rows)
    t = rows[-1]["month"]
    new = f"{t[:4]}年{int(t[5:])}月"
    return new if new != old or before != rows else None


def parse_income(text):
    last = [r for r in csv.DictReader(io.StringIO(text)) if (r.get("年") or "").strip().isdigit()][-1]
    v = {k.replace("-元", ""): int(x) for k, x in last.items() if k.endswith("-元") and (x or "").strip()}
    lost = [c for c in COUNTIES if c not in v and c not in ("金門縣", "連江縣")]
    if lost or "臺灣地區" not in v:
        raise ValueError(f"所得檔缺少縣市：{lost}")
    return int(last["年"]), v


def up_income(old):
    y, v = parse_income(get(opendata_url(9418, "所得收入總計")).decode("utf-8-sig"))
    if y <= int(old[:4]):
        return None
    write("income.csv", [{"county": c, "income": v.get(c, "")} for c in COUNTIES])
    set_nation({"income": v["臺灣地區"]}, f"{y}年")
    return f"{y}年"


# ---------- 不動產資訊平台 ----------
def parse_housing(pdf):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        text = "\n".join(g.extract_text() or "" for g in p.pages)
    n = r"(-?\d+(?:\.\d+)?)"
    d = {}
    for m in re.finditer(rf"^(全國|\S{{2}}[縣市])\s*\*?\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s*$", text, re.M):
        d[m[1].replace("台", "臺")] = (float(m[5]), float(m[2]))
    q = re.search(r"(\d{3})\s*年第\s*(\S)\s*季\s*房價負擔能力", text)
    lost = [c for c in ["全國", *COUNTIES] if c not in d and c != "連江縣"]
    if lost or not q:
        raise ValueError(f"房價負擔 PDF 格式改變，缺少：{lost}")
    if any(not (1 < a < 50 and 5 < b < 200) for a, b in d.values()):
        raise ValueError("房價負擔數值不合理")
    return int(q[1]), int("０１２３４".find(q[2]) if q[2] in "１２３４" else q[2]), d


def housing_urls(tag):
    names = [f"{tag}房價負擔能力發布內容.pdf", f"{tag}房價負擔能力指標統計成果.pdf", f"{tag}房價負擔能力統計成果.pdf",
             f"{tag[:3]}年房價負擔能力第{tag[-1]}季發布內容(平台).pdf",
             f"{tag}負擔能力發布內容.pdf", f"(平台){tag}負擔能力發布內容.pdf", f"{tag}負擔能力發布內容(平台).pdf"]
    urls = [PIP + urllib.parse.quote(n) for n in names]
    try:
        html = get("https://pip.moi.gov.tw/Publicize/Info/E1050", tries=2).decode("utf-8", "ignore")
        for h in re.findall(r'href="([^"]+\.pdf)"', html):
            if tag in urllib.parse.unquote(h) and "負擔" in urllib.parse.unquote(h):
                u = urllib.parse.urljoin("https://pip.moi.gov.tw/", h)
                if urllib.parse.urlparse(u).hostname == "pip.moi.gov.tw":
                    urls.insert(0, urllib.parse.quote(u, safe=":/%()"))
    except Exception as e:
        print(f"::notice::不動產資訊平台目錄頁讀取失敗，改用檔名規則：{e}")
    return urls


def up_housing(old):
    m = re.search(r"(\d{4})年第(\d)季", old)
    have = int(m[1]) * 4 + int(m[2]) - 1
    k = NOW.year * 4 + (NOW.month - 1) // 3 - 1  # 上一季
    errors = []
    while k > have:
        y, q = k // 4, k % 4 + 1
        for u in housing_urls(f"{y - 1911}Q{q}"):
            try:
                pdf = get(u, tries=2)
            except NoData:
                continue
            except Exception as e:
                errors.append(str(e))
                continue
            if not pdf.startswith(b"%PDF"):
                if b"Request Rejected" in pdf:  # 網站防火牆擋下；其他網頁回應視為檔案尚未公布
                    errors.append("不動產資訊平台拒絕連線")
                continue
            ry, rq, d = parse_housing(pdf)
            if (ry + 1911, rq) != (y, q):
                raise ValueError(f"PDF 季別不符：{ry}Q{rq}")
            period = f"{y}年第{q}季"
            write("housing.csv", [{"county": c, "price_income": d[c][0] if c in d else "", "burden": d[c][1] if c in d else ""} for c in COUNTIES])
            set_nation({"price_income": d["全國"][0], "burden": d["全國"][1]}, period)
            return period
        k -= 1
    if errors:
        raise RuntimeError(errors[-1])
    return None


JOBS = {"population": up_population, "births": up_births, "rates": up_rates, "cpi": up_cpi, "core": up_core, "income": up_income, "housing": up_housing}


def main():
    log = {r["key"]: r for r in read("updates.csv")}
    failed = 0
    for key, fn in JOBS.items():
        r = log[key]
        keep = {p: p.read_bytes() for p in DATA.glob("*.csv")}
        try:
            new = fn(r["period"])
            if new:
                r.update(period=new, updated=TODAY)
            r.update(checked=TODAY, status="正常")
            print(f"{r['item']}：{'更新為 ' + new if new else '沒有新資料'}（{r['period']}）")
        except NoData:
            r.update(checked=TODAY, status="正常")
            print(f"{r['item']}：官方尚未公布新資料")
        except Exception as e:
            for p, b in keep.items():
                p.write_bytes(b)
            failed += 1
            r["status"] = "抓取失敗，沿用舊資料"
            print(f"::warning::{r['item']} 抓取失敗，沿用舊資料：{e}")
    write("updates.csv", list(log.values()))
    return 1 if failed == len(JOBS) else 0


if __name__ == "__main__":
    sys.exit(main())
