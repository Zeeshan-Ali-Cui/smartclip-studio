"""
Subtitle-Driven Video Editor inspired by AutoClip (zhouxiaoka/autoclip).
Allows editing clips by cutting out specific awkward phrases, filler words, or pauses
and concatenating the remaining segments seamlessly using FFmpeg.
"""
import os
import subprocess
import logging
from typing import List, Dict, Tuple, Optional
from core.ffmpeg_utils import get_ffmpeg_path

logger = logging.getLogger(__name__)

class VideoEditor:
    """Edits video timelines based on phrase/subtitle selection."""

    def __init__(self):
        self.ffmpeg_bin = get_ffmpeg_path()

    def generate_timeline_after_deletion(
        self,
        full_start: float,
        full_end: float,
        deleted_ranges: List[Tuple[float, float]]
    ) -> List[Tuple[float, float]]:
        """
        Calculates kept time intervals [(start, end), ...] after removing deleted_ranges.
        """
        if not deleted_ranges:
            return [(full_start, full_end)]

        # Sort and merge overlapping deleted intervals
        sorted_del = sorted(deleted_ranges, key=lambda x: x[0])
        merged_del = []
        for s, e in sorted_del:
            if not merged_del:
                merged_del.append((s, e))
            else:
                prev_s, prev_e = merged_del[-1]
                if s <= prev_e:
                    merged_del[-1] = (prev_s, max(prev_e, e))
                else:
                    merged_del.append((s, e))

        kept = []
        curr = full_start
        for ds, de in merged_del:
            if ds > curr:
                kept.append((curr, min(ds, full_end)))
            curr = max(curr, de)

        if curr < full_end:
            kept.append((curr, full_end))

        # Filter out negligible segments (<0.25s)
        kept = [(s, e) for s, e in kept if (e - s) >= 0.25]
        return kept

    def cut_and_concat(
        self,
        input_video: str,
        timeline: List[Tuple[float, float]],
        output_video: str
    ) -> bool:
        """
        Extracts each valid segment in timeline and concatenates them into output_video.
        """
        if not timeline:
            return False

        if len(timeline) == 1:
            s, e = timeline[0]
            dur = e - s
            cmd = [
                self.ffmpeg_bin, "-y",
                "-ss", str(s),
                "-i", input_video,
                "-t", str(dur),
                "-c:v", "libx264",
                "-c:a", "aac",
                "-pix_fmt", "yuv420p",
                output_video
            ]
            try:
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                return os.path.exists(output_video)
            except Exception:
                return False

        # Multi-segment filter_complex concatenation
        temp_dir = os.path.dirname(os.path.abspath(output_video))
        os.makedirs(temp_dir, exist_ok=True)

        filter_parts = []
        inputs = []
        for idx, (s, e) in enumerate(timeline):
            dur = e - s
            inputs.extend(["-ss", str(s), "-t", str(dur), "-i", input_video])
            filter_parts.append(f"[{idx}:v:0][{idx}:a:0]")

        concat_filter = f"{''.join(filter_parts)}concat=n={len(timeline)}:v=1:a=1[outv][outa]"
        cmd = [
            self.ffmpeg_bin, "-y",
            *inputs,
            "-filter_complex", concat_filter,
            "-map", "[outv]",
            "-map", "[outa]",
            "-c:v", "libx264",
            "-c:a", "aac",
            "-pix_fmt", "yuv420p",
            output_video
        ]

        try:
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo, check=True)
            return os.path.exists(output_video) and os.path.getsize(output_video) > 0
        except Exception as e:
            logger.error(f"cut_and_concat failed: {e}")
            return False
