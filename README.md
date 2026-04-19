# Baseball Highlights API

中華職棒精華片段管理系統的後端 REST API，使用 Flask 搭配 SQL Server 提供影片與關鍵片段的存取功能。

## 技術棧

- **框架**：Flask (Python)
- **資料庫**：Microsoft SQL Server (SQLEXPRESS)
- **驅動**：pyodbc + ODBC Driver 17

## 專案結構

```
baseballAPI/
├── app.py                  # Flask 主程式，定義所有路由
├── config.py               # 資料庫連線設定（不納入版控）
├── config.example.py       # 設定檔範本
├── requirements.txt        # Python 套件清單
├── testingScript.py        # 爬蟲腳本（抓取 CPBL 比賽資料）
├── controllers/
│   ├── clip_controller.py  # Clip API 邏輯
│   └── video_controller.py # Video API 邏輯
├── models/
│   ├── clip_model.py       # Clip 資料庫操作
│   └── video_model.py      # Video 資料庫操作
└── static/
    └── video/              # 存放比賽影片（不納入版控）
```

## 安裝與啟動

### 1. 安裝套件

```bash
pip install -r requirements.txt
```

### 2. 設定資料庫連線

複製範本並填入你的 SQL Server 設定：

```bash
cp config.example.py config.py
```

編輯 `config.py`：

```python
DB_NAME = 'baseball_highlights_db'

DB_CONFIG = (
    "Driver={ODBC Driver 17 for SQL Server};"
    "Server=.\\SQLEXPRESS;"
    f"Database={DB_NAME};"
    "UID=你的帳號;"
    "PWD=你的密碼;"
    "Encrypt=no;"
)
```

### 3. 啟動伺服器

```bash
python app.py
```

預設運行於 `http://localhost:5000`

---

## API 文件

### Video（影片）

#### 新增影片紀錄

```
POST /api/video
```

**Request Body**

```json
{
  "Date": "2023-04-25",
  "Season": "34",
  "Length": "03:12:45",
  "Video_Url": "http://localhost:5000/static/video/game.mp4",
  "HomeTeamName": "味全龍",
  "AwayTeamName": "統一獅"
}
```

**Response** `201`

```json
{
  "message": "影片與比賽資料儲存成功",
  "Vid": 1,
  "Gid": 1
}
```

---

#### 查詢影片 ID

```
POST /api/video/find-id
```

**Request Body**

```json
{
  "Date": "2023-04-25",
  "HomeTeamName": "味全龍",
  "AwayTeamName": "統一獅"
}
```

**Response** `200`

```json
{
  "Vid": 1,
  "message": "找到對應影片 ID"
}
```

---

### Clip（關鍵片段）

#### 取得片段資訊

```
GET /api/clip/<clip_id>
```

**Response** `200`

```json
{
  "clip_id": 1,
  "event": "三振",
  "video_url": "http://localhost:5000/static/video/game.mp4#t=3600,3615",
  "start_at": 3600.0,
  "end_at": 3615.0,
  "duration": 15.0
}
```

---

#### 新增關鍵片段

```
POST /api/clip
```

**Request Body**

```json
{
  "Vid": 1,
  "Inning": 5,
  "EventType": "全壘打",
  "start_time": "01:00:00",
  "end_time": "01:00:15",
  "pitcher_name": "投手姓名",
  "batter_name": "打者姓名",
  "asrfile": "asr_output.json",
  "game_state": {
    "pre":  { "b": 2, "s": 1, "o": 1, "away_score": 2, "home_score": 3 },
    "post": { "b": 0, "s": 0, "o": 1, "away_score": 2, "home_score": 4 }
  }
}
```

**Response** `201`

```json
{
  "message": "關鍵片段儲存成功",
  "Clipid": 42
}
```

---

#### 搜尋關鍵片段

```
POST /api/clip/search
```

所有欄位皆為選填，不填代表搜尋全部。

**Request Body**

```json
{
  "pitcher_name": "王志煜",
  "batter_name": "林安可",
  "event_type": "全壘打",
  "season": "34"
}
```

**Response** `200`

```json
{
  "status": "success",
  "count": 2,
  "data": [
    {
      "clip_id": 5,
      "event": "全壘打",
      "inning": "第 5 局",
      "date": "2023-04-25",
      "season": "34",
      "teams": { "home": "味全龍", "away": "統一獅" },
      "matchup": { "pitcher": "王志煜", "batter": "林安可" },
      "game_state": {
        "before": { "balls": 2, "strikes": 1, "outs": 1, "score": "統一獅 2 : 3 味全龍" },
        "after":  { "balls": 0, "strikes": 0, "outs": 1, "score": "統一獅 2 : 4 味全龍" }
      },
      "video_url": "http://localhost:5000/static/video/game.mp4#t=3600,3615"
    }
  ]
}
```

---

## 資料庫 Schema（概覽）

| 資料表 | 說明 |
|--------|------|
| `Team` | 球隊資料 |
| `Player` | 球員資料 |
| `Game` | 比賽資料（日期、季度、主客隊） |
| `Video` | 影片檔案紀錄 |
| `Clip` | 關鍵片段（關聯比賽狀態、球員） |
| `GameState` | 球賽狀態（球數、好球數、出局數、比分） |
