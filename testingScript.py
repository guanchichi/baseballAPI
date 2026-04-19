import requests
from bs4 import BeautifulSoup
import time
import copy
import pyodbc
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from webdriver_manager.chrome import ChromeDriverManager

# ==========================================
# 1. 資料庫與爬蟲設定
# ==========================================
db_settings = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=.\\SQLEXPRESS;"
    "DATABASE=baseball_highlights_db;"
    "Trusted_Connection=yes;"
)

ALL_TEAMS = {
    "中信兄弟": "ACN",
    "統一7-ELEVEn獅": "ADD",
    "樂天桃猿": "AJL",
    "富邦悍將": "AEO",
    "味全龍": "AAA",
    "台鋼雄鷹": "AKP"
}

YEARS = [str(y) for y in range(2020, 2025)]  # 2020 到 2024
POS_TYPES = {"01": "打者", "02": "投手"}

BASE_URL = "https://www.cpbl.com.tw"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
}

# ==========================================
# 2. 資料庫寫入函式 (使用你提供的邏輯)
# ==========================================
def ensure_team_exists(cursor, tid, team_name):
    """確保球隊存在"""
    cursor.execute("SELECT Name FROM Team WHERE Tid = ?", (tid,))
    if not cursor.fetchone():
        print(f"   [DB] 新增球隊: {team_name} ({tid})")
        cursor.execute("INSERT INTO Team (Tid, Name) VALUES (?, ?)", (tid, team_name))
    else:
        print(f"   [DB] 球隊已存在: {team_name}")

def upsert_player(cursor, pid, p_data):
    """新增或更新球員基本資料"""
    cursor.execute("SELECT Pid FROM Player WHERE Pid = ?", (pid,))
    if cursor.fetchone():
        return False # 已存在
    else:
        sql = """
            INSERT INTO Player (Pid, Name, Position, Number, Bats, Throws)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        cursor.execute(sql, (
            pid, 
            p_data['name'], 
            p_data['position'], 
            p_data['number'], 
            p_data['bats'], 
            p_data['throws']
        ))
        return True

def add_to_roster(cursor, pid, tid, season):
    """將球員加入該年度名單"""
    sql = """
        IF NOT EXISTS (SELECT 1 FROM Roster WHERE Pid = ? AND Tid = ? AND Season = ?)
        BEGIN
            INSERT INTO Roster (Pid, Tid, Season) VALUES (?, ?, ?)
        END
    """
    cursor.execute(sql, (pid, tid, season, pid, tid, season))

# ==========================================
# 3. 爬蟲解析工具
# ==========================================
def parse_hand_habit(raw_text):
    if not raw_text: return "?", "?"
    throws = "R" if "右投" in raw_text else ("L" if "左投" in raw_text else "?")
    bats = "S" if "兩打" in raw_text else ("R" if "右打" in raw_text else ("L" if "左打" in raw_text else "?"))
    return throws, bats

def get_player_detail(url):
    """爬取球員詳細頁面"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code != 200: return None
        soup = BeautifulSoup(resp.text, "html.parser")
        
        num_tag = soup.select_one(".name .number")
        number = num_tag.text.strip() if num_tag else "0"
        
        name_tag = soup.select_one("div.name")
        if name_tag:
            name_clone = copy.copy(name_tag)
            if name_clone.find("span"): name_clone.span.decompose()
            # 清除開頭星號
            name = name_clone.get_text().strip().lstrip('*').strip()
        else:
            name = "未知"

        pos_tag = soup.select_one("dd.pos .desc")
        position = pos_tag.text.strip() if pos_tag else "未知"
        bt_tag = soup.select_one("dd.b_t .desc")
        throws, bats = parse_hand_habit(bt_tag.text.strip() if bt_tag else "")

        return {
            "name": name, "number": int(number) if number.isdigit() else 0,
            "position": position, "throws": throws, "bats": bats
        }
    except Exception: return None

# ==========================================
# 4. 主程式流程
# ==========================================
def main():
    conn = None
    driver = None
    try:
        # Step 1: 連線資料庫
        print("正在連線資料庫...")
        conn = pyodbc.connect(db_settings)
        cursor = conn.cursor()

        # Step 2: 設定瀏覽器
        chrome_options = Options()
        # chrome_options.add_argument("--headless")
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)

        for team_name, team_code in ALL_TEAMS.items():
            print(f"\n【開始處理：{team_name}】")
            ensure_team_exists(cursor, team_code, team_name)
            conn.commit()

            # 進入該隊主頁並點擊團隊成績
            driver.get(f"{BASE_URL}/team?ClubNo={team_code}")
            time.sleep(1.5)
            try:
                driver.find_element(By.XPATH, "//a[contains(@href, '/team/teamscore')]").click()
                time.sleep(1.5)
            except:
                print(f"   X 找不到團隊成績頁面，跳過。")
                continue

            for year in YEARS:
                # 每一年度重置，避免投手/打者重複爬細節
                processed_this_year = set()

                for pos_code, pos_label in POS_TYPES.items():
                    print(f"   >> 查詢 {year} 年 | {pos_label}")
                    
                    try:
                        Select(driver.find_element(By.NAME, "Year")).select_by_value(year)
                        Select(driver.find_element(By.ID, "Position")).select_by_value(pos_code)
                        driver.find_element(By.CSS_SELECTOR, "input[value='查詢']").click()
                        time.sleep(2.5) # 等待渲染

                        links = driver.find_elements(By.CSS_SELECTOR, "td.sticky.player a")
                        for link in links:
                            full_url = link.get_attribute("href")
                            pid = full_url.lower().split("acnt=")[-1] if "acnt=" in full_url.lower() else "Unknown"
                            
                            # 1. 處理 Player 表 (細節資料)
                            if pid not in processed_this_year:
                                p_data = get_player_detail(full_url)
                                if p_data:
                                    is_new = upsert_player(cursor, pid, p_data)
                                    status = "新增" if is_new else "已存在"
                                    # 2. 處理 Roster 表 (名單關聯)
                                    add_to_roster(cursor, pid, team_code, year)
                                    
                                    processed_this_year.add(pid)
                                    print(f"      [{status}] {pid} {p_data['name']} (#{p_data['number']})")
                                    conn.commit() # 每一筆成功後即存檔
                                
                                time.sleep(0.1)
                            else:
                                # 若這一年已經處理過該球員(例如他在投手名單也出現在打擊名單)，只需補 Roster 即可
                                add_to_roster(cursor, pid, team_code, year)
                                conn.commit()

                    except Exception as e:
                        print(f"      ! 處理失敗: {e}")

        print("\n任務全數完成！")

    except Exception as e:
        print(f"程式發生錯誤: {e}")
    finally:
        if driver: driver.quit()
        if conn: conn.close()

if __name__ == "__main__":
    main()