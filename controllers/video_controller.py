from flask import jsonify
from models.video_model import VideoModel

class VideoController:
    @staticmethod
    def add_video_resource(data):
        required = ['Date', 'Season', 'Length', 'Video_Url', 'HomeTeamName', 'AwayTeamName']
        if not all(k in data for k in required):
            return jsonify({"error": "請填寫完整比賽資訊與球隊名稱"}), 400

        result = VideoModel.insert_game_and_video_friendly(data)
        
        if result and "error" in result:
            return jsonify({"error": result['error']}), 404
        elif result:
            return jsonify({
                "message": "影片與比賽資料儲存成功",
                "Vid": result['vid'],
                "Gid": result['gid']
            }), 201
        else:
            return jsonify({"error": "系統錯誤或該場比賽已有影片存檔"}), 500
        
    @staticmethod
    def find_video_id(data):
        date = data.get('Date')
        home = data.get('HomeTeamName')
        away = data.get('AwayTeamName')

        if not all([date, home, away]):
            return jsonify({"error": "請提供完整的 JSON 欄位: Date, HomeTeamName, AwayTeamName"}), 400

        vid = VideoModel.get_vid_by_game_info(date, home, away)
        
        if vid:
            return jsonify({
                "Vid": vid,
                "message": "找到對應影片 ID"
            }), 200
        else:
            return jsonify({"error": "找不到符合該日期與球隊的影片記錄"}), 404