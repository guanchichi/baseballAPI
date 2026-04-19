import pyodbc
from config import DB_CONFIG

class ClipModel:
    @staticmethod
    def get_clip_by_id(clip_id):
        conn = pyodbc.connect(DB_CONFIG)
        cursor = conn.cursor()
        # 關聯 Video 表來取得影片檔案路徑 (address)
        query = """
            SELECT C.Clipid, C.StartTime, C.EndTime, V.Video_Url, C.EventType
            FROM Clip C
            JOIN Video V ON C.Vid = V.Vid
            WHERE C.Clipid = ?
        """
        cursor.execute(query, (clip_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                "clip_id": row[0],
                "start_time": row[1], # 這裡拿到的是 timedelta 物件
                "end_time": row[2],   # 同上
                "address": row[3],
                "event_type": row[4]
            }
        return None
    
    @staticmethod
    def insert_clip_safe(data):
        conn = pyodbc.connect(DB_CONFIG)
        cursor = conn.cursor()
        try:
            # 1. 姓名轉 Pid
            def get_pid(name):
                if not name: return None
                cursor.execute("SELECT Pid FROM Player WHERE Name = ?", (name,))
                row = cursor.fetchone()
                return row[0] if row else None

            p_pid = get_pid(data['pitcher_name'])
            b_pid = get_pid(data['batter_name'])

            # 2. 插入 GameState (從嵌套物件讀取)
            state_sql = """
                SET NOCOUNT ON;
                INSERT INTO GameState (Ball, Strike, Outs, AwayScore, HomeScore)
                VALUES (?, ?, ?, ?, ?);
                SELECT SCOPE_IDENTITY();
            """
            
            # 處理 pre 狀態
            pre = data['game_state']['pre']
            cursor.execute(state_sql, (pre['b'], pre['s'], pre['o'], pre['away_score'], pre['home_score']))
            start_state_id = int(cursor.fetchone()[0])

            # 處理 post 狀態
            post = data['game_state']['post']
            cursor.execute(state_sql, (post['b'], post['s'], post['o'], post['away_score'], post['home_score']))
            end_state_id = int(cursor.fetchone()[0])

            # 3. 插入 Clip 本體
            clip_sql = """
                SET NOCOUNT ON;
                INSERT INTO Clip (Inning, EventType, StartTime, EndTime, Vid, Start_Stateid, End_Stateid, Pitcher_Pid, Batter_Pid, asrfile)
                VALUES (?, ?, CAST(? AS TIME(7)), CAST(? AS TIME(7)), ?, ?, ?, ?, ?, ?);
                SELECT SCOPE_IDENTITY();
            """
            cursor.execute(clip_sql, (
                data['Inning'], data['EventType'], data['start_time'], data['end_time'],
                data['Vid'], start_state_id, end_state_id, p_pid, b_pid, data['asrfile']
            ))
            new_clip_id = int(cursor.fetchone()[0])

            conn.commit()
            return new_clip_id
        except Exception as e:
            conn.rollback()
            print(f"資料庫插入失敗: {e}")
            return None
        finally:
            conn.close()

    @staticmethod
    def search_clips_detailed(criteria):
        conn = pyodbc.connect(DB_CONFIG)
        cursor = conn.cursor()
        try:
            # 核心 SQL：串接 Player, Video, Game, Team(x2), GameState(x2)
            query = """
                SELECT 
                    C.Clipid, C.EventType, C.Inning, C.StartTime, C.EndTime,
                    V.Video_Url,
                    G.Date, G.Season,
                    TH.Name AS HomeTeam, TA.Name AS AwayTeam,
                    P1.Name AS PitcherName, P2.Name AS BatterName,
                    S1.Ball AS PreB, S1.Strike AS PreS, S1.Outs AS PreO, 
                    S1.AwayScore AS PreAway, S1.HomeScore AS PreHome,
                    S2.Ball AS PostB, S2.Strike AS PostS, S2.Outs AS PostO, 
                    S2.AwayScore AS PostAway, S2.HomeScore AS PostHome
                FROM Clip C
                LEFT JOIN Player P1 ON C.Pitcher_Pid = P1.Pid
                LEFT JOIN Player P2 ON C.Batter_Pid = P2.Pid
                JOIN Video V ON C.Vid = V.Vid
                JOIN Game G ON V.Gid = G.Gid
                JOIN Team TH ON G.HomeTeam_Tid = TH.Tid
                JOIN Team TA ON G.AwayTeam_Tid = TA.Tid
                JOIN GameState S1 ON C.Start_Stateid = S1.Stateid
                JOIN GameState S2 ON C.End_Stateid = S2.Stateid
                WHERE 1=1
            """
            params = []

            # 動態篩選
            if criteria.get('pitcher_name'):
                query += " AND P1.Name LIKE ?"
                params.append(f"%{criteria['pitcher_name']}%")
            if criteria.get('batter_name'):
                query += " AND P2.Name LIKE ?"
                params.append(f"%{criteria['batter_name']}%")
            if criteria.get('event_type'):
                query += " AND C.EventType = ?"
                params.append(criteria['event_type'])
            if criteria.get('season'):
                query += " AND G.Season = ?"
                params.append(str(criteria['season']))

            query += " ORDER BY G.Date DESC, C.StartTime ASC"
            
            cursor.execute(query, params)
            rows = cursor.fetchall()

            results = []
            for row in rows:
                # 計算時間
                start_sec = row.StartTime.hour * 3600 + row.StartTime.minute * 60 + row.StartTime.second
                end_sec = row.EndTime.hour * 3600 + row.EndTime.minute * 60 + row.EndTime.second
                
                results.append({
                    "clip_id": row.Clipid,
                    "event": row.EventType,
                    "inning": f"第 {row.Inning} 局",
                    "date": str(row.Date),
                    "season": row.Season,
                    "teams": {
                        "home": row.HomeTeam,
                        "away": row.AwayTeam
                    },
                    "matchup": {
                        "pitcher": row.PitcherName,
                        "batter": row.BatterName
                    },
                    "game_state": {
                        "before": {
                            "balls": row.PreB, "strikes": row.PreS, "outs": row.PreO,
                            "score": f"{row.AwayTeam} {row.PreAway} : {row.PreHome} {row.HomeTeam}"
                        },
                        "after": {
                            "balls": row.PostB, "strikes": row.PostS, "outs": row.PostO,
                            "score": f"{row.AwayTeam} {row.PostAway} : {row.PostHome} {row.HomeTeam}"
                        }
                    },
                    "video_url": f"{row.Video_Url}#t={start_sec},{end_sec}"
                })
            return results
        except Exception as e:
            print(f"詳細搜尋失敗: {e}")
            return None
        finally:
            conn.close()