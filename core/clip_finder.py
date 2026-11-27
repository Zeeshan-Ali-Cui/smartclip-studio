"""
One-Pass Semantic Clip Finder inspired by AutoClip (zhouxiaoka/autoclip).
Evaluates full spoken transcript rows (id|time|text) for:
- Conversational completeness (question-to-answer boundaries)
- Information value & insight
- Emotional punchline & hook strength
- Viral Potential Score (0-100%)
- Recommendation Reason ("Why this clip went viral")

Supports:
1. Dual-Mode Analysis:
   - Mode A (Default): 100% Free / Zero AI Tokens / Offline Semantic Heuristic
   - Mode B (Optional BYOK): Local Ollama (http://localhost:11434) or OpenAI-compatible API
"""
import os
import re
import json
import logging
import urllib.request
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

VIRAL_HOOK_TRIGGERS = {
    "secret", "truth", "never", "always", "mistake", "stop", "why", "how",
    "insane", "crazy", "money", "rich", "million", "billion", "hack", "algorithm",
    "nobody", "warning", "ruin", "destroy", "hidden", "advice", "rule", "power",
    "mindset", "success", "fail", "real", "shocking", "changed", "lesson"
}

QUESTION_WORDS = {"why", "how", "what", "where", "when", "who", "which", "is", "are", "do", "does", "can", "should"}

