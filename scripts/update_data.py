"""抓取官方最新統計，寫入 data/*.csv。每個來源各自獨立：失敗時沿用舊資料，不寫入推估值。

來源
  人口、老人人口、出生、死亡：內政部戶政司開放資料 API（ODRP014、ODRP061）
  物價：主計總處消費者物價基本分類指數（政府資料開放平臺 6019）
  每戶年所得：主計總處家庭收支調查（政府資料開放平臺 9418）
  房價負擔：內政部不動產資訊平台，每季 PDF
  平均壽命：內政部縣市別簡易生命表
  主要死因：衛生福利部死因統計 138 分類（政府資料開放平臺 46077）
  失業率：主計總處人力資源調查縣市別失業率（政府資料開放平臺 6640）
"""
import base64, csv, html, io, json, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET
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


DEAD = set()  # 這次執行中連不上的主機，不再重試，以免整個流程卡住


def get(url, tries=3):
    err, host = None, urllib.parse.urlparse(url).hostname
    if host in DEAD:
        raise RuntimeError(f"{host} 連不上")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NoData(url)
            err = e
        except Exception as e:
            err = e
            print(f"  {host} 第 {i + 1} 次連線失敗：{e!r}", flush=True)
        if i + 1 < tries:
            time.sleep(5 * (i + 1))
    if not isinstance(err, urllib.error.HTTPError):
        DEAD.add(host)
    raise RuntimeError(f"讀取失敗 {url}：{err!r}")


def set_nation(values, period):
    rows = {r["key"]: r for r in read("nation.csv")}
    for k, v in values.items():
        rows[k] = {"key": k, "value": v, "period": period}
    write("nation.csv", list(rows.values()))


def upsert(name, keys, rows):
    """依 keys 更新或新增歷年資料；空白欄位不會蓋掉舊值。"""
    out = {tuple(r[k] for k in keys): r for r in read(name)}
    fields = list(next(iter(out.values())))
    for r in rows:
        k = tuple(str(r[x]) for x in keys)
        old = out.setdefault(k, dict.fromkeys(fields, ""))
        old.update({f: str(v) for f, v in r.items() if v not in ("", None)})
    order = {c: i for i, c in enumerate(["全國", *COUNTIES])}
    write(name, sorted(out.values(), key=lambda r: (r[keys[0]], order.get(r.get("county"), 0))))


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


AGE_KEY = re.compile(r"people_age_(\d{3})(?:up)?_([mf])$")


