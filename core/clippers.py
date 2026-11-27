import os
import subprocess
import re
import numpy as np
from core.ffmpeg_utils import get_ffmpeg_path, parse_timestamp

def detect_scenes_pyscenedetect(video_path, threshold=27.0, min_duration=10.0, max_duration=60.0):
    """
    Detects scenes using PySceneDetect ContentDetector.
    Merges very short shots into meaningful scenes and splits oversized scenes.
    """
    from scenedetect import open_video, SceneManager, ContentDetector

    video = open_video(video_path)
    scene_manager = SceneManager()
    scene_manager.add_detector(ContentDetector(threshold=threshold))
    scene_manager.detect_scenes(video)
    scene_list = scene_manager.get_scene_list()

    clips = []
    current_start = 0.0
    current_end = 0.0

    for i, scene in enumerate(scene_list):
        s_start = scene[0].get_seconds()
        s_end = scene[1].get_seconds()
        dur = s_end - s_start

        if i == 0:
            current_start = s_start
            current_end = s_end
        else:
            # If current accumulated scene is still shorter than min_duration, combine
            if (s_end - current_start) <= max_duration:
                current_end = s_end
                if (current_end - current_start) >= min_duration:
                    clips.append({
                        "id": len(clips) + 1,
                        "title": f"Scene_{len(clips) + 1}",
                        "start": round(current_start, 2),
                        "end": round(current_end, 2),
                        "duration": round(current_end - current_start, 2),
                        "type": "scene_detection"
                    })
                    current_start = s_end
                    current_end = s_end
            else:
                # Add current if valid
                if (current_end - current_start) >= 5.0:
                    clips.append({
                        "id": len(clips) + 1,
                        "title": f"Scene_{len(clips) + 1}",
                        "start": round(current_start, 2),
                        "end": round(current_end, 2),
                        "duration": round(current_end - current_start, 2),
                        "type": "scene_detection"
                    })
                current_start = s_start
                current_end = s_end

    # Add remainder
    if (current_end - current_start) >= 5.0:
        clips.append({
            "id": len(clips) + 1,
            "title": f"Scene_{len(clips) + 1}",
            "start": round(current_start, 2),
            "end": round(current_end, 2),
            "duration": round(current_end - current_start, 2),
            "type": "scene_detection"
        })

    return clips

def detect_audio_peaks(video_path, total_duration, clip_duration=30.0, top_k=5):
    """
    Analyzes audio RMS energy to find high-intensity/exciting/loud moments.
    Extracts clip_duration segments centered around the top peaks.
    """
    ffmpeg = get_ffmpeg_path()
    sample_rate = 8000  # Low sample rate is sufficient for energy envelope, fast analysis

    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    # Pipe 16-bit mono raw PCM to stdout
    cmd = [
        ffmpeg, "-y",
        "-i", video_path,
        "-vn",
        "-ac", "1",
        "-ar", str(sample_rate),
        "-f", "s16le",
        "-"
    ]

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            startupinfo=startupinfo,
            check=True
        )
        raw_audio = proc.stdout
    except Exception:
        return []

    if len(raw_audio) < 1000:
        return []

    audio_data = np.frombuffer(raw_audio, dtype=np.int16).astype(np.float32)
    # Window size: 1.0 second chunks
    win_samples = sample_rate
    num_windows = len(audio_data) // win_samples

    if num_windows < 2:
        return []

    # Calculate RMS per second
    windows = audio_data[:num_windows * win_samples].reshape(num_windows, win_samples)
    rms = np.sqrt(np.mean(windows**2, axis=1) + 1e-9)

    # Smooth the RMS curve with moving average of 3 seconds
    kernel_size = 3
    if len(rms) >= kernel_size:
        smooth_rms = np.convolve(rms, np.ones(kernel_size) / kernel_size, mode='same')
    else:
        smooth_rms = rms

    # Find candidate peaks: points higher than their immediate neighbors
    peak_indices = []
    for i in range(1, len(smooth_rms) - 1):
        if smooth_rms[i] > smooth_rms[i - 1] and smooth_rms[i] > smooth_rms[i + 1]:
            peak_indices.append((smooth_rms[i], i))

    if not peak_indices:
        # Fallback to sorting by highest volume
        peak_indices = [(smooth_rms[i], i) for i in range(len(smooth_rms))]

    # Sort peaks by energy descending
    peak_indices.sort(key=lambda x: x[0], reverse=True)

    selected_clips = []
    half_clip = clip_duration / 2.0

    for energy, sec_idx in peak_indices:
        peak_time = float(sec_idx)

        # Center clip around peak, biased 40% before and 60% after for natural flow
        start = max(0.0, peak_time - (clip_duration * 0.4))
        end = min(total_duration, start + clip_duration)
        if end - start < clip_duration and start > 0:
            start = max(0.0, end - clip_duration)

        # Ensure no heavy overlap with already selected clips (>50% overlap)
        overlap = False
        for c in selected_clips:
            c_start, c_end = c["start"], c["end"]
            overlap_dur = max(0.0, min(end, c_end) - max(start, c_start))
            if overlap_dur > (clip_duration * 0.4):
                overlap = True
                break

        if not overlap:
            selected_clips.append({
                "id": len(selected_clips) + 1,
                "title": f"Highlight_{len(selected_clips) + 1}_({int(energy // 100)}p)",
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(end - start, 2),
                "peak_time": round(peak_time, 2),
                "type": "audio_peak"
            })

        if len(selected_clips) >= top_k:
            break

    # Sort clips chronologically by start time
    selected_clips.sort(key=lambda x: x["start"])
    for i, c in enumerate(selected_clips):
        c["id"] = i + 1
        c["title"] = f"Highlight_Clip_{i + 1}"

    return selected_clips

