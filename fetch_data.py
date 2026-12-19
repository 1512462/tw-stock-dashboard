import os
import io
import csv
import json
import time
import socket
import argparse
import datetime
import requests
import urllib3
import yfinance as yf

# 強制使用 IPv4，避免 GitHub Actions 連線台灣官方網站時因 IPv6 報錯 (Errno 101)
urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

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

def parse_float(val):
    try:
        return float(str(val).replace(",", "").strip())
    except:
        return None

def get_us_indices_and_charts():
    symbols = [
        ("^DJI", "道瓊工業指數"),
        ("^IXIC", "那斯達克綜合"),
        ("^SOX", "費城半導體"),
        ("^NDX", "那斯達克100")
    ]
    summary_results = []
    charts_results = []

    for sym, name in symbols:
        try:
            hist = yf.Ticker(sym).history(period="2y")
            if len(hist) >= 2:
                closes = hist["Close"]
                vols = hist["Volume"].fillna(0)
                latest = float(closes.iloc[-1])
                prev = float(closes.iloc[-2])
                change = round(latest - prev, 2)
                pct = round((change / prev) * 100, 2)
                date_str = hist.index[-1].strftime("%Y-%m-%d")

                summary_results.append({
                    "symbol": sym, "name": name, "close": round(latest, 2),
                    "change": change, "pct": pct, "date": date_str
                })

                tail_n = 250
                sub = hist.iloc[-tail_n:]
                dates = [d.strftime("%Y-%m-%d") for d in sub.index]
                ohlc = [
                    [round(float(r["Open"]), 2), round(float(r["Close"]), 2),
                     round(float(r["Low"]), 2), round(float(r["High"]), 2)]
                    for _, r in sub.iterrows()
                ]
                vol_list = [int(v) for v in vols.iloc[-tail_n:]]
                mv5_series = vols.rolling(window=5).mean().iloc[-tail_n:]
                mv5_list = [round(float(v)) if v == v else None for v in mv5_series]

                def get_ma(win):
                    s = closes.rolling(window=win).mean().iloc[-tail_n:]
                    return [round(float(v), 2) if v == v else None for v in s]

                charts_results.append({
                    "symbol": sym, "name": name, "latest": round(latest, 2),
                    "change": change, "pct": pct, "date": date_str,
                    "dates": dates, "ohlc": ohlc,
                    "volumes": vol_list, "mv5": mv5_list,
                    "ma5": get_ma(5), "ma10": get_ma(10), "ma20": get_ma(20),
                    "ma60": get_ma(60), "ma120": get_ma(120), "ma180": get_ma(180)
                })
        except Exception as e:
            print(f"Error fetching {sym}: {e}")

    return summary_results, charts_results


