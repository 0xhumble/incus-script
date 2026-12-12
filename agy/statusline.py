import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

CONV_DIR = Path.home() / ".gemini/antigravity-cli/conversations"

RESET = "\033[0m"
DIM = "\033[2m"
MUTED = "\033[90m"
SEP = "\033[2;90m"
ERR = "\033[31m"

ANSI_RE = re.compile(r"\033\[[0-9;]*m")


class DbStats(NamedTuple):
    ctx_limit: int | None = None
    cache_sess: float | None = None
    ttft_req: float | None = None
    ttft_sess: float | None = None
    tps_req: float | None = None
    tps_sess: float | None = None


class QuotaBucket(NamedTuple):
    remaining: float
    reset_secs: int


def read_varint(buf, pos):
    val = shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        val |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return val, pos
        shift += 7


def parse_proto(buf):
    fields = {}
    pos, end = 0, len(buf)
    while pos < end:
        tag, pos = read_varint(buf, pos)
        num, wire = tag >> 3, tag & 7
        if wire == 0:
            fields[num], pos = read_varint(buf, pos)
        elif wire == 1:
            pos += 8
        elif wire == 2:
            length, pos = read_varint(buf, pos)
            fields[num] = buf[pos : pos + length]
            pos += length
        elif wire == 5:
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
    return fields


def parse_duration(buf):
    fields = parse_proto(buf)
    return fields.get(1, 0) + fields.get(2, 0) / 1e9


def read_db_stats(conv_id):
    db_path = CONV_DIR / f"{conv_id}.db"
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.5)
    sum_cache = sum_in = sum_out = count = 0
    sum_ttft = sum_stream = 0.0
    last_meta = last_ttft = last_tps = None

    for (raw,) in con.execute("SELECT data FROM gen_metadata ORDER BY idx"):
        meta = parse_proto(parse_proto(memoryview(raw))[1])
        usage = parse_proto(meta[4])
        input_tokens = usage.get(2, 0)
        output_tokens = usage[3]
        cache_read = usage.get(5, 0)
        ttft = parse_duration(meta[11])

        sum_cache += cache_read
        sum_in += input_tokens + cache_read
        sum_ttft += ttft
        count += 1
        if output_tokens > 1:
            stream = parse_duration(meta[12])
            sum_out += output_tokens - 1
            sum_stream += stream
            last_tps = (output_tokens - 1) / stream
        else:
            last_tps = None

        last_meta = meta
        last_ttft = ttft

    con.close()

    return DbStats(
        ctx_limit=parse_proto(parse_proto(last_meta[9])[10])[4],
        cache_sess=sum_cache * 100 / sum_in,
        ttft_req=last_ttft,
        ttft_sess=sum_ttft / count,
        tps_req=last_tps,
        tps_sess=sum_out / sum_stream if sum_stream > 0 else None,
    )


def pick_quota(quota, model_name):
    if model_name is None or "gemini" in model_name.lower():
        label, key_5h, key_week = "Gemini", "gemini-5h", "gemini-weekly"
    else:
        label, key_5h, key_week = "3P", "3p-5h", "3p-weekly"

    def extract(key):
        bucket = quota.get(key)
        if bucket is None:
            return None
        return QuotaBucket(bucket["remaining_fraction"] * 100, bucket["reset_in_seconds"])

    return label, extract(key_5h), extract(key_week)


def format_tokens(count):
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}".removesuffix(".0") + "M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}".removesuffix(".0") + "K"
    return str(count)


