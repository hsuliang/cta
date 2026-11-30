# Subtitle formatting, Chinese conversion, SRT/VTT/TXT parser, and ctb.52hal.cc deterministic cleaning utilities.
import math
import re

try:
    from opencc import OpenCC
    _OPENCC_INSTANCE = OpenCC('s2twp')
except Exception:
    _OPENCC_INSTANCE = None


def to_trad_tw(text):
    if not text:
        return ''
    if _OPENCC_INSTANCE is not None:
        try:
            return _OPENCC_INSTANCE.convert(text)
        except Exception:
            return text
    return text


_HALLUCINATION_RE = re.compile(
    r'^(?:字幕由\s*Amara\.org\s*社群提供|Subtitles\s+by\s+the\s+Amara\.org\s+community|請不吝點[贊讚]\s*訂閱\s*轉發.*|感謝觀看.*|謝謝大家觀看.*)$',
    re.I,
)


def clean_text_deterministic(text, replace_rules=None):
    if not text:
        return '', 0
    s = to_trad_tw(text.strip())
    if _HALLUCINATION_RE.match(s):
        return '', 0
    s = re.sub(r'^[\[\(【（]?\s*(?:音樂|music|Music|MUSIC|♪+|♫+)\s*[\]\)】）]?$', '【音樂】', s)
    s = re.sub(r'\b([A-Z])(?:\s+([A-Z]))+\b', lambda m: re.sub(r'\s+', '', m.group(0)), s)
    applied_count = 0
    for rule in (replace_rules or []):
        orig = rule.get('original', '')
        repl = rule.get('replacement', '')
        if orig and orig in s:
            applied_count += s.count(orig)
            s = s.replace(orig, repl)
    return s.strip(), applied_count


def parse_timestamp_to_ms(ts_str):
    s = (ts_str or '').strip().replace(',', '.')
    parts = s.split(':')
    try:
        if len(parts) == 3:
            hh = int(parts[0])
            mm = int(parts[1])
            sec_f = float(parts[2])
        elif len(parts) == 2:
            hh = 0
            mm = int(parts[0])
            sec_f = float(parts[1])
        else:
            return 0
        return max(0, int(round((hh * 3600 + mm * 60 + sec_f) * 1000)))
    except Exception:
        return 0


def parse_existing_text_or_srt(raw_content, ext='.srt', replace_rules=None):
    '''
    解析現成的 .srt / .vtt / .txt / .md 或是直接貼上的純文字，並自動執行確定性錯字清洗：
    回傳：(cues_tuples, converted_segments, total_rule_hits, has_real_timestamps, duration_sec)
    - cues_tuples: [(start_ms, end_ms, text), ...]
    '''
    text_body = (raw_content or '').lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').strip()
    if not text_body:
        raise ValueError('匯入的文稿內容為空白！')

    # 自動偵測是否包含 SRT / VTT 時間碼 (00:00:00,000 --> 00:00:03,000)
    ts_pattern = re.compile(
        r'((?:\d{1,2}:)?\d{2}:\d{2}[\.,]\d{1,3})\s*-->\s*((?:\d{1,2}:)?\d{2}:\d{2}[\.,]\d{1,3})'
    )
    has_ts_arrows = bool(ts_pattern.search(text_body))
    cues = []
    converted_segments = []
    total_hits = 0

    if has_ts_arrows:
        blocks = re.split(r'\n\s*\n+', text_body)
        prev_end = 0
        for blk in blocks:
            lines = [ln.strip() for ln in blk.strip().splitlines() if ln.strip()]
            if not lines:
                continue
            if lines[0].upper().startswith('WEBVTT'):
                lines = lines[1:]
                if not lines:
                    continue
            m_ts = None
            ts_line_idx = -1
            for idx_l, ln in enumerate(lines[:3]):
                m = ts_pattern.search(ln)
                if m:
                    m_ts = m
                    ts_line_idx = idx_l
                    break
            if not m_ts:
                continue
            start_ms = parse_timestamp_to_ms(m_ts.group(1))
            end_ms = parse_timestamp_to_ms(m_ts.group(2))
            if end_ms <= start_ms:
                end_ms = start_ms + 2000
            text_lines = lines[ts_line_idx + 1:]
            # 自動移除既有連帶的台呼水印，避免重複疊加
            text_lines = [tl for tl in text_lines if tl.strip() not in ('【ㄚ亮笑長的 Colab轉錄助手】', '【字幕君：ㄚ亮笑長的轉錄 Agent 】')]
            joined_text = ' '.join(text_lines).strip()
            if not joined_text:
                continue
            cleaned_t, hits = clean_text_deterministic(joined_text, replace_rules=replace_rules)
            total_hits += hits
            if cleaned_t:
                cues.append((start_ms, end_ms, cleaned_t))
                converted_segments.append({
                    'start': round(start_ms / 1000.0, 3),
                    'end': round(end_ms / 1000.0, 3),
                    'text': joined_text,
                    'text_zh_tw': cleaned_t
                })
                prev_end = max(prev_end, end_ms)

        if cues:
            duration_sec = max(1.0, round(prev_end / 1000.0, 2))
            return cues, converted_segments, total_hits, True, duration_sec

    # 純文字 (.txt / .md / 直接貼上文字)：智慧依换行與句號/問號/驚嘆號切分句子，賦予預估閱讀時間軸
    raw_lines = [ln.strip() for ln in text_body.splitlines() if ln.strip()]
    sentences = []
    for ln in raw_lines:
        # 若單行很長，依全形句號、問號、驚嘆號、分號適度拆句，方便字幕與段落對齊
        if len(ln) > 45:
            parts = re.split(r'(?<=[。！？；!?])', ln)
            for p in parts:
                p_s = p.strip()
                if p_s:
                    sentences.append(p_s)
        else:
            sentences.append(ln)

    curr_ms = 0
    for sent in sentences:
        if sent in ('【ㄚ亮笑長的 Colab轉錄助手】', '【字幕君：ㄚ亮笑長的轉錄 Agent 】'):
            continue
        cleaned_t, hits = clean_text_deterministic(sent, replace_rules=replace_rules)
        total_hits += hits
        if not cleaned_t:
            continue
        # 依字數估算自然語速（約每秒 4.5 字，最短 2 秒，最長 8 秒）
        dur_ms = max(2000, min(8000, int(round(len(cleaned_t) / 4.5 * 1000))))
        start_ms = curr_ms
        end_ms = curr_ms + dur_ms
        cues.append((start_ms, end_ms, cleaned_t))
        converted_segments.append({
            'start': round(start_ms / 1000.0, 3),
            'end': round(end_ms / 1000.0, 3),
            'text': sent,
            'text_zh_tw': cleaned_t
        })
        curr_ms = end_ms

    if not cues:
        raise ValueError('未能從文稿中解析出任何有效句子！')
    duration_sec = max(1.0, round(curr_ms / 1000.0, 2))
    return cues, converted_segments, total_hits, False, duration_sec