def get_tw_indices_and_charts():
    """抓取台股加權指數 (TAIEX) 與櫃買指數 (TPEx) 近 250 日 K 線、均線與成交金額 (億元)"""
    targets = [
        ("TAIEX", "^TWII", "集中市場加權指數"),
        ("TPEx", "^TWOII", "櫃買市場加權指數")
    ]
    summary_results = []
    charts_results = []

    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    start_str = (datetime.datetime.now(tz_tw) - datetime.timedelta(days=620)).strftime("%Y-%m-%d")

    for fm_id, yf_sym, name in targets:
        rows = []
        try:
            url = f"https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockPrice&data_id={fm_id}&start_date={start_str}"
            res = requests.get(url, headers=HEADERS, timeout=20).json()
            for r in res.get("data", []):
                if r.get("open", 0) > 0 and r.get("close", 0) > 0:
                    rows.append({
                        "date": r["date"],
                        "open": round(float(r["open"]), 2),
                        "close": round(float(r["close"]), 2),
                        "low": round(float(r["min"]), 2),
                        "high": round(float(r["max"]), 2),
                        "amount": round(float(r.get("Trading_money", 0)) / 1e8, 2)
                    })
        except Exception as e:
            print(f"FinMind {fm_id} error: {e}")

        # 若 FinMind 暫無資料，自動改用 Yahoo Finance 備援
        if len(rows) < 2:
            try:
                hist = yf.Ticker(yf_sym).history(period="2y")
                for d, r in hist.iterrows():
                    if r["Open"] > 0 and r["Close"] > 0:
                        rows.append({
                            "date": d.strftime("%Y-%m-%d"),
                            "open": round(float(r["Open"]), 2),
                            "close": round(float(r["Close"]), 2),
                            "low": round(float(r["Low"]), 2),
                            "high": round(float(r["High"]), 2),
                            "amount": 0.0
                        })
            except Exception as e:
                print(f"Yahoo fallback {yf_sym} error: {e}")

        if len(rows) < 2:
            continue

        latest = rows[-1]
        prev = rows[-2]
        change = round(latest["close"] - prev["close"], 2)
        pct = round((change / prev["close"]) * 100, 2)

        summary_results.append({
            "symbol": fm_id, "name": name, "close": latest["close"],
            "change": change, "pct": pct, "date": latest["date"],
            "amount": latest["amount"]
        })

        closes = [r["close"] for r in rows]
        amounts = [r["amount"] for r in rows]

        def calc_ma(arr, win):
            out = []
            for i in range(len(arr)):
                if i < win - 1:
                    out.append(None)
                else:
                    out.append(round(sum(arr[i - win + 1:i + 1]) / win, 2))
            return out

        tail_n = 250
        sub = rows[-tail_n:]
        start_idx = max(0, len(rows) - tail_n)

        charts_results.append({
            "symbol": fm_id, "name": name, "latest": latest["close"],
            "change": change, "pct": pct, "date": latest["date"],
            "latest_amount": latest["amount"],
            "dates": [r["date"] for r in sub],
            "ohlc": [[r["open"], r["close"], r["low"], r["high"]] for r in sub],
            "amounts": [r["amount"] for r in sub],
            "mv5": calc_ma(amounts, 5)[start_idx:],
            "ma5": calc_ma(closes, 5)[start_idx:],
            "ma10": calc_ma(closes, 10)[start_idx:],
            "ma20": calc_ma(closes, 20)[start_idx:],
            "ma60": calc_ma(closes, 60)[start_idx:],
            "ma120": calc_ma(closes, 120)[start_idx:],
            "ma180": calc_ma(closes, 180)[start_idx:]
        })

    return summary_results, charts_results

def get_3mo_series(symbol, decimals=2):
    try:
        hist = yf.Ticker(symbol).history(period="3mo")
        dates = [d.strftime("%Y-%m-%d") for d in hist.index]
        values = [round(float(v), decimals) for v in hist["Close"]]
        ohlc = [
            [
                round(float(r["Open"]), decimals),
                round(float(r["Close"]), decimals),
                round(float(r["Low"]), decimals),
                round(float(r["High"]), decimals)
            ]
            for _, r in hist.iterrows()
        ]
        latest = values[-1] if values else None
        prev = values[-2] if len(values) >= 2 else latest
        change = round(latest - prev, decimals) if latest is not None else 0
        pct = round((change / prev) * 100, 2) if prev else 0
        return {
            "latest": latest, "change": change, "pct": pct,
            "dates": dates, "values": values, "ohlc": ohlc
        }
    except Exception as e:
        print(f"Error fetching {symbol}: {e}")
        return {"latest": None, "change": 0, "pct": 0, "dates": [], "values": [], "ohlc": []}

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

