import os
import subprocess
import json
import re

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASCADE_PATH = os.path.join(BASE_DIR, "models", "haarcascade_frontalface_default.xml")

def get_ffmpeg_path():
    """Returns absolute path to bundled or system ffmpeg executable."""
    bundled_ffmpeg = os.path.join(BASE_DIR, "bin", "ffmpeg.exe")
    if os.path.exists(bundled_ffmpeg):
        return bundled_ffmpeg

    local_app_ffmpeg = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1-full_build\bin\ffmpeg.exe")
    if os.path.exists(local_app_ffmpeg):
        return local_app_ffmpeg

    import shutil
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg

    return "ffmpeg"

def get_ffprobe_path():
    """Returns absolute path to bundled or system ffprobe executable."""
    bundled_ffprobe = os.path.join(BASE_DIR, "bin", "ffprobe.exe")
    if os.path.exists(bundled_ffprobe):
        return bundled_ffprobe

    local_app_ffprobe = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-7.1-full_build\bin\ffprobe.exe")
    if os.path.exists(local_app_ffprobe):
        return local_app_ffprobe

    import shutil
    sys_ffprobe = shutil.which("ffprobe")
    if sys_ffprobe:
        return sys_ffprobe

    return "ffprobe"

def get_video_info(video_path):
    """Returns metadata about a video file (duration, resolution, fps, audio presence)."""
    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path
    ]

    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
        if result.returncode != 0:
            return get_video_info_fallback(video_path)
        data = json.loads(result.stdout)
    except Exception:
        return get_video_info_fallback(video_path)

    format_data = data.get("format", {})
    streams = data.get("streams", [])

    video_stream = None
    audio_stream = None

    for s in streams:
        if s.get("codec_type") == "video" and not video_stream:
            video_stream = s
        elif s.get("codec_type") == "audio" and not audio_stream:
            audio_stream = s

    if not video_stream:
        return get_video_info_fallback(video_path)

    duration = float(format_data.get("duration", video_stream.get("duration", 0)))
    width = int(video_stream.get("width", 1920))
    height = int(video_stream.get("height", 1080))

    fps_str = video_stream.get("r_frame_rate", "30/1")
    try:
        num, den = map(int, fps_str.split("/"))
        fps = num / den if den != 0 else 30.0
    except Exception:
        fps = 30.0

    file_size_mb = os.path.getsize(video_path) / (1024 * 1024) if os.path.exists(video_path) else 0

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "has_audio": audio_stream is not None,
        "size_mb": round(file_size_mb, 2),
        "format": format_data.get("format_name", "unknown")
    }

def get_video_info_fallback(video_path):
    """Fallback using ffmpeg -i when ffprobe is absent."""
    ffmpeg = get_ffmpeg_path()
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    result = subprocess.run(
        [ffmpeg, "-i", video_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        startupinfo=startupinfo
    )
    stderr = result.stderr

    duration = 0.0
    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", stderr)
    if dur_match:
        h, m, s = dur_match.groups()
        duration = int(h) * 3600 + int(m) * 60 + float(s)

    width, height = 1920, 1080
    res_match = re.search(r",\s*(\d{3,4})x(\d{3,4})", stderr)
    if res_match:
        width = int(res_match.group(1))
        height = int(res_match.group(2))

    has_audio = "Audio:" in stderr
    file_size_mb = os.path.getsize(video_path) / (1024 * 1024) if os.path.exists(video_path) else 0

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": 30.0,
        "has_audio": has_audio,
        "size_mb": round(file_size_mb, 2),
        "format": "video"
    }

def format_seconds(seconds):
    """Formats float seconds into HH:MM:SS or MM:SS string."""
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:05.2f}"
    return f"{m:02d}:{s:05.2f}"

def parse_timestamp(ts_str):
    """Parses timestamps like '01:23.5', '1:23:45', or '45' into seconds."""
    ts_str = str(ts_str).strip()
    if not ts_str:
        return 0.0
    try:
        return float(ts_str)
    except ValueError:
        pass
    parts = ts_str.split(":")
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    elif len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0