def subtitle_cues(segments, duration):
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        raise ValueError('無效的音訊長度')
    max_ms = math.floor(duration * 1000)
    cues = []
    previous_ms = 0
    sorted_segments = sorted(segments, key=lambda s: s['start'])
    for segment in sorted_segments:
        start, end = segment['start'], segment['end']
        if not (isinstance(start, (int, float)) and isinstance(end, (int, float)) and math.isfinite(start) and math.isfinite(end)):
            continue
        start_ms = max(previous_ms, round(start * 1000))
        end_ms = min(round(end * 1000), max_ms)
        if end_ms <= start_ms:
            end_ms = min(start_ms + 100, max_ms)
        if start_ms >= end_ms:
            continue
        text = segment['text'].strip()
        if text:
            cues.append((start_ms, end_ms, text))
            previous_ms = end_ms
    if not cues:
        raise ValueError('未產生任何有效字幕區間')
    return cues


def stamp(milliseconds, separator):
    hours, milliseconds = divmod(milliseconds, 3600000)
    minutes, milliseconds = divmod(milliseconds, 60000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02}{separator}{milliseconds:03}'


def render(cues, kind):
    if kind not in ('srt', 'vtt'):
        raise ValueError('不支援的字幕格式')
    separator = ',' if kind == 'srt' else '.'
    blocks = []
    for index, (start, end, text) in enumerate(cues, 1):
        prefix = (str(index) + chr(10)) if kind == 'srt' else ''
        time_part = stamp(start, separator) + ' --> ' + stamp(end, separator)
        blocks.append(prefix + time_part + chr(10) + text)
    header = ('WEBVTT' + chr(10) + chr(10)) if kind == 'vtt' else ''
    return header + (chr(10) + chr(10)).join(blocks) + chr(10)


def traditional_segments(segments, replace_rules=None):
    out = []
    total_replaced = 0
    for segment in segments:
        tw_text = to_trad_tw(segment['text'])
        cleaned_text, count = clean_text_deterministic(tw_text, replace_rules=replace_rules)
        total_replaced += count
        out.append({**segment, 'text_zh_tw': cleaned_text})
    return out, total_replaced


