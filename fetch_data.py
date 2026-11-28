import json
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

def get_twse_institutional():
    ind_map = get_stock_industry_map()
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    today = datetime.datetime.now(tz_tw)

    raw_data = None
    data_date = ""
    for i in range(10):
        d = today - datetime.timedelta(days=i)
        date_str = d.strftime("%Y%m%d")
        url = f"https://www.twse.com.tw/rwd/zh/fund/T86?date={date_str}&selectType=ALLBUT0999&response=json"
        try:
            res = requests.get(url, timeout=15).json()
            if res.get("stat") == "OK" and res.get("data"):
                raw_data = res["data"]
                data_date = d.strftime("%Y-%m-%d")
                break
        except Exception:
            continue

    if not raw_data:
        return {"date": "暫無資料", "sectors": {}}

    # 分別統計外資、投信、三大法人合計的「各類股淨買賣張數」
    stats = {"foreign": {}, "trust": {}, "total": {}}
    for row in raw_data:
        code = row[0].strip()
        if len(code) != 4:  # 僅統計一般上市個股以對應產業別
            continue
        sector = ind_map.get(code)
        if not sector:
            continue
        foreign_net = parse_int(row[4]) / 1000.0
        trust_net = parse_int(row[10]) / 1000.0
        total_net = parse_int(row[18]) / 1000.0

        stats["foreign"][sector] = stats["foreign"].get(sector, 0) + foreign_net
        stats["trust"][sector] = stats["trust"].get(sector, 0) + trust_net
        stats["total"][sector] = stats["total"].get(sector, 0) + total_net

    result_sectors = {}
    for key in ["foreign", "trust", "total"]:
        sorted_items = sorted(stats[key].items(), key=lambda x: x[1], reverse=True)
        top_buy = [{"sector": k, "lots": round(v)} for k, v in sorted_items[:6] if v > 0]
        top_sell = [{"sector": k, "lots": round(v)} for k, v in sorted_items[-6:][::-1] if v < 0]
        result_sectors[key] = {"buy": top_buy, "sell": top_sell}

    return {"date": data_date, "sectors": result_sectors}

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