def detect_speaker_face_center(video_path, start_time, duration, in_w, in_h):
    """
    Uses OpenCV and shipped haarcascade_frontalface_default.xml to locate the active speaker
    for smart face-centered vertical cropping (ideal for podcasts and talking-head shorts).
    Returns horizontal crop center X coordinate.
    """
    if not os.path.exists(CASCADE_PATH):
        return in_w / 2.0

    try:
        import cv2
        face_cascade = cv2.CascadeClassifier(CASCADE_PATH)
        if face_cascade.empty():
            return in_w / 2.0

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return in_w / 2.0

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        sample_times = [
            start_time + 0.5,
            start_time + min(duration * 0.3, 5.0),
            start_time + min(duration * 0.6, 10.0)
        ]

        detected_centers = []
        for t in sample_times:
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t * 1000.0))
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            # Detect faces with reasonable scale factor
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=4, minSize=(60, 60))
            if len(faces) > 0:
                # Find largest face (primary speaker)
                largest = max(faces, key=lambda f: f[2] * f[3])
                fx, fy, fw, fh = largest
                center_x = fx + (fw / 2.0)
                detected_centers.append(center_x)

        cap.release()

        if detected_centers:
            # Median center to avoid flicker
            detected_centers.sort()
            return detected_centers[len(detected_centers) // 2]
    except Exception:
        pass

    return in_w / 2.0

def export_clip(
    input_path,
    output_path,
    start_time,
    end_time,
    aspect_mode="vertical_blur",
    target_width=1080,
    target_height=1920,
    lossless_if_possible=False,
    crf=22,
    preset="ultrafast",
    subtitles_ass_path=None,
    add_progress_bar=True,
    progress_bar_color="yellow",
    enhance_audio=True
):
    """
    Exports a professional YouTube Shorts/Reels clip from start_time to end_time with Turbo speed.
    Features:
      - 9:16 vertical layout (Ultra-fast bilinear bokeh blur or smart face-tracked crop)
      - Universal -pix_fmt yuv420p for maximum device & platform compatibility
      - Retention progress bar across ALL aspect modes (vertical, square, original)
      - Fast broadcast dynamic audio normalization (dynaudnorm) & smooth crossfades
      - Multi-core CPU multithreading (-threads 0) for sub-second rendering
    """
    ffmpeg = get_ffmpeg_path()
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    duration = max(0.5, end_time - start_time)

    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    # Escape subtitle path for Windows libass
    ass_filter_snippet = ""
    if subtitles_ass_path and os.path.exists(subtitles_ass_path):
        escaped_sub = os.path.abspath(subtitles_ass_path).replace("\\", "/").replace(":", "\\:")
        ass_filter_snippet = f"ass='{escaped_sub}'"

    # Color mapping for progress bar
    bar_hex_map = {
        "yellow": "yellow",
        "lime": "#00FF66",
        "cyan": "#00E5FF",
        "red": "#FF3366",
        "white": "white"
    }
    bar_color = bar_hex_map.get(progress_bar_color, "yellow")

    # Get input dimensions for smart cropping & canvas scaling
    info = get_video_info(input_path)
    in_w = info.get("width", 1920)
    in_h = info.get("height", 1080)

    stages = []
    out_w, out_h = target_width, target_height

    if aspect_mode == "vertical_blur":
        out_w, out_h = 1080, 1920
        # Ultra-fast silky bokeh blur (renders 10x faster with bilinear scaling)
        stages.append(
            f"[0:v]scale=180:320:force_original_aspect_ratio=increase,crop=180:320,"
            f"boxblur=luma_radius=5:luma_power=1,scale={out_w}:{out_h}:flags=fast_bilinear[bg];"
            f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease:flags=fast_bilinear[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v_base]"
        )
    elif aspect_mode == "vertical_crop":
        out_w, out_h = 1080, 1920
        # Smart speaker face-tracking crop using Haar cascade
        crop_w = int(min(in_w, in_h * (9.0 / 16.0)))
        crop_h = in_h
        face_center_x = detect_speaker_face_center(input_path, start_time, duration, in_w, in_h)
        crop_x = int(max(0, min(in_w - crop_w, face_center_x - (crop_w / 2.0))))
        stages.append(
            f"[0:v]crop={crop_w}:{crop_h}:{crop_x}:0,scale={out_w}:{out_h}:flags=fast_bilinear[v_base]"
        )
    elif aspect_mode == "square":
        out_w, out_h = 1080, 1080
        stages.append(
            f"[0:v]crop=min(iw\\,ih):min(iw\\,ih),scale={out_w}:{out_h}:flags=fast_bilinear[v_base]"
        )
    else:  # original
        out_w = in_w - (in_w % 2)
        out_h = in_h - (in_h % 2)
        stages.append(
            f"[0:v]scale={out_w}:{out_h}:flags=fast_bilinear[v_base]"
        )

    curr_v = "[v_base]"

    # Subtitles stage
    if ass_filter_snippet:
        stages.append(f"{curr_v}{ass_filter_snippet}[v_sub]")
        curr_v = "[v_sub]"

    # Retention Progress Bar across ALL aspect modes!
    if add_progress_bar:
        stages.append(
            f"color=c={bar_color}:s={out_w}x12:d={duration}[bar];"
            f"{curr_v}[bar]overlay=x='-w+(w*t/{duration})':y='main_h-12':shortest=1[v_out]"
        )
        curr_v = "[v_out]"
    else:
        stages.append(f"{curr_v}null[v_out]")
        curr_v = "[v_out]"

    filter_complex = ";".join(stages)

    cmd = [
        ffmpeg, "-y",
        "-ss", str(start_time),
        "-i", input_path,
        "-t", str(duration),
        "-filter_complex", filter_complex,
        "-map", "[v_out]",
        "-map", "0:a?"
    ]

    # Ultra-fast broadcast dynamic audio normalization + smooth crossfades
    if enhance_audio:
        fade_out_start = max(0.1, duration - 0.2)
        af = f"dynaudnorm=f=75:g=15:m=10.0,afade=t=in:ss=0:d=0.15,afade=t=out:st={fade_out_start}:d=0.15"
        cmd += ["-af", af]

    # Standard libx264 with universal yuv420p pixel format and multi-core multithreading
    cmd += [
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-crf", str(crf),
        "-preset", preset,
        "-tune", "fastdecode",
        "-threads", "0",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        output_path
    ]

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {proc.stderr[-500:]}")

    return os.path.exists(output_path) and os.path.getsize(output_path) > 0