def detect_silence_speech_clips(video_path, total_duration, target_duration=45.0, min_duration=15.0, max_duration=60.0):
    """
    Detects silence using ffmpeg silencedetect.
    Extracts continuous speech sections so clips cut at natural pauses instead of mid-word.
    """
    ffmpeg = get_ffmpeg_path()
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    cmd = [
        ffmpeg, "-i", video_path,
        "-af", "silencedetect=noise=-30dB:d=0.5",
        "-f", "null",
        "-"
    ]

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo)
    output = proc.stderr

    # Parse silence_start and silence_end
    silences = []
    current_silence_start = None

    for line in output.splitlines():
        if "silence_start:" in line:
            m = re.search(r"silence_start:\s*(\d+(\.\d+)?)", line)
            if m:
                current_silence_start = float(m.group(1))
        elif "silence_end:" in line:
            m = re.search(r"silence_end:\s*(\d+(\.\d+)?)", line)
            if m and current_silence_start is not None:
                silence_end = float(m.group(1))
                silences.append((current_silence_start, silence_end))
                current_silence_start = None

    # Derive speech segments between silences
    speech_segments = []
    last_end = 0.0

    for s_start, s_end in silences:
        if s_start > last_end + 0.5:
            speech_segments.append((last_end, s_start))
        last_end = s_end

    if last_end < total_duration - 0.5:
        speech_segments.append((last_end, total_duration))

    # If no silences found, return interval clips
    if not speech_segments:
        return generate_interval_clips(total_duration, target_duration)

    # Group speech segments into chunks close to target_duration
    clips = []
    cur_start = speech_segments[0][0]
    cur_end = speech_segments[0][1]

    for seg_start, seg_end in speech_segments[1:]:
        combined_dur = seg_end - cur_start
        if combined_dur <= max_duration:
            cur_end = seg_end
            if (cur_end - cur_start) >= target_duration:
                clips.append({
                    "id": len(clips) + 1,
                    "title": f"Speech_Clip_{len(clips) + 1}",
                    "start": round(cur_start, 2),
                    "end": round(cur_end, 2),
                    "duration": round(cur_end - cur_start, 2),
                    "type": "silence_aware"
                })
                cur_start = seg_end
                cur_end = seg_end
        else:
            if (cur_end - cur_start) >= min_duration:
                clips.append({
                    "id": len(clips) + 1,
                    "title": f"Speech_Clip_{len(clips) + 1}",
                    "start": round(cur_start, 2),
                    "end": round(cur_end, 2),
                    "duration": round(cur_end - cur_start, 2),
                    "type": "silence_aware"
                })
            cur_start = seg_start
            cur_end = seg_end

    if (cur_end - cur_start) >= min_duration:
        clips.append({
            "id": len(clips) + 1,
            "title": f"Speech_Clip_{len(clips) + 1}",
            "start": round(cur_start, 2),
            "end": round(cur_end, 2),
            "duration": round(cur_end - cur_start, 2),
            "type": "silence_aware"
        })

    return clips

def generate_interval_clips(total_duration, clip_duration=30.0, overlap=0.0):
    """
    Splits video into equal interval shorts (Part 1, Part 2, etc.).
    """
    clips = []
    step = max(1.0, clip_duration - overlap)
    start = 0.0
    part = 1
    min_clip_len = min(3.0, clip_duration * 0.5)

    while start < total_duration:
        end = min(total_duration, start + clip_duration)
        if (end - start) < min_clip_len and len(clips) > 0:
            break

        clips.append({
            "id": part,
            "title": f"Part_{part:02d}",
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(end - start, 2),
            "type": "interval_split"
        })
        part += 1
        start += step

    return clips

def parse_manual_clips(text_block):
    """
    Parses user-entered manual timestamps.
    Formats supported:
      00:15 - 00:45
      01:10 - 02:00 | My highlight
      75 to 110: Best Part
    """
    clips = []
    lines = [line.strip() for line in text_block.strip().splitlines() if line.strip()]

    for idx, line in enumerate(lines):
        # Check for title separator '|' or ':'
        title = f"Clip_{idx + 1}"
        times_part = line

        if "|" in line:
            parts = line.split("|", 1)
            times_part = parts[0].strip()
            title = parts[1].strip()
        elif " - " in line and line.count(":") > 2:
            pass

        # Split start and end
        delimiters = [" - ", "-", " to ", "-->"]
        s_str, e_str = None, None
        for d in delimiters:
            if d in times_part:
                p = times_part.split(d, 1)
                s_str, e_str = p[0].strip(), p[1].strip()
                break

        if s_str and e_str:
            try:
                start = parse_timestamp(s_str)
                end = parse_timestamp(e_str)
                if end > start:
                    clips.append({
                        "id": len(clips) + 1,
                        "title": title.replace(" ", "_"),
                        "start": round(start, 2),
                        "end": round(end, 2),
                        "duration": round(end - start, 2),
                        "type": "manual"
                    })
            except Exception:
                continue

    return clips
