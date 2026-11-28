import json
import time
import datetime
import requests
import yfinance as yf

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

INDUSTRY_MAP = {
    "01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維",
    "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷", "09": "造紙工業",
    "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造",
    "15": "航運業", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨",
    "19": "綜合", "20": "其他", "21": "化學工業", "22": "生技醫療業",
    "23": "油電燃氣業", "24": "半導體業", "25": "電腦及週邊設備業", "26": "光電業",
    "27": "通信網路業", "28": "電子零組件業", "29": "電子通路業", "30": "資訊服務業",
    "31": "其他電子業", "32": "文化創意業", "33": "農業科技", "34": "電子商務",
    "35": "綠能環保", "36": "數位雲端", "37": "運動休閒", "38": "居家生活"
}

def parse_int(val):
    try:
        return int(str(val).replace(",", "").strip())
    except:
        return 0

def get_us_indices():
    symbols = [
        ("^DJI", "道瓊工業指數"),
        ("^IXIC", "那斯達克綜合"),
        ("^SOX", "費城半導體"),
        ("^NDX", "那斯達克100")
    ]
    results = []
    for sym, name in symbols:
        try:
            hist = yf.Ticker(sym).history(period="5d")
            if len(hist) >= 2:
                latest = hist.iloc[-1]
                prev = hist.iloc[-2]
                close = round(float(latest["Close"]), 2)
                change = round(close - float(prev["Close"]), 2)
                pct = round((change / float(prev["Close"])) * 100, 2)
                date_str = hist.index[-1].strftime("%Y-%m-%d")
                results.append({
                    "symbol": sym, "name": name, "close": close,
                    "change": change, "pct": pct, "date": date_str
                })
        except Exception as e:
            print(f"Error fetching {sym}: {e}")
    return results

def get_3mo_series(symbol, decimals=2):
    try:
        hist = yf.Ticker(symbol).history(period="3mo")
        dates = [d.strftime("%Y-%m-%d") for d in hist.index]
        values = [round(float(v), decimals) for v in hist["Close"]]
        latest = values[-1] if values else None
        prev = values[-2] if len(values) >= 2 else latest
        change = round(latest - prev, decimals) if latest is not None else 0
        pct = round((change / prev) * 100, 2) if prev else 0
        return {"latest": latest, "change": change, "pct": pct, "dates": dates, "values": values}
    except Exception as e:
        print(f"Error fetching {symbol}: {e}")
        return {"latest": None, "change": 0, "pct": 0, "dates": [], "values": []}

def get_stock_industry_map():
    mapping = {}
    try:
        url = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
        res = requests.get(url, headers=HEADERS, timeout=15)
        for item in res.json():
            code = item.get("公司代號", "").strip()
            ind_code = item.get("產業別", "").strip()
            if code:
                mapping[code] = INDUSTRY_MAP.get(ind_code, "其他/ETF")
    except Exception as e:
        print(f"Error fetching industry map: {e}")
    return mapping

def build_top10(stats_dict, stock_names):
    result = {}
    for key in ["foreign", "trust", "total"]:
        sorted_items = sorted(stats_dict[key].items(), key=lambda x: x[1], reverse=True)
        top_buy = [{"code": c, "name": stock_names[c], "lots": round(v)} for c, v in sorted_items[:10] if v > 0]
        top_sell = [{"code": c, "name": stock_names[c], "lots": round(v)} for c, v in sorted_items[-10:][::-1] if v < 0]
        result[key] = {"buy": top_buy, "sell": top_sell}
    return result

def fetch_twse_margin(date_yyyymmdd):
    """抓取上市融資融券增減(張)"""
    margin_map = {}
    url = f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={date_yyyymmdd}&selectType=ALL&response=json"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15).json()
        if res.get("stat") == "OK":
            for tbl in res.get("tables", []):
                data = tbl.get("data", [])
                if data and len(data[0]) >= 13 and len(str(data[0][0]).strip()) >= 4:
                    for row in data:
                        code = str(row[0]).strip()
                        m_diff = parse_int(row[6]) - parse_int(row[5])
                        s_diff = parse_int(row[12]) - parse_int(row[11])
                        margin_map[code] = (m_diff, s_diff)
                    break
    except Exception as e:
        print(f"TWSE margin error {date_yyyymmdd}: {e}")
    return margin_map