def age_rows(rows):
    """各縣市五歲年齡組人口；100 歲以上併為一組。"""
    out = {}
    for r in rows:
        c = r["site_id"][:3].replace("台", "臺")
        for k in r:
            m = AGE_KEY.match(k)
            if m:
                g = out.setdefault((c, min(int(m[1]) // 5 * 5, 100)), {"m": 0, "f": 0})
                g[m[2]] += num(r, k)
    if len(out) != 21 * len(COUNTIES):
        raise ValueError(f"年齡組數不符：{len(out)}")
    return [{"county": c, "age": a, "male": out[c, a]["m"], "female": out[c, a]["f"]} for c in COUNTIES for a in range(0, 101, 5)]


def population(ym):
    rows = ris("ODRP014", ym)
    missing = [k for k in OLD_KEYS if k not in rows[0]]
    if missing:
        raise ValueError(f"欄位改名：{missing[:3]}")
    d = by_county(rows, {"people": lambda r: num(r, "people_total"), "elderly": lambda r: sum(num(r, k) for k in OLD_KEYS)})
    ages = age_rows(rows)
    if sum(a["male"] + a["female"] for a in ages) != sum(v["people"] for v in d.values()):
        raise ValueError("各年齡人口加總與總人口不符")
    return d, ages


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
    redo = "推算" in old or not (DATA / "age.csv").exists()
    ym, got = newest(back(label_ym(old)) if redo else label_ym(old), population)
    if not got:
        return None
    d, ages = got
    share = lambda e, p: round(e / p * 100, 2)
    rows = [{"county": c, "population": v["people"], "elderly": v["elderly"], "elderly_share": share(v["elderly"], v["people"])} for c, v in d.items()]
    p, e = sum(r["population"] for r in rows), sum(r["elderly"] for r in rows)
    if not (15e6 < p < 30e6 and 10 < share(e, p) < 50):
        raise ValueError(f"全國人口或老人比率不合理：{p}, {e}")
    write("population.csv", rows)
    write("age.csv", ages)
    if ym.endswith("12"):
        y = int(ym[:-2]) + 1911
        upsert("history.csv", ["year", "county"], [{"year": y, "county": "全國", "population": p, "elderly_share": f"{share(e, p):.2f}"}]
               + [{"year": y, "county": r["county"], "population": r["population"], "elderly_share": f"{r['elderly_share']:.2f}"} for r in rows])
    set_nation({"population": p, "elderly": e, "elderly_share": share(e, p)}, ym_label(ym) + "底")
    return ym_label(ym) + "底"


def fill_elderly():
    """歷年老人比率有空白的年份，向戶政司抓該年 12 月底資料補上。人口數須與既有數字相符才寫入。"""
    hist = read("history.csv")
    for y in sorted({r["year"] for r in hist if r["population"] and not r["elderly_share"]}):
        d, _ = population(f"{int(y) - 1911}12")
        d["全國"] = {k: sum(v[k] for v in d.values()) for k in ("people", "elderly")}
        new = {c: f"{v['elderly'] / v['people'] * 100:.2f}" for c, v in d.items()}
        for r in hist:
            if r["year"] != y:
                continue
            c = r["county"]
            if abs(int(r["population"]) - d[c]["people"]) > d[c]["people"] * 0.001:
                raise ValueError(f"{y} 年{c}人口不符：{r['population']} / {d[c]['people']}")
            if r["elderly_share"] and abs(float(r["elderly_share"]) - float(new[c])) > 0.02:
                raise ValueError(f"{y} 年{c}老人比率不符：{r['elderly_share']} / {new[c]}")
        upsert("history.csv", ["year", "county"], [{"year": y, "county": c, "elderly_share": s} for c, s in new.items()])
        print(f"歷年老人比率：已補上 {y} 年", flush=True)


def up_births(old):
    redo = any(not r["deaths"] for r in read("births.csv"))
    ym, d = newest(back(label_ym(old)) if redo else label_ym(old), vital_month)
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
    upsert("history.csv", ["year", "county"], [{"year": y, "county": c, "birth_rate": f"{r[c][0]:.2f}", "death_rate": f"{r[c][1]:.2f}",
           "population": sum(last[k]["people"] for k in (COUNTIES if c == "全國" else [c]))} for c in ["全國", *COUNTIES]])
    set_nation({"birth_rate": r["全國"][0], "death_rate": r["全國"][1]}, f"{y}年")
    return f"{y}年"


# ---------- 主計總處 ----------
def opendata_url(dataset, must="", host="ws.dgbas.gov.tw"):
    """向政府資料開放平臺查目前的下載網址，避免官方搬移檔案後失效。"""
    t = get(f"https://data.gov.tw/api/v2/rest/dataset/{dataset}").decode("utf-8")
    for u in re.findall(r'"resourceDownloadUrl"\s*:\s*"([^"]+)"', t):
        u = json.loads(f'"{u}"')
        if must in urllib.parse.unquote(u) and urllib.parse.urlparse(u).hostname == host:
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
            upsert("housing_history.csv", ["quarter", "county"], [{"quarter": f"{y}Q{q}", "county": c, "price_income": f"{a:.2f}", "burden": f"{b:.2f}"} for c, (a, b) in d.items()])
            set_nation({"price_income": d["全國"][0], "burden": d["全國"][1]}, period)
            return period
        k -= 1
    if errors:
        raise RuntimeError(errors[-1])
    return None


# ---------- 失業率 ----------
def parse_unemployment(xml):
    out = []
    for row in ET.fromstring(xml):
        cell = {e.tag: (e.text or "").strip() for e in row}
        t = next((v for k, v in cell.items() if k.startswith("年月別")), "")
        m = re.match(r"(\d{4})(Jan)?", t)
        if not m or int(m[1]) < 2015 or "July" in t:
            continue
        got = {}
        for k, v in cell.items():
            c = "全國" if k.startswith("臺灣地區") else k.split("_")[0].replace("台", "臺")
            if v and (c == "全國" or c in COUNTIES):
                got[c] = float(v)
        if got:
            out.append((m[1] + ("上半年" if m[2] else ""), got))
    full = {p for p, _ in out if len(p) == 4}
    out = [(p, g) for p, g in out if len(p) == 4 or p[:4] not in full]  # 有全年數字就不留上半年
    if len(out) < 10 or any(len(g) != 21 or not all(0 < v < 20 for v in g.values()) for _, g in out):
        raise ValueError("失業率檔格式改變")
    return out


def up_unemployment(old):
    d = parse_unemployment(get(opendata_url(6640, "mp0101")).decode("utf-8-sig"))
    p, g = d[-1]
    if p[:4] < old[:4]:
        raise ValueError(f"失業率檔期別倒退：{p}")
    before = read("unemployment.csv")
    write("unemployment.csv", [{"period": q, "county": c, "rate": f"{v[c]:.1f}"} for q, v in d for c in ["全國", *COUNTIES] if c in v])
    label = p if "上半年" in p else p + "年"
    label = label.replace("上半年", "年上半年")
    set_nation({"unemployment": g["全國"]}, label)
    return label if label != old or before != read("unemployment.csv") else None


# ---------- 平均壽命 ----------
def ods_tables(blob):
    ns = {"t": "urn:oasis:names:tc:opendocument:xmlns:table:1.0"}
    T = "{%s}" % ns["t"]
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(blob)).read("content.xml"))
    for tab in root.iter(T + "table"):
        rows = []
        for r in tab.iter(T + "table-row"):
            row = []
            for c in r:
                if c.tag in (T + "table-cell", T + "covered-table-cell"):
                    row += ["".join(c.itertext()).strip()] * min(int(c.get(T + "number-columns-repeated", 1)), 40)
            rows.append(row)
        yield tab.get(T + "name", ""), rows


def parse_life(blob):
    """一張工作表內，各縣市的生命表左右並排，每表 7 欄，最後一欄是平均餘命。讀 0 歲那一列。"""
    out = {}
    for _, rows in ods_tables(blob):
        starts, sex = {}, {}
        for row in rows:
            for i, cell in enumerate(row):
                x = re.sub(r"\s", "", cell).replace("台", "臺")
                if re.match(r"表\d+.*生命表$", x):
                    sex.pop(i, None)
                    starts[i] = None if "不含" in x else next((c for c in ["全國", *COUNTIES] if c in x), None)
            for i, area in starts.items():
                v = [re.sub(r"[\s,]", "", c) for c in row[i:i + 7]]
                if not area or len(v) < 7:
                    continue
                for k, w in (("全體", "total"), ("男性", "male"), ("女性", "female")):
                    if v[0].startswith(k):
                        sex[i] = w
                if v[0] in ("0", "0歲", "０") and i in sex and re.fullmatch(r"\d+(\.\d+)?", v[6]) and 60 < float(v[6]) < 95:
                    out.setdefault(area, {}).setdefault(sex[i], float(v[6]))
    ok = {c: v for c, v in out.items() if len(v) == 3 and v["male"] < v["total"] < v["female"]}
    lost = [c for c in COUNTIES if c not in ok and c not in ("金門縣", "連江縣")]
    if lost:
        raise ValueError(f"生命表格式改變，缺少：{lost}")
    return ok


def up_life(old):
    page = get("https://www.moi.gov.tw/cl.aspx?n=3107").decode("utf-8", "ignore")
    found = {}
    for h in re.findall(r'href="([^"]*Download\.ashx[^"]*)"', page):
        u = urllib.parse.urljoin("https://www.moi.gov.tw/", html.unescape(h))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
        if urllib.parse.urlparse(u).hostname != "ws.moi.gov.tw" or "n" not in q:
            continue
        name = base64.b64decode(q["n"][0].replace(" ", "+")).decode("utf-8", "ignore")
        m = re.match(r"(\d{3})年", name)
        if m and name.endswith(".ods") and "生命表" in name and "全國" not in name:
            found[int(m[1]) + 1911] = u
    if not found:
        raise ValueError("找不到縣市別生命表檔案")
    y = max(found)
    if y <= int(old[:4]):
        return None
    blob = get(found[y])
    try:
        d = parse_life(blob)
    except ValueError:
        for i, (name, rows) in enumerate(ods_tables(blob)):
            print(f"  工作表 {name}：{rows[:9] if i < 3 else rows[:2]}（{len(rows)} 列）"[:900])
        raise
    last = {r["county"]: r["total"] for r in read("life.csv")}
    if any(last.get(c) and abs(v["total"] - float(last[c])) > 3 for c, v in d.items()):
        raise ValueError("平均壽命與前一年差距過大")
    write("life.csv", [{"county": c, **{k: f"{d[c][k]:.2f}" if c in d else "" for k in ("total", "male", "female")}} for c in COUNTIES])
    if "全國" in d:
        upsert("life_history.csv", ["year"], [{"year": y, **{k: f"{v:.2f}" for k, v in d["全國"].items()}}])
        set_nation({"life": f"{d['全國']['total']:.2f}"}, f"{y}年")
    return f"{y}年"


# ---------- 主要死因 ----------
CAUSES = {"惡性腫瘤（癌症）": range(7, 44), "心臟疾病": range(61, 76), "肺炎": [84], "腦血管疾病": range(76, 80), "糖尿病": [47],
          "高血壓性疾病": [59, 60], "事故傷害": range(121, 131), "腎炎及腎病變": range(103, 107), "慢性下呼吸道疾病": range(87, 90),
          "自殺": [131], "衰老": [118], "慢性肝病及肝硬化": [96], "失智症": [50], "敗血症": [3], "COVID-19": [136]}
CAUSE_COUNTY = dict(zip("01 03 05 07 11 12 22 31 32 33 34 35 37 38 39 40 43 44 45 46 90 91".split(),
                        "臺北市 臺中市 臺南市 高雄市 基隆市 新竹市 嘉義市 新北市 桃園市 新竹縣 宜蘭縣 苗栗縣 彰化縣 南投縣 雲林縣 嘉義縣 屏東縣 澎湖縣 花蓮縣 臺東縣 金門縣 連江縣".split()))


def parse_causes(blob, since=2016):
    group = {n: g for g, codes in CAUSES.items() for n in codes}
    z, out = zipfile.ZipFile(io.BytesIO(blob)), []
    years = sorted(int(m[1]) for n in z.namelist() if (m := re.search(r"opendata(\d+)\.csv$", n)))
    names = {int(m[1]): n for n in z.namelist() if (m := re.search(r"opendata(\d+)\.csv$", n))}
    for y in years:
        if y + 1911 < since:
            continue
        d = {}
        for r in csv.DictReader(io.StringIO(z.read(names[y]).decode("utf-8-sig"))):
            for c in ("全國", CAUSE_COUNTY[r["county"]]):
                for g in ("所有死因", group.get(int(r["cause"]))):
                    if g:
                        d[c, g] = d.get((c, g), 0) + int(r["N"])
        if not 100000 < d["全國", "所有死因"] < 400000:
            raise ValueError(f"{y} 年死亡人數不合理")
        out += [{"year": y + 1911, "county": c, "cause": g, "deaths": d.get((c, g), 0)} for c in ["全國", *COUNTIES] for g in ["所有死因", *CAUSES]]
    return out


def up_causes(old):
    if NOW.year - 1 <= int(old[:4]):
        return None
    rows = parse_causes(get(opendata_url(46077, host="www.mohw.gov.tw")))
    y = rows[-1]["year"]
    if y <= int(old[:4]):
        return None
    write("causes.csv", rows)
    return f"{y}年"


JOBS = {"population": up_population, "births": up_births, "rates": up_rates, "cpi": up_cpi, "income": up_income, "housing": up_housing,
        "unemployment": up_unemployment, "life": up_life, "causes": up_causes}


def main():
    log = {r["key"]: r for r in read("updates.csv")}
    failed = 0
    for key, fn in JOBS.items():
        r = log[key]
        print(f"[{datetime.now(TAIPEI):%H:%M:%S}] {r['item']}", flush=True)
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
    try:
        fill_elderly()
    except Exception as e:
        print(f"::warning::歷年老人比率尚未補齊：{e}")
    return 1 if failed == len(JOBS) else 0


if __name__ == "__main__":
    sys.exit(main())
