import os
import re
import subprocess
import logging

from core.ffmpeg_utils import get_ffmpeg_path

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS_DIR = os.path.join(BASE_DIR, "models")

MODEL_URLS = {
    "tiny": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin",
    "base": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin",
    "small": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin"
}

def ensure_whisper_model(model_name="tiny"):
    """Ensures the specified whisper model exists locally (tiny, base, or small)."""
    os.makedirs(MODELS_DIR, exist_ok=True)
    model_name = model_name.lower().strip()
    if model_name not in MODEL_URLS:
        model_name = "tiny"

    model_file = os.path.join(MODELS_DIR, f"ggml-{model_name}.bin")
    if os.path.exists(model_file) and os.path.getsize(model_file) > 10_000_000:
        return model_file

    url = MODEL_URLS[model_name]
    print(f" [+] Downloading Whisper {model_name} model (~{round(os.path.getsize(model_file) if os.path.exists(model_file) else 75, 1)}MB)...")
    import urllib.request
    urllib.request.urlretrieve(url, model_file)
    return model_file

def escape_ass_text(text):
    """
    Escapes text for ASS subtitle format.
    Braces { and } are reserved for ASS override tags; newlines break lines.
    """
    if not text:
        return ""
    text = str(text)
    text = text.replace("\\", "")
    text = text.replace("{", "(").replace("}", ")")
    text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    return text.strip()

def parse_srt_time(time_str):
    """Converts 00:01:23,450 to float seconds."""
    time_str = time_str.strip().replace(",", ".")
    parts = time_str.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    elif len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    return 0.0

