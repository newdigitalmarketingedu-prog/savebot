"""
SaveBot - Descargador de videos de TikTok, Instagram, Facebook y YouTube.
Sin marca de agua, en la mejor calidad disponible, y MP3 con velocidad ajustable.

Uso:
    pip install -r requirements.txt
    python server.py
Luego abre http://localhost:5000 en el navegador.
"""
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

from flask import Flask, jsonify, request, send_file, send_from_directory
import yt_dlp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)

SUPPORTED = {
    "tiktok": re.compile(r"(^|\.)tiktok\.com$"),
    "instagram": re.compile(r"(^|\.)instagram\.com$"),
    "facebook": re.compile(r"(^|\.)(facebook\.com|fb\.watch|fb\.com)$"),
    "youtube": re.compile(r"(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$"),
}

# Formato: mejor video + mejor audio, evitando las versiones con marca de agua
# (TikTok marca esas variantes con "watermarked" en format_note).
FORMAT_VIDEO = (
    "bv*[format_note!*=atermark]+ba/"
    "b[format_note!*=atermark]/"
    "bv*+ba/b"
)
FORMAT_AUDIO = "ba/b"
# Máxima resolución; a igual resolución preferimos H.264 + AAC (se reproduce en cualquier sitio).
FORMAT_SORT = ["res", "vcodec:h264", "acodec:m4a"]
MIN_SPEED, MAX_SPEED = 0.5, 2.0

# Cookies opcionales (tu sesión) para videos restringidos o privados.
# En Render: Environment > Secret Files > cookies.txt  (queda en /etc/secrets/cookies.txt)
COOKIES_CANDIDATES = [
    os.environ.get("COOKIES_FILE", ""),
    "/etc/secrets/cookies.txt",
    os.path.join(BASE_DIR, "cookies.txt"),
]


def detect_platform(url: str):
    m = re.match(r"^https?://([^/?#]+)", url.strip(), re.I)
    if not m:
        return None
    host = m.group(1).lower().split(":")[0]
    for name, rx in SUPPORTED.items():
        if rx.search(host):
            return name
    return None


def base_opts():
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
            )
        },
    }
    for path in COOKIES_CANDIDATES:
        if path and os.path.isfile(path):
            # yt-dlp reescribe el archivo de cookies: usamos una copia temporal
            tmp = os.path.join(tempfile.gettempdir(), "savebot_cookies.txt")
            shutil.copyfile(path, tmp)
            opts["cookiefile"] = tmp
            break
    return opts


def friendly_error(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    if "login" in low or "private" in low or "cookies" in low:
        return ("Este contenido es privado o pide iniciar sesión. "
                "Pon un archivo cookies.txt junto a server.py (ver README).")
    if "unsupported url" in low:
        return "Ese enlace no es compatible. Usa un link de TikTok, Instagram, Facebook o YouTube."
    if "10231" in low or "10204" in low or "sensitive" in low:
        return ("TikTok tiene este video restringido y solo lo muestra con sesión iniciada. "
                "Añade tus cookies de TikTok (cookies.txt) al servidor para poder descargarlo (ver README).")
    if "not available" in low or "404" in low:
        return "El video no está disponible o fue eliminado."
    return "No pude procesar el enlace: " + msg.replace("ERROR: ", "")[:300]


def atempo_chain(speed: float) -> str:
    """ffmpeg atempo acepta 0.5-2.0 por filtro; encadenamos si hace falta."""
    parts = []
    while speed > 2.0:
        parts.append("atempo=2.0"); speed /= 2.0
    while speed < 0.5:
        parts.append("atempo=0.5"); speed /= 0.5
    parts.append(f"atempo={speed:.4f}")
    return ",".join(parts)


def change_speed(src: str, speed: float) -> str:
    """Cambia la velocidad del audio sin alterar el tono (como en YouTube)."""
    root, _ = os.path.splitext(src)
    dst = f"{root}_{speed:g}x.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", src,
         "-filter:a", atempo_chain(speed), "-vn", "-c:a", "libmp3lame", "-b:a", "320k", dst],
        check=True,
    )
    os.remove(src)
    return dst