def _timed_chars(segment):
    text = segment['text']
    words = segment.get('words') or []
    words_clean = re.sub(r'\s+', '', ''.join(w['word'] for w in words))
    text_clean = re.sub(r'\s+', '', text)
    if words_clean == text_clean and len(words) > 0 and all(
        isinstance(w.get('start'), (int, float)) and isinstance(w.get('end'), (int, float))
        and math.isfinite(w['start']) and math.isfinite(w['end'])
        and segment['start'] <= w['start'] < w['end'] <= segment['end']
        for w in words
    ):
        result = []
        for word in words:
            value = word['word'].strip()
            if not value:
                continue
            span = word['end'] - word['start']
            for i, ch in enumerate(value):
                c_start = word['start'] + span * (i / len(value))
                c_end = word['start'] + span * ((i + 1) / len(value))
                result.append((ch, c_start, c_end))
        if result:
            return result, 'word_timestamps'

    span = max(0.01, segment['end'] - segment['start'])
    return [(ch, segment['start'] + span * i / len(text),
             segment['start'] + span * (i + 1) / len(text))
            for i, ch in enumerate(text)], 'segment_interpolated'


def build_outputs_from_cues(cues, converted_segments, intro_music_seconds=0, txt_lines=None):
    srt_cues = list(cues)
    vtt_cues = list(cues)

    first_start, first_end, first_text = srt_cues[0]
    promo_text = '【字幕君：ㄚ亮笑長的轉錄 Agent 】'

    if intro_music_seconds > 0:
        music_ms = round(intro_music_seconds * 1000)
        if music_ms <= first_start:
            srt_cues.insert(0, (0, music_ms, '【音樂】' + chr(10) + promo_text))
            vtt_cues.insert(0, (0, music_ms, '【音樂】'))
        else:
            if promo_text not in first_text:
                srt_cues[0] = (first_start, first_end, first_text + chr(10) + promo_text)
    else:
        if promo_text not in first_text:
            srt_cues[0] = (first_start, first_end, first_text + chr(10) + promo_text)

    if txt_lines is None:
        txt_lines = [row['text_zh_tw'] for row in converted_segments]

    outputs = {
        'transcript.txt': chr(10).join(txt_lines) + chr(10),
        'transcript.srt': render(srt_cues, 'srt'),
        'transcript.vtt': render(vtt_cues, 'vtt')
    }
    return outputs


def friendly_exports(segments, duration, split=True, punctuation=False, max_chars=22, max_seconds=6, intro_music_seconds=0, replace_rules=None):
    if max_chars < 4 or max_seconds <= 0:
        raise ValueError('無效的字幕長度設定')
    display = []
    timing_methods = set()
    total_rule_hits = 0
    for index, segment in enumerate(segments):
        raw_text = segment['text'].strip()
        if not raw_text:
            continue
        chars, method = _timed_chars(segment)
        if segment['end'] > duration and segment['start'] < duration:
            scale = (duration - segment['start']) / (segment['end'] - segment['start'])
            chars = [(char, segment['start'] + (start - segment['start']) * scale,
                      segment['start'] + (end - segment['start']) * scale)
                     for char, start, end in chars]
            method = 'segment_end_adjusted'
        timing_methods.add(method)
        start = 0
        while start < len(chars):
            end = start + 1
            limit_break = False
            while end < len(chars):
                candidate = ''.join(c[0] for c in chars[start:end + 1])
                if split and (len(to_trad_tw(candidate)) > max_chars or
                              chars[end][2] - chars[start][1] > max_seconds):
                    limit_break = True
                    break
                if split and chars[end - 1][0] in '。！？；!?;':
                    break
                if split and punctuation and chars[end][1] - chars[end - 1][2] >= 0.65:
                    break
                end += 1
            if (limit_break and end == len(chars) - 1 and end - start > 1
                    and chars[end - 1][0].isalnum() and chars[end][0].isalnum()
                    and chars[end][1] - chars[end - 1][2] < 0.65
                    and chars[end][2] - chars[end - 1][1] <= max_seconds
                    and len(to_trad_tw(chars[end - 1][0] + chars[end][0])) <= max_chars):
                end -= 1
            text = to_trad_tw(''.join(c[0] for c in chars[start:end])).strip()
            text, hits = clean_text_deterministic(text, replace_rules=replace_rules)
            total_rule_hits += hits
            if text:
                last_chunk = end == len(chars)
                next_start = segments[index + 1]['start'] if index + 1 < len(segments) else duration
                gap = next_start - segment['end'] if last_chunk else chars[end][1] - chars[end - 1][2]
                if punctuation and gap >= 0.65 and text[-1] not in '，。！？；：、,.!?;:':
                    text += '。'
                cue_start, cue_end = chars[start][1], chars[end - 1][2]
                display.append({'start': cue_start, 'end': cue_end, 'text': text})
            start = end

    cues = subtitle_cues(display, duration)
    converted, seg_hits = traditional_segments(segments, replace_rules=replace_rules)
    outputs = build_outputs_from_cues(cues, converted, intro_music_seconds=intro_music_seconds, txt_lines=[t for _, _, t in cues])
    return converted, outputs, sorted(timing_methods), cues, max(total_rule_hits, seg_hits)