def fetch_tpex_inst(d_obj):
    """抓取上櫃三大法人買賣超(張)"""
    res_map = {}
    date_slash = d_obj.strftime("%Y/%m/%d")
    url = f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={date_slash}&response=json"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15).json()
        rows = []
        if res.get("tables") and res["tables"][0].get("data"):
            rows = res["tables"][0]["data"]
        elif res.get("aaData"):
            rows = res["aaData"]
        for row in rows:
            if len(row) < 20:
                continue
            code = str(row[0]).strip()
            name = str(row[1]).strip()
            f_net = round(parse_int(row[4]) / 1000.0)
            t_net = round(parse_int(row[13]) / 1000.0)
            tot_net = round(parse_int(row[22]) / 1000.0) if len(row) > 22 else round(parse_int(row[-1]) / 1000.0)
            res_map[code] = (name, f_net, t_net, tot_net)
    except Exception as e:
        print(f"TPEx inst error {date_slash}: {e}")
    return res_map

def fetch_tpex_margin(d_obj):
    """抓取上櫃融資融券增減(張)"""
    margin_map = {}
    date_slash = d_obj.strftime("%Y/%m/%d")
    url = f"https://www.tpex.org.tw/www/zh-tw/margin/balance?date={date_slash}&response=json"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15).json()
        rows = []
        if res.get("tables") and res["tables"][0].get("data"):
            rows = res["tables"][0]["data"]
        elif res.get("aaData"):
            rows = res["aaData"]
        for row in rows:
            if len(row) < 15:
                continue
            code = str(row[0]).strip()
            # 欄位: 2前資餘額, 6資餘額, 10前券餘額, 14券餘額
            m_diff = parse_int(row[6]) - parse_int(row[2])
            s_diff = parse_int(row[14]) - parse_int(row[10])
            margin_map[code] = (m_diff, s_diff)
    except Exception as e:
        print(f"TPEx margin error {date_slash}: {e}")
    return margin_map

