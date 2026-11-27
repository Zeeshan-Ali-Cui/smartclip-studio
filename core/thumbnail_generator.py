import os
import subprocess
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from PIL import Image, ImageDraw, ImageFont
from core.ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path

logger = logging.getLogger(__name__)

class ThumbnailGenerator:
    """
    Video Thumbnail & Cover Generator inspired by AutoClip.
    - Intelligent frame selection (skips black/intro frames)
    - Embedded cover art detection (attached_pic stream)
    - High-CTR Viral Title overlay for YouTube Shorts / Reels / TikTok covers
    """

    def __init__(self):
        self.supported_formats = {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv'}

    def get_video_info(self, video_path: str) -> Dict[str, Any]:
        ffprobe_bin = get_ffprobe_path()
        cmd = [
            ffprobe_bin,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(video_path)
        ]
        try:
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, startupinfo=startupinfo, timeout=10)
            if res.returncode == 0:
                import json
                return json.loads(res.stdout)
        except Exception as e:
            logger.debug(f"ffprobe failed: {e}")
        return {}

    def extract_embedded_cover(self, video_path: str, output_path: str) -> bool:
        """Attempts to extract embedded artwork/cover stream if present."""
        info = self.get_video_info(video_path)
        streams = info.get("streams", [])
        cover_stream = next((s for s in streams if s.get("disposition", {}).get("attached_pic") == 1), None)
        if not cover_stream or "index" not in cover_stream:
            return False

        ffmpeg_bin = get_ffmpeg_path()
        cmd = [
            ffmpeg_bin, "-y",
            "-i", str(video_path),
            "-map", f"0:{cover_stream['index']}",
            "-vcodec", "mjpeg",
            "-f", "image2",
            "-vframes", "1",
            str(output_path)
        ]
        try:
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo, timeout=10)
            return res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0
        except Exception:
            return False

    def get_optimal_thumbnail_time(self, video_path: str, duration: Optional[float] = None) -> float:
        """
        AutoClip smart duration-based frame selection:
        - Short (<30s): 50% midpoint
        - Medium (30s - 300s): 10% point (avoids black/fade-in intros)
        - Long (>300s): 5% point
        """
        if duration is None or duration <= 0:
            info = self.get_video_info(video_path)
            duration = float(info.get("format", {}).get("duration", 0) or 0)

        if duration <= 0:
            return 1.5

        if duration < 30.0:
            opt = duration * 0.5
        elif duration < 300.0:
            opt = duration * 0.10
        else:
            opt = duration * 0.05

        return max(0.5, min(opt, max(0.5, duration - 1.0)))

    def capture_frame(self, video_path: str, output_path: str, time_offset: float = 1.0, width: int = 1080, height: int = 1920) -> bool:
        """Extracts a clean frame scaled to target dimensions using FFmpeg."""
        ffmpeg_bin = get_ffmpeg_path()
        vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black"
        cmd = [
            ffmpeg_bin, "-y", "-threads", "0",
            "-ss", str(time_offset),
            "-i", str(video_path),
            "-vframes", "1",
            "-vf", vf,
            "-q:v", "2",
            str(output_path)
        ]
        try:
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startupinfo, timeout=15)
            return res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0
        except Exception as e:
            logger.error(f"capture_frame failed: {e}")
            return False

    def generate_clip_cover(
        self,
        video_path: str,
        output_path: str,
        title: str = "",
        virality_score: int = 95,
        category: str = "VIRAL HOOK",
        time_offset: Optional[float] = None
    ) -> Optional[str]:
        """
        Generates a complete platform-ready vertical cover image:
        1. Captures optimal video frame.
        2. Adds top gradient overlay.
        3. Stamps a high-CTR Viral Hook Badge and stylized title.
        """
        try:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            if time_offset is None:
                time_offset = self.get_optimal_thumbnail_time(video_path)

            raw_frame_path = output_path + ".raw.jpg"
            if not self.capture_frame(video_path, raw_frame_path, time_offset=time_offset):
                return None

            img = Image.open(raw_frame_path).convert("RGBA")
            width, height = img.size

            # Create an overlay layer for stylized graphics
            overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)

            # Draw upper dark gradient for text readability
            for y in range(int(height * 0.45)):
                alpha = int(180 * (1.0 - (y / (height * 0.45))))
                draw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

            # Draw bottom dark gradient for subtitle/branding clarity
            for y in range(int(height * 0.75), height):
                alpha = int(160 * ((y - height * 0.75) / (height * 0.25)))
                draw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

            # Fonts setup with fallback
            def get_font(size):
                font_paths = [
                    r"C:\Windows\Fonts\impact.ttf",
                    r"C:\Windows\Fonts\arialbd.ttf",
                    r"C:\Windows\Fonts\segoeuib.ttf",
                    r"C:\Windows\Fonts\arial.ttf"
                ]
                for fp in font_paths:
                    if os.path.exists(fp):
                        try:
                            return ImageFont.truetype(fp, size)
                        except Exception:
                            continue
                return ImageFont.load_default()

            badge_font = get_font(34)
            title_font = get_font(56)

            # 1. Draw Viral Badge (Pill button)
            badge_text = f"🔥 {category.upper()} • {virality_score}% POTENTIAL"
            badge_bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
            bw = badge_bbox[2] - badge_bbox[0] + 40
            bh = badge_bbox[3] - badge_bbox[1] + 20
            bx = (width - bw) // 2
            by = int(height * 0.08)

            draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=15, fill=(234, 179, 8, 240))
            draw.text((bx + 20, by + 10), badge_text, fill=(15, 23, 42, 255), font=badge_font)

            # 2. Draw Title with Outline & Shadow
            if title:
                # Wrap title to at most 3-4 lines
                words = title.strip().split()
                lines = []
                curr = []
                for w in words:
                    curr.append(w)
                    test_str = " ".join(curr)
                    bbox = draw.textbbox((0, 0), test_str, font=title_font)
                    if (bbox[2] - bbox[0]) > (width * 0.85):
                        if len(curr) > 1:
                            curr.pop()
                            lines.append(" ".join(curr))
                            curr = [w]
                        else:
                            lines.append(test_str)
                            curr = []
                if curr:
                    lines.append(" ".join(curr))

                lines = lines[:3]  # Max 3 lines on cover
                start_y = by + bh + 35
                for line in lines:
                    t_bbox = draw.textbbox((0, 0), line, font=title_font)
                    tw = t_bbox[2] - t_bbox[0]
                    tx = (width - tw) // 2

                    # Outline for extreme contrast
                    outline_color = (0, 0, 0, 255)
                    for ox in (-3, -2, -1, 0, 1, 2, 3):
                        for oy in (-3, -2, -1, 0, 1, 2, 3):
                            if ox != 0 or oy != 0:
                                draw.text((tx + ox, start_y + oy), line, font=title_font, fill=outline_color)

                    # Main text in vibrant white/yellow
                    draw.text((tx, start_y), line, font=title_font, fill=(255, 255, 255, 255))
                    start_y += (t_bbox[3] - t_bbox[1]) + 20

            # Composite and save final JPEG
            final_img = Image.alpha_composite(img, overlay).convert("RGB")
            final_img.save(output_path, "JPEG", quality=95)

            if os.path.exists(raw_frame_path):
                try:
                    os.remove(raw_frame_path)
                except Exception:
                    pass

            return output_path
        except Exception as e:
            logger.error(f"generate_clip_cover failed: {e}")
            return None