def fetch_foreign_day(d_obj):
    ymd = d_obj.strftime("%Y%m%d")
    d_slash = d_obj.strftime("%Y/%m/%d")
    d_str = d_obj.strftime("%Y-%m-%d")

    twse_buy = twse_sell = twse_net = 0.0
    tpex_buy = tpex_sell = tpex_net = 0.0

    try:
        url = f"https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={ymd}&response=json"
        res = requests.get(url, headers=HEADERS, timeout=15).json()
        if res.get("stat") != "OK" or not res.get("data"):
            return None
        for row in res["data"]:
            label = str(row[0]).strip()
            if "外資" in label:
                twse_buy += parse_int(row[1]) / 1e8
                twse_sell += parse_int(row[2]) / 1e8
                twse_net += parse_int(row[3]) / 1e8
    except Exception:
        return None

    try:
        url = f"https://www.tpex.org.tw/www/zh-tw/insti/summary?type=Daily&date={d_slash}&response=json"
        res = requests.get(url, headers=HEADERS, timeout=15).json()
        rows = []
        fields = []
        if res.get("tables") and res["tables"][0].get("data"):
            rows = res["tables"][0]["data"]
            fields = res["tables"][0].get("fields", [])
        elif res.get("aaData"):
            rows = res["aaData"]

        divisor = 1e5 if any("千" in str(f) for f in fields) else 1e8
        matched_total = False
        for row in rows:
            label = str(row[0]).strip()
            if "外資及陸資合計" in label or label == "外資及陸資":
                tpex_buy = parse_int(row[1]) / divisor
                tpex_sell = parse_int(row[2]) / divisor
                tpex_net = parse_int(row[3]) / divisor
                matched_total = True
                break
        if not matched_total:
            for row in rows:
                label = str(row[0]).strip()
                if "外資" in label:
                    tpex_buy += parse_int(row[1]) / divisor
                    tpex_sell += parse_int(row[2]) / divisor
                    tpex_net += parse_int(row[3]) / divisor
    except Exception as e:
        print(f"TPEx summary error {d_slash}: {e}")

    return {
        "date": d_str,
        "twse_buy": round(twse_buy, 2), "twse_sell": round(twse_sell, 2), "twse_net": round(twse_net, 2),
        "tpex_buy": round(tpex_buy, 2), "tpex_sell": round(tpex_sell, 2), "tpex_net": round(tpex_net, 2),
        "total_net": round(twse_net + tpex_net, 2)
    }

def get_foreign_20d_summary():
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    today = datetime.datetime.now(tz_tw)
    daily_list = []

    for i in range(45):
        if len(daily_list) >= 20:
            break
        d = today - datetime.timedelta(days=i)
        res = fetch_foreign_day(d)
        if res:
            daily_list.append(res)
        time.sleep(0.5)

    if not daily_list:
        return None

    latest = daily_list[0]
    days_5 = daily_list[:5]
    days_20 = daily_list[:20]

    def sum_field(arr, key):
        return round(sum(x[key] for x in arr), 2)

    return {
        "date": latest["date"],
        "twse": {
            "buy": latest["twse_buy"], "sell": latest["twse_sell"],
            "d1": latest["twse_net"], "d5": sum_field(days_5, "twse_net"), "d20": sum_field(days_20, "twse_net")
        },
        "tpex": {
            "buy": latest["tpex_buy"], "sell": latest["tpex_sell"],
            "d1": latest["tpex_net"], "d5": sum_field(days_5, "tpex_net"), "d20": sum_field(days_20, "tpex_net")
        },
        "total": {
            "d1": latest["total_net"], "d5": sum_field(days_5, "total_net"), "d20": sum_field(days_20, "total_net")
        },
        "daily_20": list(reversed(days_20))
    }

def fetch_twse_margin(date_yyyymmdd):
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
            m_diff = parse_int(row[6]) - parse_int(row[2])
            s_diff = parse_int(row[14]) - parse_int(row[10])
            margin_map[code] = (m_diff, s_diff)
    except Exception as e:
        print(f"TPEx margin error {date_slash}: {e}")
    return margin_map

def fetch_close_prices_on_date(raw_ymd):
    """抓取指定交易日 (YYYYMMDD) 之全市場上市＋上櫃收盤價"""
    prices = {}
    d_slash = f"{raw_ymd[:4]}/{raw_ymd[4:6]}/{raw_ymd[6:8]}"

    try:
        url = f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={raw_ymd}&type=ALLBUT0999&response=json"
        res = requests.get(url, headers=HEADERS, timeout=20).json()
        if res.get("stat") == "OK":
            for tbl in res.get("tables", []):
                fields = tbl.get("fields", [])
                if "證券代號" in fields and "收盤價" in fields:
                    c_idx = fields.index("證券代號")
                    p_idx = fields.index("收盤價")
                    for row in tbl.get("data", []):
                        code = str(row[c_idx]).strip()
                        p = parse_float(row[p_idx])
                        if p is not None:
                            prices[code] = round(p, 2)
                    break
    except Exception as e:
        print(f"TWSE close prices error {raw_ymd}: {e}")

    try:
        url = f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={d_slash}&response=json"
        res = requests.get(url, headers=HEADERS, timeout=20).json()
        rows = []
        fields = []
        if res.get("tables") and res["tables"][0].get("data"):
            rows = res["tables"][0]["data"]
            fields = res["tables"][0].get("fields", [])
        elif res.get("aaData"):
            rows = res["aaData"]

        p_idx = 2
        for idx, f in enumerate(fields):
            if "收盤" in str(f):
                p_idx = idx
                break
        for row in rows:
            if len(row) > p_idx:
                code = str(row[0]).strip()
                p = parse_float(row[p_idx])
                if p is not None:
                    prices[code] = round(p, 2)
    except Exception as e:
        print(f"TPEx close prices error {d_slash}: {e}")

    return prices