def get_market_data():
    ind_map = get_stock_industry_map()
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    today = datetime.datetime.now(tz_tw)

    # 往前抓取最近 10 個有效交易日 (上市法人 + 上市資券 + 上櫃法人 + 上櫃資券)
    valid_days = []  # list of (d_obj, date_str, twse_inst_raw)
    stocks_db = {}   # code -> {"n": name, "m": "上市"/"上櫃", "d": [[date, f, t, tot, marg, short], ...]}

    for i in range(25):
        if len(valid_days) >= 10:
            break
        d = today - datetime.timedelta(days=i)
        ymd = d.strftime("%Y%m%d")
        d_str = d.strftime("%Y-%m-%d")

        url = f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=ALLBUT0999&response=json"
        try:
            res = requests.get(url, headers=HEADERS, timeout=15).json()
            if res.get("stat") == "OK" and res.get("data"):
                raw_twse = res["data"]
                valid_days.append((d, d_str, raw_twse))

                # 抓同日上市資券 + 上櫃法人與資券
                time.sleep(1.0)
                twse_m = fetch_twse_margin(ymd)
                time.sleep(0.8)
                tpex_i = fetch_tpex_inst(d)
                time.sleep(0.8)
                tpex_m = fetch_tpex_margin(d)

                # 寫入上市個股 10 日資料
                for row in raw_twse:
                    code = row[0].strip()
                    name = row[1].strip()
                    f_net = round(parse_int(row[4]) / 1000.0)
                    t_net = round(parse_int(row[10]) / 1000.0)
                    tot_net = round(parse_int(row[18]) / 1000.0)
                    m_diff, s_diff = twse_m.get(code, (0, 0))
                    if code not in stocks_db:
                        stocks_db[code] = {"n": name, "m": "上市", "d": []}
                    stocks_db[code]["d"].append([d_str, f_net, t_net, tot_net, m_diff, s_diff])

                # 寫入上櫃個股 10 日資料
                all_tpex_codes = set(tpex_i.keys()) | set(tpex_m.keys())
                for code in all_tpex_codes:
                    name, f_net, t_net, tot_net = tpex_i.get(code, (code, 0, 0, 0))
                    m_diff, s_diff = tpex_m.get(code, (0, 0))
                    if code not in stocks_db:
                        stocks_db[code] = {"n": name, "m": "上櫃", "d": []}
                    elif stocks_db[code]["n"] == code and name != code:
                        stocks_db[code]["n"] = name
                    stocks_db[code]["d"].append([d_str, f_net, t_net, tot_net, m_diff, s_diff])
        except Exception as e:
            print(f"Day {d_str} error: {e}")
        time.sleep(1.0)

    if not valid_days:
        empty_inst = {"date": "暫無資料", "date_range_5d": "暫無資料", "sectors": {}, "daily_top_stocks": [], "top_stocks_5d": {}}
        return empty_inst, {"updated_days": [], "stocks": {}}

    latest_date = valid_days[0][1]
    latest_raw = valid_days[0][2]
    days_5 = valid_days[:5]
    oldest_5_date = days_5[-1][1]

    # 1. 前一日各類股買賣超統計
    sector_stats = {"foreign": {}, "trust": {}, "total": {}}
    for row in latest_raw:
        code = row[0].strip()
        if len(code) != 4:
            continue
        sector = ind_map.get(code)
        if not sector:
            continue
        sector_stats["foreign"][sector] = sector_stats["foreign"].get(sector, 0) + parse_int(row[4]) / 1000.0
        sector_stats["trust"][sector] = sector_stats["trust"].get(sector, 0) + parse_int(row[10]) / 1000.0
        sector_stats["total"][sector] = sector_stats["total"].get(sector, 0) + parse_int(row[18]) / 1000.0

    result_sectors = {}
    for key in ["foreign", "trust", "total"]:
        sorted_items = sorted(sector_stats[key].items(), key=lambda x: x[1], reverse=True)
        top_buy = [{"sector": k, "lots": round(v)} for k, v in sorted_items[:6] if v > 0]
        top_sell = [{"sector": k, "lots": round(v)} for k, v in sorted_items[-6:][::-1] if v < 0]
        result_sectors[key] = {"buy": top_buy, "sell": top_sell}

    # 2. 近五日逐日 + 累計個股排行 (上市個股，排除 ETF)
    stock_names = {}
    cum_stats = {"foreign": {}, "trust": {}, "total": {}}
    daily_top_stocks = []

    for _, d_str, raw_data in days_5:
        day_stats = {"foreign": {}, "trust": {}, "total": {}}
        for row in raw_data:
            code = row[0].strip()
            name = row[1].strip()
            if len(code) != 4 or code.startswith("00"):
                continue
            stock_names[code] = name
            f_net = parse_int(row[4]) / 1000.0
            t_net = parse_int(row[10]) / 1000.0
            tot_net = parse_int(row[18]) / 1000.0

            day_stats["foreign"][code] = f_net
            day_stats["trust"][code] = t_net
            day_stats["total"][code] = tot_net

            cum_stats["foreign"][code] = cum_stats["foreign"].get(code, 0) + f_net
            cum_stats["trust"][code] = cum_stats["trust"].get(code, 0) + t_net
            cum_stats["total"][code] = cum_stats["total"].get(code, 0) + tot_net

        daily_top_stocks.append({"date": d_str, "data": build_top10(day_stats, stock_names)})

    inst_summary = {
        "date": latest_date,
        "date_range_5d": f"{oldest_5_date} ～ {latest_date}",
        "sectors": result_sectors,
        "daily_top_stocks": daily_top_stocks,
        "top_stocks_5d": build_top10(cum_stats, stock_names)
    }

    stocks_payload = {
        "days": [d[1] for d in valid_days],
        "stocks": stocks_db
    }
    return inst_summary, stocks_payload

def main():
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    now_str = datetime.datetime.now(tz_tw).strftime("%Y-%m-%d %H:%M")

    twd_fx = get_3mo_series("TWD=X", decimals=3)
    vix = get_3mo_series("^VIX", decimals=2)
    inst_summary, stocks_payload = get_market_data()

    data = {
        "updated_at": now_str,
        "us_indices": get_us_indices(),
        "twd_fx": twd_fx,
        "vix": vix,
        "institutional": inst_summary
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    with open("stocks_10d.json", "w", encoding="utf-8") as f:
        json.dump(stocks_payload, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Updated successfully! Total stocks in 10d DB: {len(stocks_payload['stocks'])}")

if __name__ == "__main__":
    main()