def format_transcript_for_analysis(phrases: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Normalizes transcript phrases into compact rows:
    [{'id': 0, 'start': 1.2, 'end': 4.5, 'text': '...'}]
    """
    rows = []
    for idx, p in enumerate(phrases):
        text = str(p.get("text", "")).strip()
        if not text:
            continue
        rows.append({
            "id": idx,
            "start": float(p.get("start", 0.0)),
            "end": float(p.get("end", 0.0)),
            "text": text
        })
    return rows

def find_clips_zero_token_semantic(
    rows: List[Dict[str, Any]],
    min_clip_sec: float = 20.0,
    max_clip_sec: float = 65.0,
    target_count: int = 5
) -> List[Dict[str, Any]]:
    """
    AutoClip-style Semantic Heuristic Engine (100% Free, Zero AI Tokens, Offline).
    Scans full transcript rows to detect complete conversational thoughts:
    - Finds question starts or punchy declarative thesis statements.
    - Tracks sentence progression until the speaker reaches a natural conclusion.
    - Scores each candidate window for hook intensity, keyword density, and flow.
    """
    if not rows or len(rows) < 2:
        return []

    candidates = []
    num_rows = len(rows)

    # 1. Identify high-potential starting rows (Questions, Strong Hooks, Contrast words)
    start_indices = []
    for i, r in enumerate(rows):
        txt = r["text"].lower()
        first_word = txt.split()[0] if txt.split() else ""
        clean_first = re.sub(r'[^\w]', '', first_word)

        is_question = clean_first in QUESTION_WORDS or "?" in r["text"]
        has_trigger = any(trig in txt for trig in VIRAL_HOOK_TRIGGERS)
        is_contrast = any(txt.startswith(w) for w in ["but", "actually", "the problem is", "here is the thing", "so"])

        if is_question or has_trigger or is_contrast or i == 0:
            start_indices.append(i)

    # Fallback if sparse
    if len(start_indices) < target_count * 2:
        step = max(1, num_rows // (target_count * 3))
        start_indices = sorted(list(set(start_indices + list(range(0, num_rows, step)))))

    # 2. Form candidate clips by advancing until duration is between min_clip_sec and max_clip_sec
    for start_idx in start_indices:
        t_start = rows[start_idx]["start"]
        best_end_idx = None
        best_end_score = -1.0

        for end_idx in range(start_idx + 1, min(num_rows, start_idx + 60)):
            t_end = rows[end_idx]["end"]
            dur = t_end - t_start

            if dur < min_clip_sec:
                continue
            if dur > max_clip_sec:
                break

            # Evaluate boundary quality at end_idx
            end_text = rows[end_idx]["text"].strip()
            is_sentence_end = any(end_text.endswith(p) for p in [".", "!", "?", '."', '!"', '?"'])

            boundary_bonus = 1.5 if is_sentence_end else 0.5
            if boundary_bonus > best_end_score:
                best_end_score = boundary_bonus
                best_end_idx = end_idx

        if best_end_idx is not None:
            c_rows = rows[start_idx:best_end_idx + 1]
            full_text = " ".join([r["text"] for r in c_rows])
            c_dur = rows[best_end_idx]["end"] - t_start

            # Calculate Virality Score (0-100%)
            word_count = len(full_text.split())
            wpm = (word_count / (c_dur / 60.0)) if c_dur > 0 else 0

            # Hook score
            opening_text = rows[start_idx]["text"].lower()
            hook_points = 30 if any(trig in opening_text for trig in VIRAL_HOOK_TRIGGERS) else 15
            if any(q in opening_text for q in QUESTION_WORDS) or "?" in opening_text:
                hook_points += 20

            # Body triggers
            body_triggers = sum(1 for trig in VIRAL_HOOK_TRIGGERS if trig in full_text.lower())
            body_points = min(30, body_triggers * 5)

            # Cadence / Pacing score (ideal shorts pace: 130-180 WPM)
            pace_points = 20 if (120 <= wpm <= 190) else 10

            total_score = min(99, max(68, hook_points + body_points + pace_points))

            # Generate AutoClip-style Virality Reason
            if hook_points >= 40:
                reason = "Strong provocative opening hook with immediate intrigue."
            elif body_triggers >= 3:
                reason = "High density of emotional keywords and actionable insights."
            elif wpm >= 140:
                reason = "Fast-paced punchy delivery ideal for maximum short-form retention."
            else:
                reason = "Cohesive conversational takeaway with clear narrative punchline."

            # Generate catchy title
            opening_words = rows[start_idx]["text"].strip().split()
            title_cand = " ".join(opening_words[:8])
            title_cand = re.sub(r'[^\w\s\?!\']', '', title_cand).strip().title()
            if not title_cand:
                title_cand = f"Viral Moment #{len(candidates) + 1}"

            candidates.append({
                "start": round(t_start, 2),
                "end": round(rows[best_end_idx]["end"], 2),
                "duration": round(c_dur, 2),
                "title": title_cand,
                "reason": reason,
                "score": total_score,
                "viral_score": total_score,
                "type": "semantic_clip_finder",
                "text_preview": full_text[:140] + "..." if len(full_text) > 140 else full_text
            })

    # 3. Deduplicate overlapping clips (keep highest score)
    candidates.sort(key=lambda x: x["score"], reverse=True)
    selected = []
    for cand in candidates:
        overlap = False
        for s in selected:
            # Overlap check
            inter_start = max(cand["start"], s["start"])
            inter_end = min(cand["end"], s["end"])
            if inter_end > inter_start:
                inter_dur = inter_end - inter_start
                min_d = min(cand["duration"], s["duration"])
                if (inter_dur / min_d) > 0.40:
                    overlap = True
                    break
        if not overlap:
            selected.append(cand)
            if len(selected) >= target_count:
                break

    selected.sort(key=lambda x: x["start"])
    for idx, c in enumerate(selected):
        c["id"] = idx + 1

    return selected

def find_clips_with_llm(
    rows: List[Dict[str, Any]],
    api_base: str,
    api_key: str = "",
    model_name: str = "qwen2.5:7b",
    min_clip_sec: float = 20.0,
    max_clip_sec: float = 65.0,
    target_count: int = 5
) -> List[Dict[str, Any]]:
    """
    AutoClip-style LLM API Client (Compatible with Ollama, LM Studio, OpenAI, Gemini, DeepSeek).
    Sends compact id|time|text format and requests JSON clips.
    Falls back to zero-token semantic heuristic if the API fails or is unreachable.
    """
    compact_lines = [f"{r['id']}|{r['start']:.1f}|{r['text']}" for r in rows[:150]]
    transcript_block = "\n".join(compact_lines)

    prompt = (
        f"You are a master short-form video editor for YouTube Shorts and TikTok.\n"
        f"Analyze the transcript lines below (format: id|start_time|text) and pick {target_count} "
        f"of the most viral, standalone moments.\n"
        f"Each clip must be between {int(min_clip_sec)} and {int(max_clip_sec)} seconds long.\n"
        f"Criteria: high emotional impact, clear takeaway, complete thought from start to finish.\n\n"
        f"Transcript:\n{transcript_block}\n\n"
        f"Respond ONLY with a JSON object in this exact schema:\n"
        f'{{"clips": [{{"start_id": 0, "end_id": 10, "title": "Viral Hook Title", "reason": "Why this goes viral", "score": 92}}]}}'
    )

    url = api_base.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.5
    }

    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp_body = resp.read().decode("utf-8")
            res_json = json.loads(resp_body)
            content = res_json["choices"][0]["message"]["content"]

            # Parse JSON from content (handle markdown codeblocks)
            match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', content)
            raw_json = match.group(1) if match else content
            parsed = json.loads(raw_json.strip())

            clips = []
            id_map = {r["id"]: r for r in rows}
            for idx, c in enumerate(parsed.get("clips", [])):
                s_id = int(c.get("start_id", 0))
                e_id = int(c.get("end_id", s_id + 5))
                if s_id in id_map and e_id in id_map:
                    t_start = id_map[s_id]["start"]
                    t_end = id_map[e_id]["end"]
                    clips.append({
                        "id": idx + 1,
                        "start": round(t_start, 2),
                        "end": round(t_end, 2),
                        "duration": round(t_end - t_start, 2),
                        "title": c.get("title", f"Clip {idx + 1}"),
                        "reason": c.get("reason", "Highlighted for strong audience engagement."),
                        "score": int(c.get("score", 90)),
                        "viral_score": int(c.get("score", 90)),
                        "type": "ai_llm_clip_finder"
                    })
            if clips:
                return clips
    except Exception as e:
        logger.warning(f"LLM Clip Finder failed or timed out: {e}. Falling back to Zero-Token Semantic Engine.")

    return find_clips_zero_token_semantic(rows, min_clip_sec, max_clip_sec, target_count)
