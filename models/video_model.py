import pyodbc
from config import DB_CONFIG

class VideoModel:
    @staticmethod
    def insert_game_and_video_friendly(data):
        conn = pyodbc.connect(DB_CONFIG)
        cursor = conn.cursor()
        
        try:
            # 步驟 A: 透過名稱查詢主、客隊的 Tid
            def get_tid(team_name):
                cursor.execute("SELECT Tid FROM Team WHERE Name = ?", (team_name,))
                row = cursor.fetchone()
                return row[0] if row else None

            home_tid = get_tid(data['HomeTeamName'])
            away_tid = get_tid(data['AwayTeamName'])

            if not home_tid or not away_tid:
                return {"error": f"找不到球隊名稱。主隊: {data['HomeTeamName']}, 客隊: {data['AwayTeamName']}"}

            # 步驟 B: 檢查比賽 (Game) 是否已存在
            check_game_query = """
                SELECT Gid FROM Game 
                WHERE Date = ? AND HomeTeam_Tid = ? AND AwayTeam_Tid = ?
            """
            cursor.execute(check_game_query, (data['Date'], home_tid, away_tid))
            game_row = cursor.fetchone()

            if game_row:
                gid = game_row[0]
            else:
                # 插入新比賽
                insert_game_sql = """
                    SET NOCOUNT ON;
                    INSERT INTO Game (Date, Season, HomeTeam_Tid, AwayTeam_Tid)
                    VALUES (?, ?, ?, ?);
                    SELECT SCOPE_IDENTITY();
                """
                cursor.execute(insert_game_sql, (data['Date'], data['Season'], home_tid, away_tid))
                gid = int(cursor.fetchone()[0])

            # 步驟 C: 插入影片 (Video)
            insert_video_sql = """
                SET NOCOUNT ON;
                INSERT INTO Video (Length, Video_Url, Gid)
                VALUES (?, ?, ?);
                SELECT SCOPE_IDENTITY();
            """
            cursor.execute(insert_video_sql, (data['Length'], data['Video_Url'], gid))
            vid = int(cursor.fetchone()[0])
            
            conn.commit()
            return {"gid": gid, "vid": vid}
            
        except Exception as e:
            conn.rollback()
            print(f"資料庫作業出錯: {e}")
            return None
        finally:
            conn.close()

    @staticmethod
    def get_vid_by_game_info(date, home_name, away_name):
        conn = pyodbc.connect(DB_CONFIG)
        cursor = conn.cursor()
        try:
            # 透過 Join Team 表，根據日期與主客隊名稱找出 Vid
            query = """
                SELECT V.Vid
                FROM Video V
                JOIN Game G ON V.Gid = G.Gid
                JOIN Team T1 ON G.HomeTeam_Tid = T1.Tid
                JOIN Team T2 ON G.AwayTeam_Tid = T2.Tid
                WHERE G.Date = ? AND T1.Name = ? AND T2.Name = ?
            """
            cursor.execute(query, (date, home_name, away_name))
            row = cursor.fetchone()
            return row[0] if row else None
        except Exception as e:
            print(f"查詢 Vid 失敗: {e}")
            return None
        finally:
            conn.close()