"""
Everything Save - server (Python + Flask + yt-dlp)

Install:  pip install flask yt-dlp
          (ffmpeg bhi install karein: HD video aur MP3 ke liye)
Run:      python app.py
Open:     http://localhost:5000
"""
import ipaddress
import os
import shutil
import socket
import tempfile
from urllib.parse import urlparse, quote

import yt_dlp
from flask import (Flask, request, jsonify, send_file,
                   send_from_directory, after_this_request)

app = Flask(__name__)
HERE = os.path.dirname(os.path.abspath(__file__))
HAS_FFMPEG = shutil.which("ffmpeg") is not None

if HAS_FFMPEG:
    FORMATS = {
        "best": "bv*+ba/b",
        "720": "bv*[height<=720]+ba/b[height<=720]/b",
        "360": "bv*[height<=360]+ba/b[height<=360]/b",
        "mp3": "ba/b",
    }
else:
    FORMATS = {
        "best": "b[ext=mp4]/b",
        "720": "b[height<=720][ext=mp4]/b[height<=720]/b",
        "360": "b[height<=360][ext=mp4]/b[height<=360]/b",
    }
LABELS = {"best": "Best quality (MP4)", "720": "720p",
          "360": "360p", "mp3": "Audio only (MP3)"}


def allowed(url):
    """Koi bhi public http/https site chalegi. Local/private addresses band hain."""
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        for res in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(res[4][0])
            if (ip.is_private or ip.is_loopback or ip.is_link_local
                    or ip.is_reserved or ip.is_multicast):
                return False
        return True
    except Exception:
        return False


@app.route("/")
def home():
    return send_from_directory(HERE, "index.html")


@app.post("/api/info")
def info():
    url = ((request.get_json(silent=True) or {}).get("url") or "").strip()
    if not allowed(url):
        return jsonify(error="This link is not valid or not allowed."), 400
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "noplaylist": True,
                               "skip_download": True}) as y:
            d = y.extract_info(url, download=False)
    except Exception as e:
        msg = str(e).replace("ERROR: ", "")
        print("INFO ERROR:", msg, flush=True)
        return jsonify(error=msg[:300]), 422

    q = quote(url, safe="")
    return jsonify(
        title=d.get("title"),
        thumbnail=d.get("thumbnail"),
        formats=[{"label": LABELS[k], "url": f"/api/file?u={q}&q={k}"}
                 for k in FORMATS],
    )


@app.get("/api/file")
def file():
    url = request.args.get("u", "")
    q = request.args.get("q", "best")
    if not allowed(url) or q not in FORMATS:
        return "Bad request", 400

    tmp = tempfile.mkdtemp()
    opts = {
        "quiet": True,
        "noplaylist": True,
        "format": FORMATS[q],
        "outtmpl": os.path.join(tmp, "video.%(ext)s"),
    }
    if HAS_FFMPEG:
        opts["merge_output_format"] = "mp4"
    if q == "mp3":
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]

    try:
        with yt_dlp.YoutubeDL(opts) as y:
            y.download([url])
        name = os.listdir(tmp)[0]
        path = os.path.join(tmp, name)
    except Exception as e:
        print("FILE ERROR:", e, flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
        return "Could not download this video.", 422

    @after_this_request
    def cleanup(resp):
        resp.call_on_close(lambda: shutil.rmtree(tmp, ignore_errors=True))
        return resp

    return send_file(path, as_attachment=True,
                     download_name="everything-save-" + name)


if __name__ == "__main__":
    if not HAS_FFMPEG:
        print("NOTE: ffmpeg nahi mila, is liye HD merge aur MP3 band hain.")
    print("Open: http://localhost:5000")
    app.run(host="0.0.0.0", port=5000)
