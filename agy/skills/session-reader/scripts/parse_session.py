import json
import re
import sys

AGY_REQ_OPEN_RE = re.compile(
    r"(?:^|(?<=</USER_REQUEST>)|(?<=</ADDITIONAL_METADATA>)|(?<=</USER_SETTINGS_CHANGE>))\s*<USER_REQUEST>\n?"
)
AGY_REQ_CLOSE_RE = re.compile(
    r"\n?</USER_REQUEST>(?=\s*(?:<ADDITIONAL_METADATA>|<USER_SETTINGS_CHANGE>|<USER_REQUEST>|$))"
)
AGY_TIME_RE = re.compile(r"^The current local time is:[^\n]*\n*")
AGY_META_RE = re.compile(r"\s*<ADDITIONAL_METADATA>\n?(.*?)\n?</ADDITIONAL_METADATA>\s*", re.DOTALL)
AGY_SETTINGS_RE = re.compile(r"\s*<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>\s*", re.DOTALL)

CLAUDE_SYS_TAG_RE = re.compile(
    r"<(system-reminder|local-command-caveat|local-command-stdout|local-command-stderr|"
    r"command-name|command-message|command-args|task-notification)>.*?</\1>",
    re.DOTALL,
)
INTERRUPTED_TEXTS = {
    "[Request interrupted by user]",
    "[Request interrupted by user for tool use]",
}


def iter_records(path):
    with open(path, encoding="utf-8") as file:
        for line in file:
            stripped = line.strip()
            if stripped:
                yield json.loads(stripped)


def clean_agy_user(text):
    def keep_mentions(match):
        extra = AGY_TIME_RE.sub("", match.group(1)).strip()
        return f"\n\n{extra}\n\n" if extra else "\n\n"

    text = AGY_REQ_OPEN_RE.sub("", text)
    text = AGY_REQ_CLOSE_RE.sub("\n\n", text)
    text = AGY_SETTINGS_RE.sub("\n\n", text)
    text = AGY_META_RE.sub(keep_mentions, text)
    return text.strip()


def iter_antigravity(path):
    active = []
    for record in iter_records(path):
        source = record["source"]
        record_type = record["type"]
        if source == "USER_EXPLICIT" and record_type == "USER_INPUT":
            role = "USER"
            text = clean_agy_user(record["content"])
        elif source == "MODEL" and record_type == "PLANNER_RESPONSE":
            role = "ASSISTANT"
            text = record.get("content", "").strip()
        else:
            continue

        step_index = record["step_index"]
        while active and active[-1][0] >= step_index:
            active.pop()

        if text:
            active.append((step_index, role, text))

    for _, role, text in active:
        yield role, text


def clean_claude_user(text):
    text = CLAUDE_SYS_TAG_RE.sub("", text).strip()
    return "" if text in INTERRUPTED_TEXTS else text


def extract_claude_user(content):
    if isinstance(content, str):
        return clean_claude_user(content)

    parts = []
    for block in content:
        block_type = block["type"]
        if block_type == "image":
            parts.append("[Image]")
        elif block_type == "text":
            text = clean_claude_user(block["text"])
            if text:
                parts.append(text)
    return "\n".join(parts)


def extract_claude_assistant(content):
    parts = []
    for block in content:
        if block["type"] == "text":
            text = block["text"].strip()
            if text:
                parts.append(text)
    return "\n\n".join(parts)


def iter_claude(path):
    for record in iter_records(path):
        record_type = record["type"]
        if record_type == "user":
            if record.get("isMeta") or record.get("isCompactSummary"):
                continue
            origin = record.get("origin")
            if origin is not None and origin["kind"] != "human":
                continue
            text = extract_claude_user(record["message"]["content"])
            if text:
                yield "USER", text
        elif record_type == "attachment":
            attachment = record["attachment"]
            if attachment["type"] == "queued_command" and attachment["origin"]["kind"] == "human":
                text = clean_claude_user(attachment["prompt"])
                if text:
                    yield "USER", text
        elif record_type == "assistant":
            text = extract_claude_assistant(record["message"]["content"])
            if text:
                yield "ASSISTANT", text


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    _, kind, path = sys.argv
    parsers = {"antigravity": iter_antigravity, "claude": iter_claude}

    for index, (role, text) in enumerate(parsers[kind](path), 1):
        if index > 1:
            print()
        print(f"=== [{index}] {role} ===")
        print(text)


if __name__ == "__main__":
    main()
