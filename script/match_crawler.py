"""
CPBL 中華職棒 - 投打對決資料爬蟲
爬取全聯盟所有球員的投打對決數據，直接寫入 MSSQL

流程:
1. 從 DB 讀取所有球員的 Pid (= CPBL Acnt)
2. 對每位球員爬取所有年份、所有對手的對決資料
3. 只寫入投手和打者都存在於 DB 的資料
"""

import requests
import json
import re
import time
import pyodbc
from datetime import datetime


# ================================================================== #
#  資料庫設定
# ================================================================== #
DB_SETTINGS = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=.\\SQLEXPRESS;"
    "DATABASE=baseball_highlights_db;"
    "Trusted_Connection=yes;"
)


# ================================================================== #
#  爬蟲
# ================================================================== #
class CPBLFightingCrawler:
    BASE_URL = "https://www.cpbl.com.tw"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://www.cpbl.com.tw",
        })
        self.token = None

    def _init_session(self, acnt: str):
        """訪問球員頁面，從內嵌 Vue JS 抓 RequestVerificationToken"""
        url = f"{self.BASE_URL}/team/fighting?Acnt={acnt}"
        self.session.headers["Referer"] = url
        resp = self.session.get(url)
        resp.raise_for_status()

        match = re.search(
            r"RequestVerificationToken:\s*'([^']+)'",
            resp.text,
        )
        if match:
            self.token = match.group(1)
        else:
            raise RuntimeError(f"無法取得 token (Acnt={acnt})")

    def _post_api(self, endpoint: str, payload: dict) -> dict:
        url = f"{self.BASE_URL}{endpoint}"
        headers = {}
        if self.token:
            headers["RequestVerificationToken"] = self.token
        resp = self.session.post(url, data=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()

    def _safe_post(self, endpoint: str, payload: dict,
                   retry_acnt: str = None) -> dict:
        try:
            return self._post_api(endpoint, payload)
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 500 and retry_acnt:
                self._init_session(retry_acnt)
                return self._post_api(endpoint, payload)
            raise

    @staticmethod
    def _parse_opts(raw) -> list[dict]:
        if isinstance(raw, str):
            opts = json.loads(raw)
        else:
            opts = raw
        return [o for o in opts if o.get("Value")]

    def get_fighting_options(self, acnt, kind_code="A",
                             year="9999", team_no="",
                             fighting_acnt=""):
        payload = {
            "acnt": acnt,
            "kindCode": kind_code,
            "year": year,
            "fightingTeamNo": team_no,
            "fightingAcnt": fighting_acnt,
        }
        return self._safe_post(
            "/team/getfightingoptsaction", payload, retry_acnt=acnt
        )

    def get_fighting_score(self, acnt, kind_code, year,
                           team_no, fighting_acnt):
        payload = {
            "acnt": acnt,
            "kindCode": kind_code,
            "year": year,
            "fightingTeamNo": team_no,
            "fightingAcnt": fighting_acnt,
        }
        data = self._safe_post(
            "/team/getfightingscore", payload, retry_acnt=acnt
        )
        if not data.get("Success"):
            return []
        raw = data.get("FightingScore", "[]")
        return json.loads(raw) if isinstance(raw, str) else raw


# ================================================================== #
#  資料庫操作
# ================================================================== #
class DBManager:
    def __init__(self, conn_str):
        self.conn = pyodbc.connect(conn_str)
        self.cursor = self.conn.cursor()

    def close(self):
        self.conn.close()

    def get_all_player_pids(self) -> set:
        """取得資料庫中所有球員的 Pid"""
        self.cursor.execute("SELECT Pid FROM Player")
        return {row.Pid for row in self.cursor.fetchall()}

    def matchup_exists(self, pitcher_pid, hitter_pid, year, kind_code) -> bool:
        """檢查是否已有這筆對決資料"""
        self.cursor.execute(
            "SELECT 1 FROM PlayerMatchup "
            "WHERE PitcherPid=? AND HitterPid=? AND Year=? AND KindCode=?",
            pitcher_pid, hitter_pid, year, kind_code,
        )
        return self.cursor.fetchone() is not None

    def upsert_matchup(self, record: dict):
        """
        寫入或更新一筆對決資料
        用 MERGE 實現 upsert
        """
        sql = """
        MERGE INTO PlayerMatchup AS target
        USING (SELECT ? AS PitcherPid, ? AS HitterPid,
                      ? AS Year, ? AS KindCode) AS source
        ON target.PitcherPid = source.PitcherPid
           AND target.HitterPid = source.HitterPid
           AND target.Year = source.Year
           AND target.KindCode = source.KindCode
        WHEN MATCHED THEN UPDATE SET
            PlateAppearances  = ?,
            HitCnt            = ?,
            HittingCnt        = ?,
            OneBaseHitCnt     = ?,
            TwoBaseHitCnt     = ?,
            ThreeBaseHitCnt   = ?,
            HomeRunCnt        = ?,
            TotalBases        = ?,
            RunBattedINCnt    = ?,
            Avg               = ?,
            Obp               = ?,
            Slg               = ?,
            Ops               = ?,
            StrikeOutCnt      = ?,
            BasesONBallsCnt   = ?,
            IntentionalBBCnt  = ?,
            HitBYPitchCnt     = ?,
            SacrificeHitCnt   = ?,
            SacrificeFlyCnt   = ?,
            GroundOut         = ?,
            FlyOut            = ?,
            Goao              = ?,
            StrikePct         = ?,
            BallPct           = ?,
            SwingPct          = ?,
            FirstPitchSwingPct= ?,
            WhiffPct          = ?,
            GBPct             = ?,
            LDPct             = ?,
            FBPct             = ?
        WHEN NOT MATCHED THEN INSERT (
            PitcherPid, HitterPid, Year, KindCode,
            PlateAppearances, HitCnt, HittingCnt,
            OneBaseHitCnt, TwoBaseHitCnt, ThreeBaseHitCnt,
            HomeRunCnt, TotalBases, RunBattedINCnt,
            Avg, Obp, Slg, Ops,
            StrikeOutCnt, BasesONBallsCnt, IntentionalBBCnt,
            HitBYPitchCnt, SacrificeHitCnt, SacrificeFlyCnt,
            GroundOut, FlyOut, Goao,
            StrikePct, BallPct, SwingPct, FirstPitchSwingPct,
            WhiffPct, GBPct, LDPct, FBPct
        ) VALUES (
            ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?
        );
        """

        def safe_int(val):
            if val is None or val == "":
                return None
            return int(val)

        def safe_float(val):
            if val is None or val == "":
                return None
            return float(val)

        pitcher_pid = record["PitcherAcnt"]
        hitter_pid = record["HitterAcnt"]
        year = record["_year"]
        kind_code = record["_kind_code"]

        stats = (
            safe_int(record.get("PlateAppearances")),
            safe_int(record.get("HitCnt")),
            safe_int(record.get("HittingCnt")),
            safe_int(record.get("OneBaseHitCnt")),
            safe_int(record.get("TwoBaseHitCnt")),
            safe_int(record.get("ThreeBaseHitCnt")),
            safe_int(record.get("HomeRunCnt")),
            safe_int(record.get("TotalBases")),
            safe_int(record.get("RunBattedINCnt")),
            safe_float(record.get("Avg")),
            safe_float(record.get("Obp")),
            safe_float(record.get("Slg")),
            safe_float(record.get("Ops")),
            safe_int(record.get("StrikeOutCnt")),
            safe_int(record.get("BasesONBallsCnt")),
            safe_int(record.get("IntentionalBasesONBallsCnt")),
            safe_int(record.get("HitBYPitchCnt")),
            safe_int(record.get("SacrificeHitCnt")),
            safe_int(record.get("SacrificeFlyCnt")),
            safe_int(record.get("GroundOut")),
            safe_int(record.get("FlyOut")),
            safe_float(record.get("Goao")),
            safe_float(record.get("Strike_Pct")),
            safe_float(record.get("Ball_Pct")),
            safe_float(record.get("Swing_Pct")),
            safe_float(record.get("First_Pitch_Swing_Pct")),
            safe_float(record.get("Whiff_Pct")),
            safe_float(record.get("GB_Pct")),
            safe_float(record.get("LD_Pct")),
            safe_float(record.get("FB_Pct")),
        )

        # MERGE 需要: 4 (ON 條件) + 30 (UPDATE) + 34 (INSERT values)
        pk = (pitcher_pid, hitter_pid, year, kind_code)
        params = pk + stats + pk + stats

        self.cursor.execute(sql, params)

    def commit(self):
        self.conn.commit()


# ================================================================== #
#  主流程
# ================================================================== #
def main():
    print("=" * 60)
    print("CPBL 投打對決爬蟲 + 寫入 MSSQL")
    print("=" * 60)

    # --- 連接資料庫 ---
    print("\n連接資料庫...")
    db = DBManager(DB_SETTINGS)
    all_pids = db.get_all_player_pids()
    print(f"資料庫中共 {len(all_pids)} 位球員")

    if not all_pids:
        print("❌ 資料庫中沒有球員資料，請先匯入 Player table")
        db.close()
        return

    # --- 初始化爬蟲 ---
    crawler = CPBLFightingCrawler()
    kind_code = "A"  # 一軍例行賽

    # 統計
    total_inserted = 0
    total_skipped = 0
    total_players_done = 0
    total_players = len(all_pids)
    start_time = datetime.now()

    pid_list = sorted(all_pids)

    for idx, pid in enumerate(pid_list, 1):
        print(f"\n[{idx}/{total_players}] 處理球員: {pid}")

        # 初始化 session (訪問該球員頁面拿 token)
        try:
            crawler._init_session(pid)
        except Exception as e:
            print(f"  ⚠ 無法初始化 (可能不在 CPBL 系統中): {e}")
            continue

        # 取得該球員的年份和對手球隊選項
        try:
            init_data = crawler.get_fighting_options(pid, kind_code=kind_code)
        except Exception as e:
            print(f"  ⚠ 無法取得選項: {e}")
            continue

        if not init_data.get("Success"):
            print(f"  ⚠ API 回傳失敗")
            continue

        teams = crawler._parse_opts(init_data.get("FightingTeamOpts", "[]"))
        years = crawler._parse_opts(init_data.get("GameYearOpts", "[]"))

        if not teams or not years:
            print(f"  無對戰資料，跳過")
            continue

        print(f"  年份: {[y['Text'] for y in years]}")

        player_inserted = 0
        player_skipped = 0

        for yi, year_info in enumerate(years, 1):
            year = year_info["Value"]
            year_text = year_info["Text"]
            year_inserted = 0
            print(f"  [{yi}/{len(years)}] {year_text}...", end="", flush=True)

            for team in teams:
                # 取得該球隊的對手球員清單
                try:
                    opp_data = crawler.get_fighting_options(
                        pid, kind_code=kind_code,
                        year=year, team_no=team["Value"],
                    )
                except Exception:
                    time.sleep(0.3)
                    continue

                hitters = crawler._parse_opts(
                    opp_data.get("FightingAcntOpts", "[]")
                )
                time.sleep(0.15)

                for hitter in hitters:
                    hitter_acnt = hitter["Value"]

                    # 檢查對手是否在資料庫中
                    if hitter_acnt not in all_pids:
                        player_skipped += 1
                        continue

                    # 拉對決成績
                    try:
                        scores = crawler.get_fighting_score(
                            pid, kind_code, year,
                            team["Value"], hitter_acnt,
                        )
                    except Exception:
                        time.sleep(0.3)
                        continue

                    time.sleep(0.15)

                    for s in scores:
                        s["_year"] = year
                        s["_kind_code"] = kind_code

                        try:
                            db.upsert_matchup(s)
                            player_inserted += 1
                            year_inserted += 1
                        except Exception as e:
                            print(f"\n    ⚠ 寫入失敗 vs {hitter['Text']}: {e}")

            # 每個年份 commit 一次
            db.commit()
            print(f" ✓ {year_inserted} 筆寫入")

        total_inserted += player_inserted
        total_skipped += player_skipped
        total_players_done += 1

        elapsed = (datetime.now() - start_time).total_seconds()
        rate = total_players_done / elapsed * 60 if elapsed > 0 else 0
        print(
            f"  寫入: {player_inserted} 筆, "
            f"跳過(不在DB): {player_skipped} 筆 | "
            f"累計: {total_inserted} 筆 | "
            f"速度: {rate:.1f} 人/分鐘"
        )

    # --- 完成 ---
    db.close()
    elapsed = (datetime.now() - start_time).total_seconds()
    print(f"\n{'='*60}")
    print(f"爬取完成！")
    print(f"處理球員: {total_players_done}/{total_players}")
    print(f"寫入: {total_inserted} 筆")
    print(f"跳過: {total_skipped} 筆")
    print(f"耗時: {elapsed/60:.1f} 分鐘")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()