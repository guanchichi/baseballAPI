import os
import urllib.parse  # 處理特殊字元
from flask import jsonify
from models.clip_model import ClipModel

class ClipController:
    @staticmethod
    def get_clip_info(clip_id):
        data = ClipModel.get_clip_by_id(clip_id)
        
        if not data:
            return jsonify({"error": "Clip not found"}), 404
        
        def time_to_total_seconds(t):
            if t is None: return 0.0
            return (t.hour * 3600) + (t.minute * 60) + t.second + (t.microsecond / 1000000.0)

        start_seconds = time_to_total_seconds(data['start_time'])
        end_seconds = time_to_total_seconds(data['end_time'])

        raw_address = data["address"]
        filename = os.path.basename(raw_address)
        
        # 對檔名進行編碼（處理 # 和 中文）
        # 我們只編碼檔名，不編碼 /static/video/ 和 #t=
        safe_filename = urllib.parse.quote(filename)

        response = {
            "clip_id": data['clip_id'],
            "event": data['event_type'],
            "video_url": f"http://localhost:5000/static/video/{safe_filename}#t={start_seconds},{end_seconds}",
            "start_at": start_seconds,
            "end_at": end_seconds,
            "duration": round(end_seconds - start_seconds, 2)
        }
        return jsonify(response)
    
    @staticmethod
    def create_clip(data):
        try:
            # 1. 取得嵌套的狀態資料
            gs = data.get('game_state', {})
            pre = gs.get('pre', {})
            post = gs.get('post', {})

            # 2. 整理成 Model 需要的格式（保持嵌套結構傳遞）
            processed_data = {
                "Vid": int(data['Vid']),
                "Inning": int(data.get('Inning', 1)),
                "EventType": str(data['EventType']),
                "start_time": str(data['start_time']),
                "end_time": str(data['end_time']),
                "pitcher_name": data.get('pitcher_name'),
                "batter_name": data.get('batter_name'),
                "asrfile": data.get('asrfile'),
                "game_state": {
                    "pre": {
                        "b": int(pre.get('b', 0)),
                        "s": int(pre.get('s', 0)),
                        "o": int(pre.get('o', 0)),
                        "away_score": int(pre.get('away_score', 0)),
                        "home_score": int(pre.get('home_score', 0))
                    },
                    "post": {
                        "b": int(post.get('b', 0)),
                        "s": int(post.get('s', 0)),
                        "o": int(post.get('o', 0)),
                        "away_score": int(post.get('away_score', 0)),
                        "home_score": int(post.get('home_score', 0))
                    }
                }
            }
        except (KeyError, ValueError, TypeError) as e:
            return jsonify({"error": f"資料格式或型態錯誤: {str(e)}"}), 400

        new_id = ClipModel.insert_clip_safe(processed_data)
        
        if new_id:
            return jsonify({"message": "關鍵片段儲存成功", "Clipid": new_id}), 201
        return jsonify({"error": "資料庫儲存失敗"}), 500
    
    @staticmethod
    def find_clips_detailed(data):
        results = ClipModel.search_clips_detailed(data)
        
        if results is not None:
            return jsonify({
                "status": "success",
                "count": len(results),
                "data": results
            }), 200
        return jsonify({"status": "error", "message": "查詢失敗"}), 500