def format_countdown(secs):
    if secs <= 0:
        return ""
    days, rem = divmod(secs // 60, 1440)
    hours, mins = divmod(rem, 60)
    if days > 0:
        return f"{days}d{hours}h"
    if hours > 0:
        return f"{hours}h{mins}m"
    return f"{mins}m"


def format_number(value, fmt):
    return None if value is None else f"{value:{fmt}}"


def format_quota_fields(bucket):
    if bucket is None:
        return "--", ""
    return f"{bucket.remaining:.1f}%", format_countdown(bucket.reset_secs)


def style(code, text):
    return f"{code}{text}{RESET}"


def visible_width(text):
    return sum(
        2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        for ch in ANSI_RE.sub("", text)
    )


def format_pair(label, req, sess, unit):
    out = style(MUTED, label) + ("--" if req is None else req)
    if sess is not None:
        out += style(SEP, "/") + style(DIM, sess)
    if unit and (req is not None or sess is not None):
        out += style(DIM, unit)
    return out


def format_quota_window(label, pct, countdown):
    parts = []
    if pct:
        parts.append(pct)
    if countdown:
        parts.append(style(MUTED, countdown))
    if not parts:
        return ""
    return style(MUTED, label) + style(SEP, "·").join(parts)


def align_sides(left, right, width, compact):
    pad, min_gap = (0, 1) if compact else (1, 2)
    inner = width - pad * 2
    left_width = visible_width(left)
    right_width = visible_width(right)

    if left and right:
        if left_width + right_width + min_gap > inner:
            return None
        gap = " " * (inner - left_width - right_width)
        return f"{' ' * pad}{left}{gap}{right}{' ' * pad}"

    single = left or right
    if not single:
        return ""
    if left_width + right_width > inner:
        return None
    return f"{' ' * pad}{single}"


def render(payload):
    current_usage = payload["context_window"]["current_usage"]
    if current_usage is None:
        db = DbStats()
        ctx_text, ctx_pct = "--", ""
        cache_req_val = None
    else:
        db = read_db_stats(payload["conversation_id"])
        total_in = (
            current_usage["input_tokens"]
            + current_usage["cache_read_input_tokens"]
            + current_usage["cache_creation_input_tokens"]
        )
        ctx_used = total_in + current_usage["output_tokens"]
        ctx_text = f"{format_tokens(ctx_used)}/{format_tokens(db.ctx_limit)}"
        ctx_pct = f"{ctx_used / db.ctx_limit * 100:.1f}%"
        cache_req_val = current_usage["cache_read_input_tokens"] * 100 / total_in

    model_obj = payload["model"]
    model_name = model_obj["display_name"] if model_obj is not None else None
    quota = payload.get("quota")
    quota_label, quota_5h, quota_week = pick_quota({} if quota is None else quota, model_name)

    cache_req = format_number(cache_req_val, ".1f")
    cache_sess = format_number(db.cache_sess, ".1f")
    ttft_req = format_number(db.ttft_req, ".1f")
    ttft_sess = format_number(db.ttft_sess, ".1f")
    tps_req = format_number(db.tps_req, ".0f")
    tps_sess = format_number(db.tps_sess, ".0f")

    model_text = "--" if model_name is None else model_name
    pct_5h, countdown_5h = format_quota_fields(quota_5h)
    pct_week, countdown_week = format_quota_fields(quota_week)

    width = payload["terminal_width"]

    def compose(hidden, compact):
        vline = style(SEP, "│" if compact else " │ ")
        cjk_gap = "" if compact else " "
        quota_slash = style(SEP, "/" if compact else " / ")

        def visible(key, value):
            return None if key in hidden else value

        ctx_parts = []
        if "ctx-used" not in hidden:
            ctx_parts.append(ctx_text)
        if ctx_pct and "ctx-pct" not in hidden:
            ctx_parts.append(style(DIM, ctx_pct))

        left_groups = [" ".join(ctx_parts)]
        if "cache-req" not in hidden:
            left_groups.append(format_pair(f"缓存{cjk_gap}", cache_req, visible("cache-sess", cache_sess), "%"))
        if "ttft-req" not in hidden:
            left_groups.append(format_pair("TTFT ", ttft_req, visible("ttft-sess", ttft_sess), "s"))
        if "tps-req" not in hidden:
            left_groups.append(format_pair("TPS ", tps_req, visible("tps-sess", tps_sess), ""))
        left = vline.join(filter(None, left_groups))

        quota_body = quota_slash.join(filter(None, (
            format_quota_window("5h ", visible("q5-pct", pct_5h), visible("q5-cd", countdown_5h)),
            format_quota_window(f"周{cjk_gap}", visible("qw-pct", pct_week), visible("qw-cd", countdown_week)),
        )))
        quota_group = style(MUTED, f"{quota_label} ") + quota_body if quota_body else ""
        right = vline.join(filter(None, (visible("model", model_text), quota_group)))

        return align_sides(left, right, width, compact)

    hidden = set()
    for compact in (False, True):
        line = compose(hidden, compact)
        if line is not None:
            return line

    remaining_5h = quota_5h.remaining if quota_5h is not None else 100.0
    remaining_week = quota_week.remaining if quota_week is not None else 100.0
    drop_first, drop_last = ("q5-pct", "qw-pct") if remaining_5h >= remaining_week else ("qw-pct", "q5-pct")

    steps = (
        ("ctx-pct",),
        ("qw-cd",),
        ("ttft-sess",),
        ("tps-sess",),
        ("cache-sess",),
        ("ttft-req",),
        ("tps-req",),
        (drop_first,),
        ("model",),
        (drop_last, "q5-cd"),
        ("cache-req",),
        ("ctx-used",),
    )
    for keys in steps:
        hidden.update(keys)
        line = compose(hidden, compact=True)
        if line is not None:
            return line


if __name__ == "__main__":
    try:
        sys.stdout.write(render(json.loads(sys.stdin.read())) + "\n")
    except Exception as exc:
        tb = exc.__traceback__
        while tb.tb_next is not None and tb.tb_next.tb_frame.f_code.co_filename == __file__:
            tb = tb.tb_next
        sys.stdout.write(f"{ERR}statusline error (L{tb.tb_lineno}): {type(exc).__name__}: {exc}{RESET}\n")
