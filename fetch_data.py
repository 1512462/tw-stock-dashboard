import json
import time
import datetime
import requests
import yfinance as yf

# 證交所官方產業代碼對照表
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

def get_twd_fx():
    try:
        hist = yf.Ticker("TWD=X").history(period="3mo")
        dates = [d.strftime("%Y-%m-%d") for d in hist.index]
        rates = [round(float(v), 3) for v in hist["Close"]]
        latest_rate = rates[-1] if rates else None
        prev_rate = rates[-2] if len(rates) >= 2 else latest_rate
        change = round(latest_rate - prev_rate, 3) if latest_rate else 0
        return {
            "latest": latest_rate,
            "change": change,
            "dates": dates,
            "rates": rates
        }
    except Exception as e:
        print(f"Error fetching FX: {e}")
        return {"latest": None, "change": 0, "dates": [], "rates": []}

def get_stock_industry_map():
    mapping = {}
    try:
        url = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
        res = requests.get(url, timeout=15)
        for item in res.json():
            code = item.get("公司代號", "").strip()
            ind_code = item.get("產業別", "").strip()
            if code:
                mapping[code] = INDUSTRY_MAP.get(ind_code, "其他/ETF")
    except Exception as e:
        print(f"Error fetching industry map: {e}")
    return mapping

def parse_int(val):
    try:
        return int(str(val).replace(",", "").strip())
    except:
        return 0

def build_top10(stats_dict, stock_names):
    result = {}
    for key in ["foreign", "trust", "total"]:
        sorted_items = sorted(stats_dict[key].items(), key=lambda x: x[1], reverse=True)
        top_buy = [{"code": c, "name": stock_names[c], "lots": round(v)} for c, v in sorted_items[:10] if v > 0]
        top_sell = [{"code": c, "name": stock_names[c], "lots": round(v)} for c, v in sorted_items[-10:][::-1] if v < 0]
        result[key] = {"buy": top_buy, "sell": top_sell}
    return result

def get_twse_institutional():
    ind_map = get_stock_industry_map()
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    today = datetime.datetime.now(tz_tw)

    # 往前抓取最近 5 個有效交易日的三大法人資料
    valid_days = []
    for i in range(20):
        if len(valid_days) >= 5:
            break
        d = today - datetime.timedelta(days=i)
        date_str = d.strftime("%Y%m%d")
        url = f"https://www.twse.com.tw/rwd/zh/fund/T86?date={date_str}&selectType=ALLBUT0999&response=json"
        try:
            res = requests.get(url, timeout=15).json()
            if res.get("stat") == "OK" and res.get("data"):
                valid_days.append((d.strftime("%Y-%m-%d"), res["data"]))
        except Exception:
            pass
        time.sleep(1.5)

    if not valid_days:
        return {"date": "暫無資料", "date_range_5d": "暫無資料", "sectors": {}, "daily_top_stocks": [], "top_stocks_5d": {}}

    latest_date, latest_raw = valid_days[0]
    oldest_date = valid_days[-1][0]

    # 1. 前一日各類股買賣超統計
    sector_stats = {"foreign": {}, "trust": {}, "total": {}}
    for row in latest_raw:
        code = row[0].strip()
        if len(code) != 4:
            continue
        sector = ind_map.get(code)
        if not sector:
            continue
        f_net = parse_int(row[4]) / 1000.0
        t_net = parse_int(row[10]) / 1000.0
        tot_net = parse_int(row[18]) / 1000.0

        sector_stats["foreign"][sector] = sector_stats["foreign"].get(sector, 0) + f_net
        sector_stats["trust"][sector] = sector_stats["trust"].get(sector, 0) + t_net
        sector_stats["total"][sector] = sector_stats["total"].get(sector, 0) + tot_net

    result_sectors = {}
    for key in ["foreign", "trust", "total"]:
        sorted_items = sorted(sector_stats[key].items(), key=lambda x: x[1], reverse=True)
        top_buy = [{"sector": k, "lots": round(v)} for k, v in sorted_items[:6] if v > 0]
        top_sell = [{"sector": k, "lots": round(v)} for k, v in sorted_items[-6:][::-1] if v < 0]
        result_sectors[key] = {"buy": top_buy, "sell": top_sell}

    # 2. 逐日個股買賣超 + 近五日累計 (排除 00 開頭 ETF)
    stock_names = {}
    cum_stats = {"foreign": {}, "trust": {}, "total": {}}
    daily_top_stocks = []

    for d_str, raw_data in valid_days:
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

        daily_top_stocks.append({
            "date": d_str,
            "data": build_top10(day_stats, stock_names)
        })

    return {
        "date": latest_date,
        "date_range_5d": f"{oldest_date} ～ {latest_date}",
        "sectors": result_sectors,
        "daily_top_stocks": daily_top_stocks,
        "top_stocks_5d": build_top10(cum_stats, stock_names)
    }

def main():
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    now_str = datetime.datetime.now(tz_tw).strftime("%Y-%m-%d %H:%M")
    data = {
        "updated_at": now_str,
        "us_indices": get_us_indices(),
        "twd_fx": get_twd_fx(),
        "institutional": get_twse_institutional()
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("data.json updated successfully!")

if __name__ == "__main__":
    main()
