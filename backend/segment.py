"""Lossless German boundary detection. Offsets are Unicode code points."""

import regex

BOUNDARY = regex.compile(r'(?:[.!?…]+[“”"’»«›)\]]*|\r?\n[ \t]*\r?\n)\s*')
ABBREVIATION = regex.compile(
    r"(?i)(?:\b(?:dr|prof|bzw|ca|nr|str|vgl|inkl|fr|hr|st|abb|bsp|tel)|\b(?:z\.\s*b|u\.\s*a|d\.\s*h|u\.\s*ä)|\b(?:z|u|d)(?=\.\s*[bahä]\.))\.$"
)
TERMINAL = regex.compile(r"(?i)\b(?:usw|etc)\.$")


def segment(text: str) -> list[str]:
    parts = []
    start = 0
    for m in BOUNDARY.finditer(text):
        end = m.end()
        if end == len(text):
            break
        suffix = m.group().rstrip()
        gap = m.group()[len(suffix) :]
        if gap.count("\n") < 2:
            if not gap and text[end] not in '„"«»':
                continue
            before = text[max(start, m.start() - 48) : m.start() + 1]
            if suffix == ".":
                if ABBREVIATION.search(before) or (
                    regex.search(r"\b[ZzUuDd]\.$", before)
                    and regex.match(r"(?i)[abhä]\.", text[end : end + 2])
                ):
                    continue
                if TERMINAL.search(before) and not text[end].isupper():
                    continue
                if regex.search(r"\b[A-ZÄÖÜ]\.$", before) and text[end].isupper():
                    continue
                if regex.search(r"\d\.$", before) and regex.match(
                    r"(Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b",
                    text[end:],
                ):
                    continue
            if (suffix[-1:] in '“”"’»«›' or suffix in ("…", "...")) and text[
                end
            ].islower():
                continue
        if text[start:end].strip():
            parts.append(text[start:end])
            start = end
    if text[start:].strip():
        parts.append(text[start:])
    elif parts:
        parts[-1] += text[start:]
    return parts


def valid_cut(text: str, offset: int) -> bool:
    return 0 < offset < len(text) and any(
        m.end() == offset for m in regex.finditer(r"\X", text)
    )
