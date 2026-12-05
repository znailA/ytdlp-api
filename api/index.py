
import os
import socket
import ipaddress
from urllib.parse import urlparse

import yt_dlp
from flask import Flask, request, jsonify

app = Flask(__name__)

API_KEY = os.environ.get("API_KEY", "")

def authorize():
    if not API_KEY:
        return False

    supplied = request.headers.get("X-API-Key", "")
    return supplied == API_KEY


def validate_url(url):
    if not url:
        raise ValueError("URL is required")

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS URLs are allowed")

    host = parsed.hostname

    if not host:
        raise ValueError("Invalid hostname")

    if host.lower() in ("localhost",):
        raise ValueError("Local addresses are not allowed")

    try:
        addresses = socket.getaddrinfo(
            host, None, type=socket.SOCK_STREAM
        )

        if not addresses:
            raise ValueError("Host could not be resolved")

        for item in addresses:
            ip = ipaddress.ip_address(item[4][0])

            if not ip.is_global:
                raise ValueError("Private IP addresses are blocked")

    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not validate destination host")

    return url


def extract_video(url):
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 15,
        "retries": 1,
        "extractor_retries": 1,
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


def clean_format(f):
    return {
        "format_id": f.get("format_id"),
        "format": f.get("format"),
        "ext": f.get("ext"),
        "url": f.get("url"),
        "protocol": f.get("protocol"),
        "width": f.get("width"),
        "height": f.get("height"),
        "resolution": f.get("resolution"),
        "fps": f.get("fps"),
        "filesize": f.get("filesize"),
        "filesize_approx": f.get("filesize_approx"),
        "vcodec": f.get("vcodec"),
        "acodec": f.get("acodec"),
        "tbr": f.get("tbr"),
    }


def video_result(info):
    formats = [
        clean_format(f)
        for f in info.get("formats", [])
        if f.get("url")
    ]

    best = info.get("url")

    if not best:
        candidates = [
            f for f in formats
            if f["url"] and f["vcodec"] != "none"
            and f["acodec"] != "none"
        ]

        if candidates:
            candidates.sort(
                key=lambda f: (
                    f.get("height") or 0,
                    f.get("tbr") or 0
                )
            )
            best = candidates[-1]["url"]

    return {
        "success": True,
        "id": info.get("id"),
        "title": info.get("title"),
        "description": info.get("description"),
        "thumbnail": info.get("thumbnail"),
        "uploader": info.get("uploader"),
        "channel": info.get("channel"),
        "webpage_url": info.get("webpage_url"),
        "extractor": info.get("extractor"),
        "duration": info.get("duration"),
        "duration_string": info.get("duration_string"),
        "view_count": info.get("view_count"),
        "like_count": info.get("like_count"),
        "upload_date": info.get("upload_date"),
        "direct_url": best,
        "formats_count": len(formats),
        "formats": formats,
    }


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "name": "YT-DLP API",
        "version": "1.0",
        "status": "online",
        "endpoints": [
            "/api/info?url=",
            "/api/formats?url=",
            "/api/extract?url="
        ]
    })


@app.route("/api/<action>", methods=["GET", "POST"])
def api(action):

    if not authorize():
        return jsonify({
            "success": False,
            "error": "Unauthorized: Invalid API key"
        }), 401

    if action not in ("info", "formats", "extract"):
        return jsonify({
            "success": False,
            "error": "Unknown endpoint"
        }), 404

    data = request.get_json(silent=True) or {}

    url = request.args.get("url") or data.get("url")

    try:
        url = validate_url(url)
        info = extract_video(url)
        result = video_result(info)

        if action == "formats":
            result = {
                "success": True,
                "title": result["title"],
                "formats_count": result["formats_count"],
                "formats": result["formats"]
            }

        elif action == "extract":
            result = {
                "success": True,
                "title": result["title"],
                "direct_url": result["direct_url"],
                "formats": result["formats"]
            }

        return jsonify(result)

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400


@app.errorhandler(404)
def not_found(e):
    return jsonify({
        "success": False,
        "error": "Not found"
    }), 404
