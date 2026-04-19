from flask import Flask, request, jsonify
from controllers.clip_controller import ClipController
from controllers.video_controller import VideoController

app = Flask(__name__)

# clip get by id
@app.route('/api/clip/<clip_id>', methods=['GET'])
def get_clip(clip_id):
    return ClipController.get_clip_info(clip_id)

# add new video
@app.route('/api/video', methods=['POST'])
def add_video():
    data = request.get_json()

    if not data:
        return jsonify({"error": "未接收到有效的 JSON 資料"}), 400
    
    return VideoController.add_video_resource(data)

# add new clip
@app.route('/api/clip', methods=['POST'])
def add_clip():
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON data"}), 400
    return ClipController.create_clip(data)

# find video id by game info
@app.route('/api/video/find-id', methods=['POST'])
def find_video_id():
    from flask import request
    data = request.get_json()
    if not data:
        return jsonify({"error": "缺少 JSON 請求內容"}), 400
    return VideoController.find_video_id(data)

# find clips by detailed conditions
@app.route('/api/clip/search', methods=['POST'])
def search_clips():
    """
    詳細條件搜尋關鍵片段
    Body: { pitcher_name, batter_name, event_type, season } (皆為選填)
    """
    data = request.get_json()
    # 即使 data 是空的 {} 也能執行，代表搜尋全部
    return ClipController.find_clips_detailed(data if data else {})

if __name__ == '__main__':
    app.run(debug=True, port=5000)