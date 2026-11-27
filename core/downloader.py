import os
import subprocess
import logging
import yt_dlp
from core.ffmpeg_utils import get_ffmpeg_path

def ensure_ffmpeg_in_path():
    ffmpeg_bin = get_ffmpeg_path()
    if os.path.exists(ffmpeg_bin):
        ffmpeg_dir = os.path.dirname(ffmpeg_bin)
        if ffmpeg_dir not in os.environ.get("PATH", ""):
            os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")

def extract_online_info(url):
    """
    Extracts online video metadata and direct stream URLs in 1-2 seconds.
    Downloads ZERO video files to disk (Zero AI Tokens, completely free).
    """
    ensure_ffmpeg_in_path()
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            title = info.get('title', 'Online_Video')
            duration = float(info.get('duration', 0) or 0)
            thumbnail = info.get('thumbnail', None)
            uploader = info.get('uploader', 'Unknown')
            video_id = info.get('id', 'online_vid')

            audio_stream_url = None
            audio_formats = [
                f for f in info.get('formats', [])
                if f.get('vcodec') == 'none' and f.get('acodec') != 'none' and f.get('url')
            ]
            if audio_formats:
                audio_stream_url = audio_formats[-1]['url']

            video_stream_url = None
            video_formats = [
                f for f in info.get('formats', [])
                if f.get('vcodec') != 'none' and f.get('url') and (f.get('height') or 0) <= 1080
            ]
            if video_formats:
                video_stream_url = video_formats[-1]['url']

            return {
                "id": video_id,
                "title": title,
                "duration": duration,
                "thumbnail": thumbnail,
                "uploader": uploader,
                "video_stream_url": video_stream_url,
                "audio_stream_url": audio_stream_url,
                "original_url": url,
                "is_online": True
            }
    except Exception as e:
        logging.error(f"extract_online_info failed for {url}: {e}")
        raise

def download_video_from_url(url, output_dir):
    """
    Downloads complete video from URL for CLI or offline batch clipping.
    """
    ensure_ffmpeg_in_path()
    os.makedirs(output_dir, exist_ok=True)
    out_tmpl = os.path.join(output_dir, "%(title).50s_%(id)s.%(ext)s")

    ydl_opts = {
        'format': 'bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': out_tmpl,
        'quiet': True,
        'no_warnings': True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        fname = ydl.prepare_filename(info)
        # Check actual saved extension
        if not os.path.exists(fname):
            for ext in ['.mp4', '.mkv', '.webm']:
                cand = os.path.splitext(fname)[0] + ext
                if os.path.exists(cand):
                    fname = cand
                    break

        return {
            "title": info.get("title", "Video"),
            "duration": float(info.get("duration", 0) or 0),
            "file_path": fname
        }

def download_video_slice(url, start_time, end_time, output_path, video_stream_url=None, audio_stream_url=None):
    """
    Downloads ONLY the specified [start_time, end_time] slice directly from the online stream!
    Multi-tier ultra-fast pipeline:
    1. Direct FFmpeg stream copy (-c copy) across direct URLs: Finishes in 1-2 SECONDS (Zero re-encoding)!
    2. Robust yt-dlp partial download fallback if direct stream URLs expire.
    """
    ensure_ffmpeg_in_path()
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    if os.path.exists(output_path):
        try:
            os.remove(output_path)
        except Exception:
            pass

    ffmpeg = get_ffmpeg_path()
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    dur = max(1.0, float(end_time) - float(start_time))

    # STRATEGY 1 (FASTEST - 1-2 SECONDS): Direct FFmpeg Stream Extraction
    try:
        v_url = video_stream_url
        a_url = audio_stream_url

        if not v_url or not a_url:
            ydl_info_opts = {'quiet': True, 'no_warnings': True}
            with yt_dlp.YoutubeDL(ydl_info_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                formats = info.get('formats', [])
                for f in reversed(formats):
                    if not v_url and f.get('vcodec') != 'none' and f.get('url') and (f.get('height') or 0) <= 1080:
                        v_url = f.get('url')
                    if not a_url and f.get('acodec') != 'none' and f.get('url'):
                        a_url = f.get('url')
                    if v_url and a_url:
                        break

        reconnect_args = ["-reconnect", "1", "-reconnect_at_eof", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]

        if v_url and a_url and v_url != a_url:
            cmd = [
                ffmpeg, "-y", "-threads", "0"
            ] + reconnect_args + [
                "-ss", str(start_time),
                "-i", v_url
            ] + reconnect_args + [
                "-ss", str(start_time),
                "-i", a_url,
                "-t", str(dur),
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c", "copy",
                "-avoid_negative_ts", "make_zero",
                output_path
            ]
        else:
            stream_url = v_url or a_url or url
            cmd = [
                ffmpeg, "-y", "-threads", "0"
            ] + reconnect_args + [
                "-ss", str(start_time),
                "-i", stream_url,
                "-t", str(dur),
                "-c", "copy",
                "-avoid_negative_ts", "make_zero",
                output_path
            ]

        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, startupinfo=startupinfo)
        if proc.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            return output_path
    except Exception as ex:
        logging.info(f"Direct stream copy passed to fallback: {ex}")

    # STRATEGY 2: yt-dlp partial download fallback
    try:
        s_int = max(0, int(start_time))
        e_int = max(s_int + 1, int(end_time + 1))
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'download_ranges': yt_dlp.utils.download_range_func(None, [(s_int, e_int)]),
            'outtmpl': output_path,
            'format': 'bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            'force_keyframes_at_cuts': False,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        if not os.path.exists(output_path) or os.path.getsize(output_path) < 1000:
            for ext in ['.mp4', '.mkv', '.webm']:
                cand = output_path + ext
                if os.path.exists(cand) and os.path.getsize(cand) > 1000:
                    os.replace(cand, output_path)
                    break

        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            return output_path
    except Exception as e:
        logging.error(f"Strategy 2 partial download failed: {e}")

    raise RuntimeError(f"Unable to download slice for ({start_time}s - {end_time}s)")
