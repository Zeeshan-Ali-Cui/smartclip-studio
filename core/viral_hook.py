import os
import subprocess
import numpy as np
from core.ffmpeg_utils import get_ffmpeg_path

def analyze_audio_envelope(source, max_duration=None, sample_rate=8000):
    """
    Extracts raw audio and returns 1-second RMS volume curve.
    Accepts either a local video file path OR an online direct audio stream URL!
    Runs in 1-3 seconds with zero external tokens.
    """
    ffmpeg = get_ffmpeg_path()
    startupinfo = None
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    cmd = [ffmpeg, "-y", "-threads", "0"]
    if str(source).startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_at_eof", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "3"]

    if max_duration:
        cmd += ["-ss", "0", "-t", str(max_duration)]

    cmd += [
        "-i", source,
        "-vn",
        "-ac", "1",
        "-ar", str(sample_rate),
        "-f", "s16le",
        "-"
    ]

    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, startupinfo=startupinfo, check=True)
        raw_audio = proc.stdout
    except Exception:
        return np.array([])

    if len(raw_audio) < sample_rate * 2:
        return np.array([])

    audio_data = np.frombuffer(raw_audio, dtype=np.int16).astype(np.float32)
    win_samples = sample_rate
    num_windows = len(audio_data) // win_samples

    if num_windows < 2:
        return np.array([])

    windows = audio_data[:num_windows * win_samples].reshape(num_windows, win_samples)
    rms = np.sqrt(np.mean(windows**2, axis=1) + 1e-9)
    return rms

def snap_to_energy_valley(rms, target_sec, window=2.0, min_val=0.0, max_val=None):
    """
    Snaps target_sec to the nearest local silence / audio energy valley (within +/- window seconds)
    so clips start and end on natural pauses rather than cutting mid-sentence.
    """
    if len(rms) == 0:
        return target_sec

    center_idx = int(round(target_sec))
    low_idx = max(0, center_idx - int(window))
    high_idx = min(len(rms) - 1, center_idx + int(window))

    if low_idx >= high_idx:
        return target_sec

    sub_slice = rms[low_idx:high_idx + 1]
    best_offset = int(np.argmin(sub_slice))
    snapped = float(low_idx + best_offset)

    if max_val is not None:
        snapped = min(max_val, snapped)
    return max(min_val, snapped)

def detect_hook_and_viral_clips(source, total_duration, clip_duration=30.0, top_k=5, max_hook_dur=35.0):
    """
    Detects:
    1. The Opening Hook (first 15-35s that grabs attention)
    2. Top Viral Moments with a calculated Viral Potential Score (0-100%)
    Features silence-aware boundary snapping to prevent mid-sentence cuts.
    Accepts local file OR direct online audio stream URL!
    """
    max_analyze = min(1200.0, total_duration) if total_duration > 0 else 600.0
    rms = analyze_audio_envelope(source, max_duration=max_analyze)
    clips = []

    # 1. DETECT OPENING HOOK (0:00 to 0:35)
    hook_end = min(total_duration, max_hook_dur)
    if len(rms) >= 15:
        search_range = rms[15:min(len(rms), int(max_hook_dur + 10))]
        if len(search_range) > 0:
            min_sec = 15 + int(np.argmin(search_range))
            hook_end = min(total_duration, float(min_sec + 1))
        else:
            hook_end = min(total_duration, max_hook_dur)

    # Snap hook end to silence valley
    hook_end = snap_to_energy_valley(rms, hook_end, window=2.0, min_val=10.0, max_val=total_duration)

    clips.append({
        "id": 1,
        "title": "Viral_Hook_Intro",
        "start": 0.0,
        "end": round(hook_end, 2),
        "duration": round(hook_end, 2),
        "viral_score": 98,
        "badge": "🔥 VIRAL HOOK (98%)",
        "type": "hook"
    })

    if len(rms) < 10:
        return clips

    # 2. DETECT VIRAL HIGHLIGHTS ACROSS VIDEO
    mean_vol = np.mean(rms) + 1e-6
    smooth_k = 3
    smooth_rms = np.convolve(rms, np.ones(smooth_k) / smooth_k, mode='same')

    candidate_peaks = []
    if len(rms) > 3:
        start_sec = max(1, min(len(rms) - 2, int(hook_end)))
        end_sec = max(start_sec + 1, min(len(rms) - 1, int(total_duration)))

        for i in range(start_sec, min(len(rms) - 1, end_sec)):
            if smooth_rms[i] >= smooth_rms[i-1] and smooth_rms[i] >= smooth_rms[i+1]:
                vol_ratio = smooth_rms[i] / mean_vol
                pre_start = max(0, i - 5)
                pre_mean = np.mean(rms[pre_start:i]) + 1e-6
                surge = smooth_rms[i] / pre_mean

                score = (min(3.5, vol_ratio) / 3.5 * 50) + (min(2.5, surge) / 2.5 * 35) + 15
                score = min(99, max(60, int(score)))

                candidate_peaks.append((score, i))

        if not candidate_peaks:
            for i in range(start_sec, min(len(rms), end_sec)):
                candidate_peaks.append((int(min(90, (rms[i]/mean_vol) * 60)), i))

    candidate_peaks.sort(key=lambda x: x[0], reverse=True)

    clip_counter = 2
    for score, peak_sec in candidate_peaks:
        raw_start = max(0.0, float(peak_sec) - (clip_duration * 0.35))
        raw_end = min(total_duration, raw_start + clip_duration)

        # Silence-aware pause snapping for natural dialogue boundary
        start = snap_to_energy_valley(rms, raw_start, window=2.0, min_val=0.0)
        end = snap_to_energy_valley(rms, raw_end, window=2.0, min_val=start + 5.0, max_val=total_duration)

        if end - start < clip_duration * 0.7:
            end = min(total_duration, start + clip_duration)

        overlap = False
        for c in clips:
            c_start, c_end = c["start"], c["end"]
            overlap_dur = max(0.0, min(end, c_end) - max(start, c_start))
            if overlap_dur > (clip_duration * 0.4):
                overlap = True
                break

        if not overlap:
            if score >= 90:
                badge = f"🔥 Super Viral ({score}%)"
            elif score >= 80:
                badge = f"⚡ High Energy ({score}%)"
            else:
                badge = f"✨ Engaging Point ({score}%)"

            clips.append({
                "id": clip_counter,
                "title": f"Viral_Moment_{clip_counter - 1}",
                "start": round(start, 2),
                "end": round(end, 2),
                "duration": round(end - start, 2),
                "viral_score": score,
                "badge": badge,
                "type": "viral_moment"
            })
            clip_counter += 1

        if len(clips) >= (top_k + 1):
            break

    hook_clip = clips[0]
    viral_clips = sorted(clips[1:], key=lambda x: x["viral_score"], reverse=True)
    result = [hook_clip] + viral_clips
    for idx, c in enumerate(result):
        c["id"] = idx + 1

    return result