def update_tdcc_retail_weekly(now_str):
    """抓取集保戶股權分散表(v2: 同步記錄 100張以下 / 100張以上 / 400張以上 / 1000張以上 與總發行張數)"""
    db_file = "retail_weekly.json"
    existing = {"updated_at": now_str, "latest_week": "", "format": "v2", "stocks": {}}
    if os.path.exists(db_file):
        try:
            with open(db_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if loaded.get("format") == "v2":
                    existing = loaded
        except Exception as e:
            print(f"Load existing {db_file} error: {e}")

    tdcc_urls = [
        "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5",
        "https://smart.tdcc.com.tw/opendata/getOD.ashx?id=1-5"
    ]

    csv_text = ""
    for url in tdcc_urls:
        try:
            res = requests.get(url, headers=HEADERS, timeout=30, verify=False)
            if res.status_code == 200 and len(res.text) > 1000 and "," in res.text[:200]:
                res.encoding = "utf-8-sig"
                csv_text = res.text
                print(f"TDCC downloaded from {url}")
                break
        except Exception as e:
            print(f"TDCC fetch error ({url}): {e}")

    if not csv_text:
        print("TDCC open data unavailable, keeping existing retail_weekly.json")
        return existing

    try:
        reader = csv.reader(io.StringIO(csv_text))
        next(reader, None)

        raw_week_ymd = ""
        agg = {}

        for row in reader:
            if len(row) < 6:
                continue
            d_val = row[0].strip()
            code = row[1].strip()
            level = parse_int(row[2])
            if not code or level <= 0:
                continue

            if not raw_week_ymd and len(d_val) == 8:
                raw_week_ymd = d_val

            holders = parse_int(row[3])
            shares = parse_int(row[4])
            pct = parse_float(row[5]) or 0.0

            if code not in agg:
                agg[code] = {
                    "lt100": [0.0, 0, 0],
                    "gt100": [0.0, 0, 0],
                    "gt400": [0.0, 0, 0],
                    "gt1000": [0.0, 0, 0],
                    "total_shares": 0,
                    "sum_shares": 0
                }

            rec = agg[code]
            if 1 <= level <= 15:
                rec["sum_shares"] += shares
            if 1 <= level <= 9:
                rec["lt100"][0] += pct
                rec["lt100"][1] += shares
                rec["lt100"][2] += holders
            elif 10 <= level <= 15:
                rec["gt100"][0] += pct
                rec["gt100"][1] += shares
                rec["gt100"][2] += holders
                if level >= 12:
                    rec["gt400"][0] += pct
                    rec["gt400"][1] += shares
                    rec["gt400"][2] += holders
                if level == 15:
                    rec["gt1000"][0] += pct
                    rec["gt1000"][1] += shares
                    rec["gt1000"][2] += holders
            elif level == 17:
                rec["total_shares"] = shares

        if not raw_week_ymd or not agg:
            print("TDCC parsed empty, keeping existing retail_weekly.json")
            return existing

        week_str = f"{raw_week_ymd[:4]}-{raw_week_ymd[4:6]}-{raw_week_ymd[6:8]}"
        close_prices = fetch_close_prices_on_date(raw_week_ymd)

        stocks_dict = existing.get("stocks", {})

        def pack_tier(arr):
            return [round(arr[0], 2), round(arr[1] / 1000.0), arr[2]]

        for code, rec in agg.items():
            tot_shares = rec["total_shares"] if rec["total_shares"] > 0 else rec["sum_shares"]
            total_lots = round(tot_shares / 1000.0)
            entry = [
                week_str,
                close_prices.get(code),
                pack_tier(rec["lt100"]),
                pack_tier(rec["gt100"]),
                pack_tier(rec["gt400"]),
                pack_tier(rec["gt1000"])
            ]

            prev_obj = stocks_dict.get(code)
            hist_list = prev_obj["h"] if isinstance(prev_obj, dict) and "h" in prev_obj else []
            hist_list = [x for x in hist_list if x[0] != week_str]
            hist_list.append(entry)
            hist_list.sort(key=lambda x: x[0])

            stocks_dict[code] = {
                "t": total_lots,
                "h": hist_list[-12:]
            }

        existing["updated_at"] = now_str
        existing["latest_week"] = week_str
        existing["format"] = "v2"
        existing["stocks"] = stocks_dict
        print(f"TDCC multi-tier updated for {week_str}: {len(agg)} stocks")
    except Exception as e:
        print(f"TDCC parse error: {e}")

    return existing

def get_market_data():
    ind_map = get_stock_industry_map()
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    today = datetime.datetime.now(tz_tw)

    valid_days = []
    stocks_db = {}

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

                time.sleep(0.8)
                twse_m = fetch_twse_margin(ymd)
                time.sleep(0.6)
                tpex_i = fetch_tpex_inst(d)
                time.sleep(0.6)
                tpex_m = fetch_tpex_margin(d)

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
        time.sleep(0.8)

    if not valid_days:
        empty_inst = {"date": "暫無資料", "date_range_5d": "暫無資料", "sectors": {}, "daily_top_stocks": [], "top_stocks_5d": {}}
        return empty_inst, {"days": [], "stocks": {}}

    latest_date = valid_days[0][1]
    latest_raw = valid_days[0][2]
    days_5 = valid_days[:5]
    oldest_5_date = days_5[-1][1]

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
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["all", "tw", "us"], default="all")
    args = parser.parse_args()
    mode = args.mode

    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    now_str = datetime.datetime.now(tz_tw).strftime("%Y-%m-%d %H:%M")

    # 讀取現有 data.json，讓單邊更新時能保留另一邊的資料與更新時間
    data = {}
    if os.path.exists("data.json"):
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"Load existing data.json error: {e}")

    data["updated_at"] = now_str

    if mode in ("all", "us"):
        print("Fetching US indices, FX, and VIX...")
        us_indices, us_charts = get_us_indices_and_charts()
        twd_fx = get_3mo_series("TWD=X", decimals=3)
        vix = get_3mo_series("^VIX", decimals=2)

        data["us_indices"] = us_indices
        data["twd_fx"] = twd_fx
        data["vix"] = vix
        data["us_updated_at"] = now_str

        with open("us_charts.json", "w", encoding="utf-8") as f:
            json.dump({"updated_at": now_str, "indices": us_charts}, f, ensure_ascii=False, separators=(",", ":"))

    if mode in ("all", "tw"):
        if mode in ("all", "tw"):
        print("Fetching TW indices, institutional, margin, and TDCC retail data...")
        tw_indices, tw_charts = get_tw_indices_and_charts()
        foreign_summary = get_foreign_20d_summary()
        inst_summary, stocks_payload = get_market_data()
        retail_weekly = update_tdcc_retail_weekly(now_str)

        data["tw_indices"] = tw_indices
        data["foreign_summary"] = foreign_summary
        data["institutional"] = inst_summary
        data["tw_updated_at"] = now_str

        with open("tw_charts.json", "w", encoding="utf-8") as f:
            json.dump({"updated_at": now_str, "indices": tw_charts}, f, ensure_ascii=False, separators=(",", ":"))

        with open("stocks_10d.json", "w", encoding="utf-8") as f:
            json.dump(stocks_payload, f, ensure_ascii=False, separators=(",", ":"))

        with open("retail_weekly.json", "w", encoding="utf-8") as f:
            json.dump(retail_weekly, f, ensure_ascii=False, separators=(",", ":"))

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Data updated successfully! (mode={mode})")

if __name__ == "__main__":
    main()