def format_ass_time(seconds):
    """Formats float seconds into ASS time format: H:MM:SS.cs"""
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def transcribe_clip_native_whisper(video_path, start_time=0.0, end_time=None, model_name="tiny", language="auto"):
    """
    Transcribes audio using FFmpeg's native whisper.cpp filter.
    100% crash-proof C++ engine, zero API tokens, offline processing.
    """
    ffmpeg = get_ffmpeg_path()
    model_file = ensure_whisper_model(model_name)
    escaped_model = os.path.abspath(model_file).replace("\\", "/").replace(":", "\\:")

    out_srt = os.path.join(os.path.dirname(video_path), f"temp_{os.getpid()}_{hash(video_path) & 0xffff}.srt")
    escaped_srt = os.path.abspath(out_srt).replace("\\", "/").replace(":", "\\:")

    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    cmd = [ffmpeg, "-y", "-threads", "0"]
    if start_time > 0:
        cmd += ["-ss", str(start_time)]
    if end_time is not None:
        dur = max(0.5, end_time - start_time)
        cmd += ["-t", str(dur)]

    cmd += ["-vn", "-i", video_path]

    whisper_filter_parts = [
        f"model='{escaped_model}'",
        f"format=srt",
        f"destination='{escaped_srt}'",
        "use_gpu=false"
    ]

    if language and language.lower() not in ["auto", "auto-detect"]:
        whisper_filter_parts.append(f"language='{language.lower().strip()}'")

    whisper_filter = ":".join(whisper_filter_parts)

    cmd += [
        "-vn",
        "-af", f"whisper={whisper_filter}",
        "-f", "null",
        "-"
    ]

    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
        if proc.returncode != 0:
            logging.warning(f"Whisper filter non-zero return: {proc.stderr[-300:]}")
    except Exception as e:
        logging.error(f"Whisper transcription error on {video_path}: {e}")
        return []

    phrases = []
    if os.path.exists(out_srt):
        try:
            with open(out_srt, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()

            blocks = re.split(r'\n\s*\n', content.strip())
            for block in blocks:
                lines = [l.strip() for l in block.splitlines() if l.strip()]
                if len(lines) >= 3 and "-->" in lines[1]:
                    time_line = lines[1]
                    s_str, e_str = time_line.split("-->")
                    s_sec = parse_srt_time(s_str)
                    e_sec = parse_srt_time(e_str)
                    text = " ".join(lines[2:]).strip()
                    if text and not text.startswith("["):
                        phrases.append({
                            "start": s_sec,
                            "end": e_sec,
                            "text": escape_ass_text(text)
                        })
        except Exception as read_err:
            logging.error(f"Error parsing generated SRT {out_srt}: {read_err}")
        finally:
            try:
                os.remove(out_srt)
            except Exception:
                pass

    return phrases

def generate_stylish_ass_from_phrases(
    phrases,
    output_ass_path,
    color_theme="yellow",
    placement="safe_lower",
    top_banner_text=None,
    total_clip_duration=30.0,
    aspect_mode="vertical_blur"
):
    """
    Generates ASS subtitles with Hormozi / CapCut dynamic Word-by-Word Active Highlighting,
    aspect-ratio aware scaling, safe margins, and optional Top Hook Headline Banner.
    """
    theme_colors = {
        "yellow": "&H0000FFFF",  # Bright Yellow
        "lime": "&H0000FF00",    # Neon Green
        "cyan": "&H00FFFF00",    # Electric Cyan
        "white": "&H00FFFFFF",   # Crisp White
        "red": "&H003333FF"      # Action Red
    }
    highlight_col = theme_colors.get(color_theme, "&H0000FFFF")
    white_col = "&H00FFFFFF"

    # Dynamic canvas and margin scaling based on aspect mode
    if aspect_mode == "square":
        res_x, res_y = 1080, 1080
        fontsize = 52
        margin_v = 180 if placement == "safe_lower" else (500 if placement == "center" else 100)
        banner_margin = 100
        banner_font = 40
    elif aspect_mode == "original":
        res_x, res_y = 1920, 1080
        fontsize = 54
        margin_v = 160 if placement == "safe_lower" else (480 if placement == "center" else 90)
        banner_margin = 100
        banner_font = 42
    else:  # vertical_blur or vertical_crop (9:16)
        res_x, res_y = 1080, 1920
        fontsize = 64
        margin_v = 380 if placement == "safe_lower" else (900 if placement == "center" else 160)
        banner_margin = 160
        banner_font = 46

    ass_header = f"""[Script Info]
Title: SmartClip Styled Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: {res_x}
PlayResY: {res_y}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{fontsize},{white_col},&H00000000,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,3,2,40,40,{margin_v},1
Style: TopBanner,Arial,{banner_font},&H00FFFFFF,&H00000000,&H00000000,&H000000FF,-1,0,0,0,100,100,0,0,3,12,0,8,40,40,{banner_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []

    # 1. Top Hook Headline Banner
    if top_banner_text and str(top_banner_text).strip():
        clean_banner = escape_ass_text(str(top_banner_text)).upper()
        end_str = format_ass_time(total_clip_duration)
        events.append(f"Dialogue: 1,0:00:00.00,{end_str},TopBanner,,0,0,0,,{clean_banner}")

    # 2. Dynamic Hormozi / CapCut Word-by-Word Highlight Captions
    for p in phrases:
        raw_words = p["text"].split()
        if not raw_words:
            continue

        words = [escape_ass_text(w).upper() for w in raw_words if escape_ass_text(w)]
        if not words:
            continue

        chunk_size = 3
        tot_dur = max(0.5, p["end"] - p["start"])
        dur_per_word = tot_dur / len(words)

        for chunk_idx in range(0, len(words), chunk_size):
            chunk_words = words[chunk_idx:chunk_idx + chunk_size]
            chunk_start = p["start"] + (chunk_idx * dur_per_word)
            chunk_end = min(p["end"], chunk_start + (len(chunk_words) * dur_per_word))

            # Emit word-by-word active highlight dialogues
            for w_local_i, target_word in enumerate(chunk_words):
                w_start = chunk_start + (w_local_i * dur_per_word)
                w_end = min(chunk_end, w_start + dur_per_word)

                highlighted_parts = []
                for j, w in enumerate(chunk_words):
                    if j == w_local_i:
                        # Active speaking word illuminated with bright accent color
                        highlighted_parts.append(f"{{\\c{highlight_col}}}{w}{{\\c{white_col}}}")
                    else:
                        highlighted_parts.append(w)

                styled_line = " ".join(highlighted_parts)
                events.append(f"Dialogue: 0,{format_ass_time(w_start)},{format_ass_time(w_end)},Default,,0,0,0,,{styled_line}")

    full_ass = ass_header + "\n".join(events) + "\n"
    os.makedirs(os.path.dirname(os.path.abspath(output_ass_path)), exist_ok=True)
    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write(full_ass)

    return output_ass_path

# Backward Compatibility Aliases for cli.py and legacy callers
def transcribe_clip_audio(video_path, start_time=0.0, end_time=None, model_size="tiny", language="auto"):
    return transcribe_clip_native_whisper(video_path, start_time, end_time, model_name=model_size, language=language)

def generate_stylish_ass_subtitles(phrases, output_ass_path, color_theme="yellow", placement="safe_lower", top_banner_text=None, total_clip_duration=30.0, aspect_mode="vertical_blur"):
    return generate_stylish_ass_from_phrases(phrases, output_ass_path, color_theme, placement, top_banner_text, total_clip_duration, aspect_mode)