def change_video_speed(src: str, speed: float) -> str:
    """Acelera o ralentiza un MP4 (imagen y sonido), manteniendo el tono de la voz."""
    root, _ = os.path.splitext(src)
    dst = f"{root}_{speed:g}x.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", src,
         "-filter_complex", f"[0:v]setpts=PTS/{speed:.4f}[v];[0:a]{atempo_chain(speed)}[a]",
         "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dst],
        check=True,
    )
    os.remove(src)
    return dst


def pick_preview(info):
    """Datos para mostrar en el chat."""
    entries = info.get("entries")
    if entries:  # carrusel / varios videos: usamos el primero con video
        for ent in entries:
            if ent and (ent.get("formats") or ent.get("url")):
                info = {**ent, "title": info.get("title") or ent.get("title")}
                break
    best_h = 0
    for f in info.get("formats") or []:
        if f.get("vcodec") not in (None, "none") and "atermark" not in (f.get("format_note") or ""):
            best_h = max(best_h, f.get("height") or 0)
    return {
        "title": info.get("title") or info.get("description") or "Video",
        "author": info.get("uploader") or info.get("creator") or info.get("channel") or "",
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "height": best_h or info.get("height"),
    }


@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


@app.post("/api/info")
def api_info():
    url = (request.get_json(silent=True) or {}).get("url", "").strip()
    platform = detect_platform(url)
    if not platform:
        return jsonify(ok=False, error="Pega un enlace válido de TikTok, Instagram, Facebook o YouTube."), 400
    try:
        with yt_dlp.YoutubeDL({**base_opts(), "skip_download": True}) as ydl:
            info = ydl.extract_info(url, download=False)
        return jsonify(ok=True, platform=platform, **pick_preview(info))
    except Exception as e:  # noqa: BLE001
        return jsonify(ok=False, error=friendly_error(e)), 422


def _cleanup_later(path, delay=120):
    def run():
        time.sleep(delay)
        shutil.rmtree(path, ignore_errors=True)
    threading.Thread(target=run, daemon=True).start()


@app.get("/api/download")
def api_download():
    url = request.args.get("url", "").strip()
    kind = request.args.get("kind", "video")
    try:
        speed = float(request.args.get("speed", "1"))
    except ValueError:
        speed = 1.0
    speed = min(max(speed, MIN_SPEED), MAX_SPEED)
    platform = detect_platform(url)
    if not platform:
        return jsonify(ok=False, error="Enlace no válido."), 400

    workdir = tempfile.mkdtemp(prefix="savebot_")
    outtmpl = os.path.join(workdir, f"{platform}_%(id)s.%(ext)s")
    opts = {**base_opts(), "outtmpl": outtmpl}
    if kind == "audio":
        opts["format"] = FORMAT_AUDIO
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320",
        }]
    else:
        opts["format"] = FORMAT_VIDEO
        opts["format_sort"] = FORMAT_SORT
        opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
        files = [f for f in os.listdir(workdir) if not f.endswith((".part", ".ytdl"))]
        if not files:
            raise RuntimeError("no se generó ningún archivo")
        files.sort(key=lambda f: os.path.getsize(os.path.join(workdir, f)), reverse=True)
        path = os.path.join(workdir, files[0])
        if abs(speed - 1.0) > 0.001:
            if kind == "audio":
                path = change_speed(path, speed)
            elif platform == "youtube":
                path = change_video_speed(path, speed)
            else:
                speed = 1.0
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(workdir, ignore_errors=True)
        return jsonify(ok=False, error=friendly_error(e)), 422

    _cleanup_later(workdir)
    ext = os.path.splitext(path)[1]
    tag = f"_{speed:g}x" if abs(speed - 1.0) > 0.001 else ""
    name = f"SaveBot_{platform}{tag}_{uuid.uuid4().hex[:6]}{ext}"
    return send_file(path, as_attachment=True, download_name=name)


if __name__ == "__main__":
    if not shutil.which("ffmpeg"):
        print("AVISO: ffmpeg no está instalado. El HD, el MP3 y el cambio de velocidad lo necesitan.")
    port = int(os.environ.get("PORT", 5000))
    print(f"SaveBot listo en http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, threaded=True)
