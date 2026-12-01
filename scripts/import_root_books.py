#!/usr/bin/env python3
"""Import the loose PDFs and EPUBs in the repository root into the library.

The source books are intentionally gitignored. This script keeps their import
repeatable while the processed chapter data, reader pages, covers, and catalog
remain part of the site.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from html import escape
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw_extract"
BOOKS = ROOT / "books"
ASSETS = ROOT / "assets" / "library" / "covers"

sys.path.insert(0, str(ROOT / "scripts"))
import build_library as lib  # noqa: E402
import generate_book_pages as page_builder  # noqa: E402


PDFS = {
    "zero-to-one": "Zero to One notes on Startups and Innovation.pdf",
    "being-nixon": "_OceanofPDF.com_Being_Nixon_-_Evan_Thomas.pdf",
    "bismarck": "_OceanofPDF.com_Bismarck__A_Life_-_Jonathan_Steinberg.pdf",
    "deng-xiaoping": "_OceanofPDF.com_Deng_Xiaoping_and_the_Transformation_of_China_-_Ezra_F_Vogel.pdf",
    "diplomacy": "_OceanofPDF.com_Diplomacy_-_Henry_Kissinger.pdf",
    "kissinger": "_OceanofPDF.com_Kissinger_-_Walter_Isaacson.pdf",
    "kissinger-the-negotiator": "_OceanofPDF.com_Kissinger_the_Negotiator_-_James_K_Sebenius.pdf",
    "nuclear-folly": "_OceanofPDF.com_Nuclear_Folly_-_Serhii_Plokhy.pdf",
    "richard-nixon": "_OceanofPDF.com_Richard_Nixon_-_John_A_Farrell.pdf",
    "the-man-who-ran-washington": "_OceanofPDF.com_The_Man_Who_Ran_Washington_-_Peter_Baker_and_Susan_Glasser.pdf",
    "thirteen-days": "_OceanofPDF.com_Thirteen_Days_-_Robert_F_Kennedy.pdf",
    "high-output-management": "_OceanofPDF.com_High_Output_Management_-_Andrew_S_Grove.pdf",
    "the-brothers-karamazov": "Brothers karamazov.pdf",
}

EPUBS = {
    "black-swan": "black swan.epub",
    "antifragile": "Antifragile.epub",
}

META = {
    "zero-to-one": {
        "title": "Zero to One: Notes on Startups, or How to Build the Future",
        "author": "Peter Thiel and Blake Masters", "year": "2014",
        "tagline": "Notes on startups and the work of creating something new",
        "blurb": "A first-principles argument for building businesses that make the future different.",
        "accent": "#66d2c1", "dedication": "",
    },
    "being-nixon": {
        "title": "Being Nixon: A Man Divided", "author": "Evan Thomas", "year": "2015",
        "tagline": "A life in tension with itself", "blurb": "Richard Nixon’s private struggles and public ascent, from Congress to the presidency and beyond.",
        "accent": "#c89553", "dedication": "",
    },
    "bismarck": {
        "title": "Bismarck: A Life", "author": "Jonathan Steinberg", "year": "2011",
        "tagline": "The statesman who made modern Germany", "blurb": "A political biography of Otto von Bismarck and the state he helped create.",
        "accent": "#b8a06a", "dedication": "To my partner, Marion Kant",
    },
    "deng-xiaoping": {
        "title": "Deng Xiaoping and the Transformation of China", "author": "Ezra F. Vogel", "year": "2011",
        "tagline": "The making of the Deng era", "blurb": "The political choices and reforms that reshaped China from 1969 to 1992.",
        "accent": "#cf5947", "dedication": "",
    },
    "diplomacy": {
        "title": "Diplomacy", "author": "Henry Kissinger", "year": "1994",
        "tagline": "Statesmanship and the balance of power", "blurb": "A sweeping history of international order, diplomacy, and the people who shaped them.",
        "accent": "#6c98c5", "dedication": "",
    },
    "kissinger": {
        "title": "Kissinger: A Biography", "author": "Walter Isaacson", "year": "1992",
        "tagline": "The life and statecraft of Henry Kissinger", "blurb": "A biography tracing Kissinger’s rise and his role in American foreign policy.",
        "accent": "#9f8359", "dedication": "",
    },
    "kissinger-the-negotiator": {
        "title": "Kissinger the Negotiator: Lessons from Dealmaking at the Highest Level", "author": "James K. Sebenius, R. Nicholas Burns, and Robert H. Mnookin", "year": "2018",
        "tagline": "Negotiation under pressure", "blurb": "A close study of Henry Kissinger’s strategy, tactics, and negotiating practice.",
        "accent": "#7eaa9a", "dedication": "",
    },
    "nuclear-folly": {
        "title": "Nuclear Folly: A History of the Cuban Missile Crisis", "author": "Serhii Plokhy", "year": "2021",
        "tagline": "Thirteen days at the nuclear brink", "blurb": "The Cuban Missile Crisis told through the decisions and misread signals on both sides.",
        "accent": "#df624e", "dedication": "",
    },
    "richard-nixon": {
        "title": "Richard Nixon: The Life", "author": "John A. Farrell", "year": "2017",
        "tagline": "The life of an American president", "blurb": "A full political biography of Richard Nixon, from his early career through exile.",
        "accent": "#718ca8", "dedication": "To Marjorie Farrell and J. Craig Baker, with whom I shared these times",
    },
    "the-man-who-ran-washington": {
        "title": "The Man Who Ran Washington: The Life and Times of James A. Baker III", "author": "Peter Baker and Susan Glasser", "year": "2020",
        "tagline": "Power at the center of American politics", "blurb": "James Baker’s career across five administrations and the changing Republican Party.",
        "accent": "#c0a56a", "dedication": "",
    },
    "thirteen-days": {
        "title": "Thirteen Days: A Memoir of the Cuban Missile Crisis", "author": "Robert F. Kennedy", "year": "1969",
        "tagline": "An eyewitness account of October 1962", "blurb": "Robert Kennedy’s account of the decisions, arguments, and uncertainty inside the White House.",
        "accent": "#d47d60", "dedication": "",
    },
    "high-output-management": {
        "title": "High Output Management", "author": "Andrew S. Grove", "year": "1983",
        "tagline": "A practical system for managerial leverage", "blurb": "Intel co-founder Andrew Grove’s guide to building productive teams, improving managerial leverage, and turning daily work into measurable output.",
        "accent": "#d49a60", "dedication": "",
    },
    "the-brothers-karamazov": {
        "title": "The Brothers Karamazov", "author": "Fyodor Dostoevsky", "year": "1880",
        "tagline": "A novel of family, faith, freedom, and responsibility", "blurb": "The Karamazov brothers collide over inheritance, belief, and their father’s murder.",
        "accent": "#b59ad5", "dedication": "",
    },
    "black-swan": {
        "title": "The Black Swan: The Impact of the Highly Improbable", "author": "Nassim Nicholas Taleb", "year": "2007",
        "tagline": "The impact of the highly improbable", "blurb": "An inquiry into rare events, human knowledge, and the limits of prediction.",
        "accent": "#8e9ed1", "dedication": "To Benoît Mandelbrot, a Greek among Romans",
    },
    "antifragile": {
        "title": "Antifragile: Things That Gain from Disorder", "author": "Nassim Nicholas Taleb", "year": "2012",
        "tagline": "Things that gain from disorder", "blurb": "A framework for understanding systems that grow stronger through stress and uncertainty.",
        "accent": "#88b67a", "dedication": "To Sarah Josephine Taleb",
    },
}


def ensure_pdf_text(slug: str, filename: str) -> tuple[list[str], str]:
    path = ROOT / filename
    if not path.is_file():
        raise FileNotFoundError(f"Expected source PDF is missing: {path}")
    pdfinfo = shutil.which("pdfinfo")
    converter = shutil.which("pdftotext")
    if not converter:
        raise RuntimeError("Poppler's pdftotext is required to import root PDFs")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    RAW.mkdir(exist_ok=True)
    txt_path = RAW / f"{slug}.txt"
    subprocess.run([converter, "-layout", "-enc", "UTF-8", str(path), str(txt_path)], check=True)
    if pdfinfo:
        info = subprocess.run([pdfinfo, str(path)], capture_output=True, text=True, check=True).stdout
        page_match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.M)
        if page_match:
            print(f"  source PDF: {page_match.group(1)} pages; sha256 {digest[:16]}")
    lines = lib.load_pdf_source(txt_path.name)
    # Restore glyphs that this PDF's embedded fonts map to private-use codes.
    replacements = {"": "Th", "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
    return [line.translate(str.maketrans(replacements)) for line in lines], digest


PART_RE = re.compile(r"^\s*PART\s+(ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|[IVXLC]+|\d{1,2})\s*[:—–-]?\s*(.*?)\s*$", re.I)
ROMAN_PART_RE = re.compile(r"^\s*([IVXLC]+)\.\s+([A-Z][A-Z ‘'’&-].+)$")
BOOK_RE = re.compile(r"^\s*BOOK\s*([IVXLC]+|\d+)\s*[:.]?\s*(.*?)\s*$", re.I)
CHAPTER_RE = re.compile(r"^\s*(?:CHAPTER\s+)?(\d{1,3})\s*[:.)]?\s+(.+?)\s*$", re.I)
CHAPTER_ONLY_RE = re.compile(r"^\s*CHAPTER\s+(\d{1,3})\s*$", re.I)
SPECIAL_RE = re.compile(r"^\s*(PREFACE|INTRODUCTION|PROLOGUE|FOREWORD(?:\s+BY\s+.+)?|EPILOGUE|AFTERWORD(?:\s+BY\s+.+)?|CONCLUSION)\b\s*[:—–-]?\s*(.*?)\s*$", re.I)
TOC_END = {
    "notes", "bibliography", "references", "index", "illustrations", "illustration credits",
    "photographic acknowledgements", "acknowledgments", "acknowledgements", "about the author",
    "about the authors", "other books by this author", "select bibliography", "glossary",
    "abbreviations", "key people in the deng era",
}


def roman_int(value: str) -> int:
    return lib.roman_value(value) if value.isalpha() else int(value)


def roman_text(value: str) -> str:
    return lib.roman_numeral(roman_int(value))


def ordinal_int(value: str) -> int:
    return lib.ORDINALS[value.upper()] if value.upper() in lib.ORDINALS else roman_int(value)


def parse_pdf_contents(slug: str, lines: list[str]) -> tuple[list[dict], list[dict], int]:
    """Parse visible contents entries, retaining wrapped titles and part groupings."""
    contents_index = next((i for i, line in enumerate(lines[:1800] if slug == "the-brothers-karamazov" else lines[:700])
                           if re.fullmatch(r"\s*(?:table of )?contents\s*", line, re.I)), None)
    if contents_index is None:
        raise ValueError(f"{slug}: no table of contents heading found")
    parts: list[dict] = [{"roman": "I", "name": "Opening chapters"}]
    current_part = 0
    entries: list[dict] = []
    last_entry: dict | None = None
    last_idx = contents_index
    deng_sections = {
        "Deng's Background", "Deng's Tortuous Road to the Top, 1969–1977",
        "Creating the Deng Era, 1978–1980", "The Deng Era, 1978–1989",
        "Challenges to the Deng Era, 1989–1992", "Deng's Place in History",
    }
    stop_scan = False

    for idx in range(contents_index + 1, min(len(lines), contents_index + 420)):
        raw = lines[idx]
        text = re.sub(r"\s+", " ", raw).strip()
        if not text or re.fullmatch(r"\d{1,4}", text) or "OceanofPDF.com" in text:
            continue
        last_idx = idx

        part_match = PART_RE.match(text)
        book_match = BOOK_RE.match(text)
        roman_match = ROMAN_PART_RE.match(text)
        if part_match:
            marker, title = part_match.groups()
            number = ordinal_int(marker)
            if slug == "high-output-management":
                title = {
                    1: "The Breakfast Factory",
                    2: "Management Is a Team Game",
                    3: "Team of Teams",
                    4: "The Players",
                }.get(number, title.title())
            parts.append({"roman": lib.roman_numeral(number), "name": f"Part {lib.roman_numeral(number)}{': ' + title if title else ''}"})
            current_part = len(parts) - 1
            last_entry = None
            continue
        if roman_match and len(entries) > 1:
            marker, title = roman_match.groups()
            parts.append({"roman": roman_text(marker), "name": f"Part {roman_text(marker)}: {title.title()}"})
            current_part = len(parts) - 1
            last_entry = None
            continue
        if book_match and slug != "the-brothers-karamazov":
            marker, title = book_match.groups()
            number = roman_int(marker)
            parts.append({"roman": lib.roman_numeral(number), "name": f"Book {lib.roman_numeral(number)}{': ' + title.title() if title else ''}"})
            current_part = len(parts) - 1
            last_entry = None
            continue

        if slug == "deng-xiaoping" and text in deng_sections:
            parts.append({"roman": lib.roman_numeral(len(parts) + 1), "name": text})
            current_part = len(parts) - 1
            last_entry = None
            continue

        if text.casefold().rstrip(" .") in TOC_END:
            if entries:
                break
            continue
        if slug == "high-output-management" and text.casefold().rstrip(".…") == "one more thing":
            entry = {"title": "One More Thing…", "source_heading": "One More Thing…",
                     "number_label": "One More Thing", "roman": "One More Thing",
                     "part_index": current_part, "toc_index": idx}
            entries.append(entry)
            last_entry = entry
            continue
        if text.casefold().startswith(("illustrations", "maps", "list of ", "copyright", "cover", "title page", "dedication")):
            last_entry = None
            continue

        chapter_only = CHAPTER_ONLY_RE.match(text)
        chapter_match = CHAPTER_RE.match(text)
        special = SPECIAL_RE.match(text)
        candidate = None
        number_label = ""
        if chapter_only:
            number = int(chapter_only.group(1))
            candidate = ""
            number_label = f"Chapter {number}"
        elif chapter_match and (re.match(r"^\s*\d", text) or re.match(r"^\s*CHAPTER\s+\d", text, re.I)):
            number, candidate = chapter_match.groups()
            number_label = f"Chapter {int(number)}"
        elif special:
            kind, trailing = special.groups()
            kind = re.sub(r"\s+", " ", kind.title())
            if kind.lower().startswith("foreword") or kind.lower().startswith("afterword"):
                display = kind
            else:
                display = f"{kind}: {trailing}" if trailing else kind
            source_heading = kind.split(" by")[0] if kind.lower().startswith(("foreword by", "afterword by")) else display
            if slug == "high-output-management" and kind.casefold() == "foreword":
                display = source_heading = "Foreword to the Vintage Books Edition"
            if slug == "kissinger" and kind.casefold() == "introduction":
                source_heading = "Introduction"
            candidate = trailing
            number_label = kind
            entry = {"title": display, "source_heading": source_heading, "number_label": number_label,
                     "roman": kind, "part_index": current_part, "toc_index": idx}
            if slug == "kissinger" and kind.casefold() == "introduction":
                entry["kissinger_fixed_source"] = True
            entries.append(entry)
            last_entry = entry
            continue

        if number_label:
            numeric = re.search(r"\d+", number_label)
            # A repeated first heading marks the start of body text when the
            # contents page has no trailing notes or index entry.
            if numeric and numeric.group(0) == "1" and sum(
                1 for entry in entries if entry["number_label"].startswith("Chapter ")
            ) >= 4:
                break
            candidate = candidate or ""
            # Some source TOCs use numbered uppercase display labels followed by a subtitle line.
            entry = {"title": candidate, "source_heading": candidate, "number_label": number_label,
                     "roman": re.search(r"\d+", number_label).group(0), "part_index": current_part,
                     "toc_index": idx}
            if slug == "high-output-management":
                entry["strict_heading_match"] = True
            if slug == "kissinger" and candidate and re.fullmatch(r"[A-Z][A-Z ’'&-]+", candidate):
                entry["kissinger_head"] = True
            entries.append(entry)
            last_entry = entry
            continue

        if last_entry and slug == "kissinger" and last_entry.get("kissinger_head"):
            if not last_entry.get("kissinger_subtitle_started"):
                last_entry["title"] += " — " + text
                last_entry["kissinger_subtitle_started"] = True
            else:
                last_entry["title"] += " " + text
            last_entry["toc_last_index"] = idx
            continue
        if last_entry and slug == "kissinger" and last_entry.get("kissinger_fixed_source"):
            last_entry["title"] += " " + text
            last_entry["toc_last_index"] = idx
            continue
        if last_entry and not text.casefold().startswith("chapter summaries"):
            # Continuation lines are how many print contents wrap long chapter titles.
            if last_entry.get("title"):
                last_entry["title"] += " " + text
                last_entry["source_heading"] += " " + text
            else:
                last_entry["title"] = last_entry["source_heading"] = text
            last_entry["toc_last_index"] = idx
            continue

        if slug == "kissinger" and re.match(r"^\d+\.\s+[A-Z][A-Z ’'&-]+$", text):
            number, title = re.match(r"^(\d+)\.\s+(.+)$", text).groups()
            entry = {"title": title, "source_heading": title, "number_label": f"Chapter {number}",
                     "roman": number, "part_index": current_part, "toc_index": idx}
            entries.append(entry)
            last_entry = entry
            continue

        # Ignore map/section descriptions that are not chapter titles.
        last_entry = None

    if not entries:
        raise ValueError(f"{slug}: no chapter entries parsed from contents")
    # Remove unused initial grouping and normalize references to retained parts.
    used = sorted({entry["part_index"] for entry in entries})
    remap = {old: new for new, old in enumerate(used)}
    parts = [parts[index] for index in used]
    for i, part in enumerate(parts):
        part.setdefault("roman", lib.roman_numeral(i + 1))
    for entry in entries:
        entry["part_index"] = remap[entry["part_index"]]
    # Merged, wrapped title text cannot always be used to locate the body heading.
    for entry in entries:
        entry["source_heading"] = re.sub(r"\s+", " ", entry["source_heading"]).strip()
        entry["title"] = re.sub(r"\s+", " ", entry["title"]).strip()
    return entries, parts, last_idx


def chapter_body(lines: list[str], chapters: list[dict], parts: list[dict], search_from: int,
                 *, stop_markers: tuple[str, ...] = ()) -> list[dict]:
    located = []
    cursor = search_from
    missing = []
    for ch in chapters:
        heading = ch.get("source_heading") or ch["title"]
        candidates = [heading, heading.split(" — ", 1)[0]]
        if not ch.get("strict_heading_match"):
            candidates.append(heading.split(":", 1)[0] if ":" in heading else heading)
        # Contents sometimes add dates or subtitles that are absent from the
        # printed chapter opener; editions also vary in their ligature encoding.
        candidates.extend([
            re.sub(r",?\s+\d{4}\s*[–—-]\s*\d{2,4}\s*$", "", heading),
            re.sub(r",?\s+\d{4}\s*$", "", heading),
            heading.replace("ﬀ", "ff").replace("ﬁ", "fi").replace("ﬂ", "fl"),
            heading.replace("Southern Africa Campaign", "Southern African Campaign"),
        ])
        matches = []
        number = re.search(r"\d+", ch.get("number_label", ""))
        if number and ch.get("numbered_heading", True):
            numbered_match = find_numbered_heading(lines, int(number.group(0)), candidates, cursor)
            if numbered_match:
                matches.append(numbered_match)
        # Long contents titles can recur in endnotes, while some body editions
        # print the title without its chapter number. Compare both kinds of
        # match and keep the earliest real opener after the previous chapter.
        matches.extend(found for candidate in dict.fromkeys(candidates)
                       if candidate and (found := lib.find_heading(lines, candidate, cursor)))
        match = min(matches, key=lambda found: found[0]) if matches else None
        if not match:
            match = lib.find_printed_chapter_heading(lines, ch["number_label"], cursor)
        if not match:
            missing.append(ch["title"])
            continue
        boundary, title_end = match
        located.append((ch, boundary, title_end))
        cursor = title_end + 1
    if missing:
        raise ValueError(f"chapter headings not found ({len(missing)}): {', '.join(missing[:8])}")

    result = [{"roman": part.get("roman") or lib.roman_numeral(i + 1),
               "name": part.get("name") or f"Part {i + 1}",
               "subtitle": part.get("name", ""), "chapters": []} for i, part in enumerate(parts)]
    stop_normal = {lib.normalized_heading(item) for item in stop_markers}
    for i, (ch, boundary, title_end) in enumerate(located):
        end = located[i + 1][1] if i + 1 < len(located) else len(lines)
        if i + 1 < len(located) and located[i + 1][0]["part_index"] != ch["part_index"]:
            b = lib.find_part_boundary(lines, title_end + 1, end, parts[located[i + 1][0]["part_index"]])
            if b is not None:
                end = b
        if i + 1 == len(located) and stop_markers:
            for j in range(title_end + 1, len(lines)):
                marker = lib.normalized_heading(lines[j].strip().casefold().rstrip(" ."))
                if marker in stop_normal:
                    end = min(end, lib.heading_block_start(lines, j))
                    break
        paras = lib.pdf_reflow(lines[title_end + 1:end], reference_lines=lines)
        if not paras:
            raise ValueError(f"empty source text for chapter: {ch['title']}")
        result[ch["part_index"]]["chapters"].append({
            "number_label": ch["number_label"], "roman": ch["roman"],
            "title": ch["title"], "paragraphs": paras,
        })
    return [part for part in result if part["chapters"]]


def find_numbered_heading(lines: list[str], number: int, titles: list[str], cursor: int) -> tuple[int, int] | None:
    """Prefer an actual numbered body opener over an earlier contents summary or mention."""
    targets = [lib.normalized_heading(title) for title in titles if title]
    targets = [target for target in targets if target]
    token = re.compile(r"^\s*(?:CHAPTER\s+)?(\d{1,3})(?:\s*[:.)]\s*|\s+)?(.*?)\s*$", re.I)
    for i in range(max(0, cursor), len(lines)):
        m = token.match(lines[i])
        if not m or int(m.group(1)) != number:
            continue
        combined = [m.group(2).strip()] if m.group(2).strip() else []
        end = i
        for j in range(i + 1, min(len(lines), i + 6)):
            text = lines[j].strip()
            if not text:
                if combined:
                    break
                continue
            if "OceanofPDF.com" in text:
                continue
            # If the title is separated from a lone chapter number, gather its
            # wrapped lines until a paragraph break or the title has matched.
            if re.match(r"^(?:CHAPTER\s+)?\d{1,3}(?:\s*[:.)]|\s*$)", text, re.I):
                break
            combined.append(text)
            end = j
            norm = lib.normalized_heading(" ".join(combined))
            if any(norm == target or norm.startswith(target) for target in targets):
                return lib.heading_block_start(lines, i), end
            # An ordinary paragraph after a lone numeric heading begins too
            # soon to be part of its title.
            if len(norm) > max((len(target) for target in targets), default=0) + 30:
                break
        norm = lib.normalized_heading(" ".join(combined))
        if combined and any(norm == target or norm.startswith(target) for target in targets):
            return lib.heading_block_start(lines, i), end
    return None


def import_pdf(slug: str, filename: str) -> dict:
    lines, digest = ensure_pdf_text(slug, filename)
    if slug == "the-brothers-karamazov":
        parts = parse_karamazov(lines)
    elif slug == "thirteen-days":
        parts = parse_thirteen_days(lines)
    else:
        chapters, toc_parts, toc_end = parse_pdf_contents(slug, lines)
        if slug == "deng-xiaoping":
            for chapter in chapters:
                chapter["numbered_heading"] = False
        stops = ("notes", "bibliography", "index", "illustrations", "about the author",
                 "acknowledgments", "acknowledgments and notes")
        if slug == "kissinger-the-negotiator":
            stops = ("notes", "bibliography", "index", "acknowledgments", "acknowledgments and notes")
        parts = chapter_body(lines, chapters, toc_parts, toc_end + 1, stop_markers=stops)
    meta = {**META[slug], "slug": slug, "theme": slug, "source_file": filename,
            "source_sha256": digest, "language": "English"}
    lib.write_book(slug, meta, parts)
    return json.loads((BOOKS / slug / "meta.json").read_text(encoding="utf-8"))


def parse_karamazov(lines: list[str]) -> list[dict]:
    """Use the actual twelve Book headings; this scan restores TOC omissions."""
    book_re = re.compile(r"^\s*BOOK\s+([IVXLC]+)[.:]?\s*(.+?)\s*$", re.I)
    part_re = re.compile(r"^\s*PART\s+([IVXLC]+)\s*$", re.I)
    chapter_re = re.compile(r"^\s*Chapter\s+(\d+)(?:\s*:\s*|\s+)?(.*?)\s*$", re.I)
    book_positions = []
    body_start = next((i for i, line in enumerate(lines[500:], 500) if book_re.match(line)), None)
    if body_start is None:
        raise ValueError("The Brothers Karamazov: body Book headings not found")
    outer_part = "I"
    current_book = None
    for i in range(body_start, len(lines)):
        mpart = part_re.match(lines[i])
        if mpart:
            outer_part = mpart.group(1).upper()
            continue
        mbook = book_re.match(lines[i])
        if mbook:
            current_book = (mbook.group(1).upper(), re.sub(r"\s+", " ", mbook.group(2)).strip(), outer_part, i)
            book_positions.append(current_book)
    if [b[0] for b in book_positions] != list("I II III IV V VI VII VIII IX X XI XII".split()):
        found = [b[0] for b in book_positions]
        raise ValueError(f"The Brothers Karamazov: expected Books I–XII, found {found}")

    epilogue_start = next((i for i in range(book_positions[-1][3] + 1, len(lines))
                           if lines[i].strip().casefold() == "epilogue"), None)
    if epilogue_start is None:
        raise ValueError("The Brothers Karamazov: body epilogue not found")
    intro_start = next((i for i, line in enumerate(lines[50:body_start], 50)
                        if line.strip().casefold() == "introduction"), None)
    from_author_start = next((i for i in range((intro_start or 50) + 1, body_start)
                              if lines[i].strip().casefold() == "from the author"), None)
    part_i_start = next((i for i in range((from_author_start or body_start - 1) + 1, body_start)
                         if part_re.match(lines[i]) and part_re.match(lines[i]).group(1).upper() == "I"), None)
    parts = []
    if intro_start is not None and from_author_start is not None and part_i_start is not None:
        opening_chapters = []
        intro_text = lib.pdf_reflow(lines[intro_start + 1:from_author_start], reference_lines=lines)
        author_text = lib.pdf_reflow(lines[from_author_start + 1:part_i_start], reference_lines=lines)
        if intro_text:
            opening_chapters.append({"number_label": "Introduction", "roman": "Introduction",
                                     "title": "Introduction", "paragraphs": intro_text})
        if author_text:
            opening_chapters.append({"number_label": "From the Author", "roman": "From the Author",
                                     "title": "From the Author", "paragraphs": author_text})
        if opening_chapters:
            parts.append({"roman": "P", "name": "Introduction", "subtitle": "Introduction",
                          "chapters": opening_chapters})
    for bi, (book_roman, book_name, outer, book_line) in enumerate(book_positions):
        end = book_positions[bi + 1][3] if bi + 1 < len(book_positions) else epilogue_start
        starts = []
        for i in range(book_line + 1, end):
            m = chapter_re.match(lines[i])
            if not m:
                continue
            number, first_title = m.groups()
            title_end = i
            title = re.sub(r"\s+", " ", first_title).strip()
            if not title:
                title_end = next((j for j in range(i + 1, end) if lines[j].strip()), i)
                title = re.sub(r"\s+", " ", lines[title_end]).strip()
            else:
                heading_indent = len(lines[i]) - len(lines[i].lstrip())
                j = i + 1
                while j < end and lines[j].strip():
                    indent = len(lines[j]) - len(lines[j].lstrip())
                    if indent > heading_indent + 2:
                        break
                    title += " " + re.sub(r"\s+", " ", lines[j]).strip()
                    title_end = j
                    j += 1
            starts.append((i, title_end, int(number), title))
        if not starts:
            raise ValueError(f"The Brothers Karamazov Book {book_roman}: no chapters found")
        expected = list(range(1, len(starts) + 1))
        if [item[2] for item in starts] != expected:
            raise ValueError(f"The Brothers Karamazov Book {book_roman}: nonsequential chapter labels")
        chs = []
        for ci, (start, title_end, number, title) in enumerate(starts):
            content_end = starts[ci + 1][0] if ci + 1 < len(starts) else end
            body = lib.pdf_reflow(lines[title_end + 1:content_end], reference_lines=lines)
            if not body:
                raise ValueError(f"The Brothers Karamazov: empty Book {book_roman}, Chapter {number}")
            chs.append({"number_label": f"Chapter {number}", "roman": str(number),
                        "title": title, "paragraphs": body})
        parts.append({"roman": book_roman, "name": f"Part {outer} · Book {book_roman}: {book_name.title()}",
                      "subtitle": book_name.title(), "chapters": chs})

    epi_end = next((i for i in range(epilogue_start + 1, len(lines))
                    if lines[i].strip().casefold() == "notes"), len(lines))
    epi_starts = []
    for i in range(epilogue_start + 1, epi_end):
        match = chapter_re.match(lines[i])
        if not match:
            continue
        number, first_title = match.groups()
        title_end = i
        title = re.sub(r"\s+", " ", first_title).strip()
        if not title:
            title_end = next((j for j in range(i + 1, epi_end) if lines[j].strip()), i)
            title = re.sub(r"\s+", " ", lines[title_end]).strip()
        else:
            heading_indent = len(lines[i]) - len(lines[i].lstrip())
            j = i + 1
            while j < epi_end and lines[j].strip():
                indent = len(lines[j]) - len(lines[j].lstrip())
                if indent > heading_indent + 2:
                    break
                title += " " + re.sub(r"\s+", " ", lines[j]).strip()
                title_end = j
                j += 1
        epi_starts.append((i, title_end, int(number), title))
    if [item[2] for item in epi_starts] != [1, 2, 3]:
        raise ValueError("The Brothers Karamazov: epilogue should have three numbered sections")
    epi_chapters = []
    for ei, (start, title_end, number, title) in enumerate(epi_starts):
        content_end = epi_starts[ei + 1][0] if ei + 1 < len(epi_starts) else epi_end
        body = lib.pdf_reflow(lines[title_end + 1:content_end], reference_lines=lines)
        if not body:
            raise ValueError(f"The Brothers Karamazov: empty epilogue section {number}")
        epi_chapters.append({"number_label": f"Chapter {number}", "roman": str(number),
                             "title": title, "paragraphs": body})
    parts.append({"roman": "E", "name": "Epilogue", "subtitle": "Epilogue", "chapters": epi_chapters})
    return parts


def parse_thirteen_days(lines: list[str]) -> list[dict]:
    """Use the book's quotation bookmarks as its original narrative sections."""
    idx = next(i for i, line in enumerate(lines) if re.fullmatch(r"\s*contents\s*", line, re.I))
    quotes = []
    for line in lines[idx + 1:idx + 50]:
        text = re.sub(r"\s+", " ", line).strip().strip("\"“”")
        if text.startswith("AFTERWORD") or text.startswith("THE CUBAN"):
            break
        if text.startswith("“") or (line.strip().startswith("“") and "…”" in line):
            q = re.sub(r"\s+", " ", line.strip()).strip("\"“” …")
            if len(q) >= 12:
                quotes.append(q)
    # The source contents wraps one final quoted heading over two lines.
    if quotes and "country's" in quotes[-1].lower():
        quotes[-1] = quotes[-1] + " shoes"
    expected = 14
    if len(quotes) != expected:
        # Read the known consecutive set from the actual contents block, with wrapped lines joined.
        contents_lines = lines[idx + 1:idx + 35]
        raw_quotes = []
        for i, line in enumerate(contents_lines):
            s = line.strip()
            if s.startswith("“"):
                combined = s
                if "”" not in combined:
                    for nxt in contents_lines[i + 1: i + 3]:
                        combined += " " + nxt.strip()
                        if "”" in nxt:
                            break
                raw_quotes.append(re.sub(r"\s+", " ", combined).strip("“”\" "))
        quotes = raw_quotes
    if len(quotes) != expected:
        raise ValueError(f"Thirteen Days: expected 14 contents bookmarks, found {len(quotes)}")

    # The title page repeats the first contents bookmark. Start at the actual
    # memoir prose, whose first printed sentence begins "On Tuesday morning".
    body_start = next(i for i in range(idx + 70, len(lines))
                      if re.match(r"\s*ON TUESDAY MORNING,\s*October 16, 1962", lines[i], re.I))
    # Use the body occurrences after the foreword; these are the 14 marked section starts.
    positions = []
    cursor = body_start
    for quote in quotes:
        first = lib.normalized_heading(quote).split()
        found = None
        for width in range(min(8, len(first)), 2, -1):
            needle = " ".join(first[:width])
            for i in range(cursor, len(lines)):
                candidate = lib.normalized_heading(" ".join(lines[i:min(len(lines), i + 3)]))
                if needle in candidate:
                    found = i
                    break
            if found is not None:
                break
        if found is None:
            raise ValueError(f"Thirteen Days: narrative bookmark not located: {quote}")
        # The bookmark is printed between sections, after the preceding
        # paragraph. Start the new section at the first paragraph after the
        # complete bookmark heading. The first bookmark doubles as the memoir's
        # opening sentence, so its section begins at the narrative opening.
        start = body_start if not positions else None
        if positions:
            target = lib.normalized_heading(quote)
            joined = ""
            heading_end = found
            for j in range(found, min(len(lines), found + 5)):
                if lines[j].strip():
                    joined = lib.normalized_heading(joined + " " + lines[j])
                    heading_end = j
                    if target in joined:
                        break
            start = next((j for j in range(heading_end + 1, len(lines)) if lines[j].strip()), heading_end + 1)
        positions.append((quote, start, found))
        cursor = found + 1
    # A short foreword is a standalone opening chapter.
    foreword_heading = next((i for i in range(idx + 18, body_start)
                             if lines[i].strip().casefold() == "foreword"), None)
    chapters = []
    if foreword_heading is not None:
        foreword_body_start = next((j for j in range(foreword_heading + 1, body_start) if lines[j].strip()), foreword_heading + 1)
        foreword_end = positions[0][1]
        paras = lib.pdf_reflow(lines[foreword_body_start:foreword_end], reference_lines=lines)
        if paras:
            chapters.append({"number_label": "Foreword", "roman": "Foreword",
                             "title": "Foreword by Arthur Schlesinger, Jr.", "paragraphs": paras})
    afterword_start = next((i for i in range(positions[-1][2] + 1, len(lines))
                            if lines[i].strip().casefold() == "afterword"
                            and any("BY RICHARD E. NEUSTADT" in lines[j].upper()
                                    for j in range(i + 1, min(i + 3, len(lines))))), len(lines))
    for i, (quote, start, _match) in enumerate(positions):
        end = positions[i + 1][1] if i + 1 < len(positions) else afterword_start
        title = quote.rstrip(" .…")
        body = lib.pdf_reflow(lines[start:end], reference_lines=lines)
        if not body:
            raise ValueError(f"Thirteen Days: empty section {title}")
        chapters.append({"number_label": f"Section {i + 1}", "roman": str(i + 1),
                         "title": title, "paragraphs": body})
    if afterword_start < len(lines):
        docs_start = next((i for i in range(afterword_start + 1, len(lines))
                           if lines[i].strip().casefold() == "documents"), len(lines))
        afterword_body = next((j for j in range(afterword_start + 1, docs_start)
                               if lines[j].strip().upper().startswith("THE CUBAN MISSILE")), afterword_start + 1)
        afterword = lib.pdf_reflow(lines[afterword_body:docs_start], reference_lines=lines)
        if afterword:
            chapters.append({"number_label": "Afterword", "roman": "Afterword",
                             "title": "Afterword by Richard E. Neustadt and Graham T. Allison",
                             "paragraphs": afterword})
        bibliography_start = next((i for i in range(docs_start + 1, len(lines))
                                   if lines[i].strip().casefold() in {"a short bibliography", "short bibliography"}), len(lines))
        docs = lib.pdf_reflow(lines[docs_start + 1:bibliography_start], reference_lines=lines) if docs_start < len(lines) else []
        if docs:
            chapters.append({"number_label": "Documents", "roman": "Documents",
                             "title": "The Cuban Missile Crisis Documents", "paragraphs": docs})
        index_start = next((i for i in range(bibliography_start + 1, len(lines))
                            if lines[i].strip().casefold() == "index"), len(lines))
        bibliography = lib.pdf_reflow(lines[bibliography_start + 1:index_start], reference_lines=lines) if bibliography_start < len(lines) else []
        if bibliography:
            chapters.append({"number_label": "Bibliography", "roman": "Bibliography",
                             "title": "Short Bibliography", "paragraphs": bibliography})
    return [{"roman": "I", "name": "Crisis and decision", "subtitle": "Crisis and decision", "chapters": chapters}]


class _EpubBlocks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str, str]] = []
        self.current: tuple[str, list[str]] | None = None
        self.depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"h1", "h2", "h3", "h4", "p", "li", "blockquote"} and self.current is None:
            self.current = (tag, [])
            self.depth = 1
        elif self.current is not None:
            self.depth += 1

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current[1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None:
            return
        self.depth -= 1
        if self.depth <= 0:
            block_tag, chunks = self.current
            value = re.sub(r"\s+", " ", "".join(chunks)).strip()
            if value:
                self.blocks.append((block_tag, value))
            self.current = None
            self.depth = 0


def epub_blocks(filename: str) -> tuple[list[tuple[str, str]], str, dict[str, str]]:
    path = ROOT / filename
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with zipfile.ZipFile(path) as archive:
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        opf_path = container.find(".//{*}rootfile").attrib["full-path"]
        opf = ET.fromstring(archive.read(opf_path))
        base = str(PurePosixPath(opf_path).parent)
        manifest = {}
        for item in opf.findall(".//{*}manifest/{*}item"):
            href = item.attrib.get("href", "")
            manifest[item.attrib["id"]] = str(PurePosixPath(base, href))
        spine = [manifest[node.attrib["idref"]] for node in opf.findall(".//{*}spine/{*}itemref")]
        all_blocks = []
        for href in spine:
            parser = _EpubBlocks()
            parser.feed(archive.read(href).decode("utf-8", "replace"))
            all_blocks.extend(parser.blocks)
        metadata = {}
        for node in opf.findall(".//{*}metadata/*"):
            key = node.tag.split("}")[-1]
            if node.text and key in {"title", "creator", "date", "language"}:
                metadata.setdefault(key, []).append(node.text.strip())
    return all_blocks, digest, {k: ", ".join(v) for k, v in metadata.items()}


def epub_part_number(text: str) -> str | None:
    m = re.match(r"^PART\s+(ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|[IVXLC]+|\d+)", text, re.I)
    if m:
        marker = m.group(1)
        number = ordinal_int(marker)
        return lib.roman_numeral(number)
    return None


def build_epub_chapters(slug: str, blocks: list[tuple[str, str]]) -> list[dict]:
    if slug == "black-swan":
        # Its contents are ordinary paragraphs; the actual prologue title is a
        # blockquote and the source uses blockquotes for much of the running text.
        start = next(i for i, (tag, value) in enumerate(blocks)
                     if value.casefold() == "prologue" and tag == "blockquote")
        body = blocks[start:]
        parts = [
            {"roman": "P", "name": "Prologue"},
            {"roman": "I", "name": "Part I: Umberto Eco’s Antilibrary"},
            {"roman": "II", "name": "Part II: We Just Can’t Predict"},
            {"roman": "III", "name": "Part III: Those Gray Swans of Extremistan"},
            {"roman": "IV", "name": "Part IV: The End"},
            {"roman": "E", "name": "Epilogue and postscript"},
        ]
        headings = [{"number_label": "Prologue", "roman": "Prologue", "title": "Prologue",
                     "part_index": 0, "paragraphs": []}]
        chapter = headings[0]
        in_notes = False
        i = 1
        while i < len(body):
            tag, value = body[i]
            upper = value.upper().strip()
            if in_notes:
                if upper in {"BIBLIOGRAPHY", "ACKNOWLEDGMENTS FOR THE FIRST EDITION"}:
                    break
                chapter["paragraphs"].append(value)
                i += 1
                continue
            ch = re.match(r"^CHAPTER (ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|ELEVEN|TWELVE|THIRTEEN|FOURTEEN|FIFTEEN|SIXTEEN|SEVENTEEN|EIGHTEEN|NINETEEN|\d+)\s*$", upper)
            if ch:
                chapter_words = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6,
                                 "SEVEN": 7, "EIGHT": 8, "NINE": 9, "TEN": 10, "ELEVEN": 11,
                                 "TWELVE": 12, "THIRTEEN": 13, "FOURTEEN": 14, "FIFTEEN": 15,
                                 "SIXTEEN": 16, "SEVENTEEN": 17, "EIGHTEEN": 18, "NINETEEN": 19}
                num = int(ch.group(1)) if ch.group(1).isdigit() else chapter_words[ch.group(1)]
                title = body[i + 1][1] if i + 1 < len(body) else f"Chapter {num}"
                part_index = 1 if num <= 9 else 2 if num <= 13 else 3 if num <= 18 else 4
                chapter = {"number_label": f"Chapter {num}", "roman": str(num), "title": title,
                           "part_index": part_index, "paragraphs": []}
                headings.append(chapter)
                i += 2
                continue
            if upper.startswith("EPILOGUE"):
                title = value.split(":", 1)[1].strip().title() if ":" in value else "Epilogue"
                if i + 1 < len(body) and upper == "EPILOGUE":
                    title = body[i + 1][1].title()
                    i += 1
                chapter = {"number_label": "Epilogue", "roman": "E", "title": title,
                           "part_index": 5, "paragraphs": []}
                headings.append(chapter)
                i += 1
                continue
            if upper == "GLOSSARY":
                chapter = {"number_label": "Glossary", "roman": "Glossary", "title": "Glossary",
                           "part_index": 5, "paragraphs": []}
                headings.append(chapter)
                i += 1
                continue
            if upper == "ROBUSTNESS AND FRAGILITY":
                chapter = {"number_label": "Postscript", "roman": "P",
                           "title": "Postscript: On Robustness and Fragility",
                           "part_index": 5, "paragraphs": []}
                headings.append(chapter)
                i += 1
                continue
            if upper == "NOTES":
                chapter = {"number_label": "Notes", "roman": "Notes", "title": "Notes",
                           "part_index": 5, "paragraphs": []}
                headings.append(chapter)
                in_notes = True
                i += 1
                continue
            if upper in {"BIBLIOGRAPHY", "ACKNOWLEDGMENTS FOR THE FIRST EDITION"}:
                break
            if chapter is None:
                raise ValueError("Black Swan EPUB has text outside a recognized chapter")
            # Heading tags remain in the chapter stream so in-book subheads stay readable.
            chapter["paragraphs"].append(value)
            i += 1
        return epub_parts(parts, headings)

    # Antifragile's book/chapter markers are h1; h2/h3 subsection titles stay in prose.
    start = next(i for i, (tag, value) in enumerate(blocks) if tag == "h1" and value.casefold() == "prologue")
    body = blocks[start:]
    parts: list[dict] = [{"roman": "P", "name": "Prologue"}]
    chapters: list[dict] = []
    active_part = 0
    active_chapter: dict | None = None
    i = 0
    book_titles = {}
    while i < len(body):
        tag, value = body[i]
        book = re.fullmatch(r"BOOK\s+([IVXLC]+|\d+)", value, re.I)
        if book:
            marker = book.group(1).upper()
            roman = roman_text(marker)
            title = ""
            if i + 1 < len(body) and body[i + 1][0] == "h1":
                title = body[i + 1][1].strip()
                i += 1
            part = {"roman": roman, "name": f"Book {roman}: {title}".rstrip(": ")}
            parts.append(part)
            active_part = len(parts) - 1
            active_chapter = None
            book_titles[roman] = title
            i += 1
            continue
        chapter_match = re.fullmatch(r"CHAPTER\s+(\d+)", value, re.I)
        if chapter_match:
            number = int(chapter_match.group(1))
            title = ""
            if i + 1 < len(body) and body[i + 1][0] == "h1":
                title = body[i + 1][1].strip()
                i += 1
            active_chapter = {"number_label": f"Chapter {number}", "roman": str(number),
                              "title": title or f"Chapter {number}", "part_index": active_part,
                              "paragraphs": []}
            chapters.append(active_chapter)
            i += 1
            continue
        if value.casefold() == "prologue" and not chapters:
            active_chapter = {"number_label": "Prologue", "roman": "Prologue", "title": "Prologue",
                              "part_index": active_part, "paragraphs": []}
            chapters.append(active_chapter)
            i += 1
            continue
        if value.upper().startswith("EPILOGUE"):
            part = {"roman": "E", "name": "Epilogue and appendices"}
            parts.append(part)
            active_part = len(parts) - 1
            title = value.split(":", 1)[1].strip().title() if ":" in value else "Epilogue"
            if i + 1 < len(body) and body[i + 1][0] == "h1" and value.strip().upper() == "EPILOGUE":
                title = body[i + 1][1].strip()
                i += 1
            active_chapter = {"number_label": "Epilogue", "roman": "E", "title": title,
                              "part_index": active_part, "paragraphs": []}
            chapters.append(active_chapter)
            i += 1
            continue
        if value.casefold() == "glossary" or value.upper().startswith("APPENDIX ") or value.casefold().startswith("additional notes") or value.casefold() in {"bibliography", "acknowledgments"}:
            if not any(p["name"] == "Appendices and back matter" for p in parts):
                parts.append({"roman": "A", "name": "Appendices and back matter"})
            active_part = len(parts) - 1
            kind = "Appendix" if value.upper().startswith("APPENDIX ") else value
            active_chapter = {"number_label": kind, "roman": value, "title": value,
                              "part_index": active_part, "paragraphs": []}
            chapters.append(active_chapter)
            i += 1
            continue
        if active_chapter is None:
            i += 1
            continue
        # Preserve subsection headings as visible text blocks in their parent chapter.
        active_chapter["paragraphs"].append(value)
        i += 1
    # Omit the non-reading tail after bibliography/author information if present.
    return epub_parts(parts, chapters, epub=True)


def epub_parts(parts: list[dict], chapters: list[dict], *, epub: bool = False) -> list[dict]:
    grouped = [{"roman": p["roman"], "name": p["name"], "subtitle": p["name"], "chapters": []} for p in parts]
    for chapter in chapters:
        paragraphs = [re.sub(r"\s+", " ", p).strip() for p in chapter.get("paragraphs", []) if p.strip()]
        if not paragraphs:
            raise ValueError(f"EPUB chapter is empty: {chapter['title']}")
        grouped[chapter["part_index"]]["chapters"].append({
            "number_label": chapter["number_label"], "roman": chapter["roman"],
            "title": chapter["title"], "paragraphs": paragraphs,
        })
    return [p for p in grouped if p["chapters"]]


def import_epub(slug: str, filename: str) -> dict:
    blocks, digest, epub_meta = epub_blocks(filename)
    parts = build_epub_chapters(slug, blocks)
    meta = {**META[slug], "slug": slug, "theme": slug, "source_file": filename,
            "source_sha256": digest, "language": epub_meta.get("language", "en")}
    lib.write_book(slug, meta, parts)
    return json.loads((BOOKS / slug / "meta.json").read_text(encoding="utf-8"))


def write_book_art(meta: dict) -> None:
    slug = meta["slug"]
    book_dir = BOOKS / slug
    accent = meta["accent"]
    art_marks = {
        "zero-to-one": '<path d="M160 340V245h95v95M310 340V155h95v185M460 340V70h95v270"/><path d="m245 225 95-85 83 50L575 50"/><path d="m520 50h55v55"/>',
        "being-nixon": '<path d="M400 110c-112 0-190 86-190 212 0 87 42 162 112 209l78 45 78-45c70-47 112-122 112-209 0-126-78-212-190-212z"/><path d="M298 330q102-84 204 0M330 410q70 45 140 0"/>',
        "bismarck": '<path d="M400 95 465 250 635 270 510 380 545 550 400 465 255 550 290 380 165 270 335 250z"/><path d="M400 205v260M295 330h210"/>',
        "deng-xiaoping": '<path d="M110 520 285 315l85 92 90-140 230 253H110z"/><path d="M175 520q95-95 210-10t235-16"/><circle cx="538" cy="208" r="38"/>',
        "diplomacy": '<circle cx="400" cy="330" r="188"/><path d="M212 330h376M400 142c-72 56-112 118-112 188s40 132 112 188m0-376c72 56 112 118 112 188s-40 132-112 188M240 240h320M240 420h320"/>',
        "kissinger": '<path d="M400 145 560 235v185l-160 92-160-92V235z"/><path d="M400 145v182m0 0 160 93M400 327l-160 93m160-93 98-58M400 327l-98-58"/><circle cx="400" cy="327" r="25"/>',
        "kissinger-the-negotiator": '<path d="M150 235h235q48 0 48 48v82q0 48-48 48H275l-72 62v-62h-53q-48 0-48-48v-82q0-48 48-48z"/><path d="M410 305h175q48 0 48 48v80q0 48-48 48h-35v62l-73-62h-67q-48 0-48-48v-27"/>',
        "nuclear-folly": '<circle cx="400" cy="330" r="212"/><circle cx="400" cy="330" r="130"/><circle cx="400" cy="330" r="48"/><path d="M400 330 560 200M400 118v212M190 330h210"/><path d="m520 560 44-24 44 24v95h-88zM564 536v-42"/>',
        "richard-nixon": '<path d="M220 520V190h360v330M220 280q180-112 360 0M280 350h45m150 0h45M340 445q60 30 120 0"/><path d="M180 520h440"/>',
        "the-man-who-ran-washington": '<path d="M145 290 400 155 655 290zM195 315h410M220 315v200m90-200v200m90-200v200m90-200v200m90-200v200M180 525h440"/><path d="M150 575h500"/>',
        "thirteen-days": '<circle cx="400" cy="330" r="210"/><circle cx="400" cy="330" r="140"/><path d="M190 330h420M400 120v420M255 185l290 290M545 185 255 475"/><path d="m370 250 34-25 30 23-3 115-31 60-31-60z"/>',
        "high-output-management": '<path d="M145 545V400h110v145m25 0V315h110v230m25 0V230h110v315m25 0V145h110v400"/><path d="M160 330 285 275l105-30 105-75 115-70"/><path d="M555 100h55v55"/><circle cx="200" cy="605" r="12"/><circle cx="400" cy="605" r="12"/><circle cx="600" cy="605" r="12"/>',
        "the-brothers-karamazov": '<path d="M190 520V335q0-210 210-210t210 210v185M150 520h500"/><path d="M285 520v-92q0-60 55-60t55 60v92m30-210q45-50 90 0m-290 0q45-50 90 0"/><path d="M400 305v80m-40-40h80"/>',
        "black-swan": '<path d="M170 420q100-160 230-70 80 56 176 0-38 120-164 130-132 11-242-60z"/><path d="M400 335q-30-148 55-225 15 103 83 145-60 47-138 80z"/><circle cx="490" cy="261" r="8" fill="currentColor" stroke="none"/>',
        "antifragile": '<path d="M220 470V255l105-105 75 90 90-70 90 85v215H220z"/><path d="m220 255 180 75 180-75M325 150v160m165-140v150M400 330v140"/><circle cx="400" cy="330" r="235" stroke-dasharray="5 24"/>',
    }
    art = art_marks[slug]
    cover = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1000" role="img" aria-label="Illustrated cover for {escape(meta['title'])}">
<defs><linearGradient id="paper" x2="0" y2="1"><stop stop-color="#252522"/><stop offset="1" stop-color="#101110"/></linearGradient><radialGradient id="glow"><stop stop-color="{accent}" stop-opacity=".20"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient><pattern id="grain" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M0 31.5H32" stroke="{accent}" stroke-opacity=".045"/></pattern></defs>
<rect width="800" height="1000" fill="url(#paper)"/><rect width="800" height="1000" fill="url(#glow)"/><rect width="800" height="1000" fill="url(#grain)"/>
<rect x="32" y="32" width="736" height="936" fill="none" stroke="{accent}" stroke-width="2" opacity=".52"/><path d="M62 172H738M62 832H738" stroke="{accent}" stroke-width="2" opacity=".28"/>
<g fill="none" stroke="{accent}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round" opacity=".92">{art}</g><circle cx="400" cy="330" r="280" fill="none" stroke="{accent}" stroke-opacity=".13" stroke-width="2"/><circle cx="400" cy="330" r="245" fill="none" stroke="{accent}" stroke-opacity=".08" stroke-width="2"/>
<g fill="{accent}" opacity=".74"><circle cx="86" cy="88" r="4"/><circle cx="714" cy="88" r="4"/><circle cx="86" cy="912" r="4"/><circle cx="714" cy="912" r="4"/></g></svg>'''
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / f"{slug}.svg").write_text(cover + "\n", encoding="utf-8")
    design = book_dir / "design"
    art_dir = book_dir / "art"
    design.mkdir(exist_ok=True)
    art_dir.mkdir(exist_ok=True)
    (art_dir / "cover.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500" role="img" aria-label="Cover plate for {escape(slug)}"><image href="../../assets/library/covers/{slug}.svg" x="0" y="-250" width="800" height="1000" preserveAspectRatio="xMidYMid slice"/></svg>\n',
        encoding="utf-8",
    )
    (design / "ART-DIRECTION.md").write_text(
        f"# Art Direction — {meta['title']}\n\n## Identity\n\nA restrained, book-specific line drawing in {accent}, set against a dark archival surface. The emblem carries the book’s subject; the reader remains quiet and legible.\n\n## Reader integration\n\n- The cover lives in `art/cover.svg`; the matching library cover lives in `assets/library/covers/`.\n- Chapter plates use stable IDs from `data/toc.json`.\n- The theme uses the same accent as the cover and keeps long-form reading contrast high.\n",
        encoding="utf-8",
    )
    (design / "chapters.json").write_text(json.dumps({
        "version": 1,
        "cover": {"src": "art/cover.svg", "class": "plate"},
        "default": {"class": "plate"},
        "chapters": {},
    }, indent=2) + "\n", encoding="utf-8")


def write_theme(meta: dict) -> None:
    slug = meta["slug"]
    accent = meta["accent"]
    palettes = {
        "zero-to-one": ("#081714", "#10231f", "#d9eee9", "#88ada4"),
        "being-nixon": ("#17130e", "#241e15", "#f0e8d8", "#c1ae91"),
        "bismarck": ("#14130f", "#211f18", "#eee9d8", "#bdb497"),
        "deng-xiaoping": ("#180f0d", "#281715", "#f2e5df", "#c09b8f"),
        "diplomacy": ("#0b121a", "#151f2c", "#e5edf3", "#9cabb9"),
        "kissinger": ("#17120d", "#251c14", "#f0e5d6", "#c4ae91"),
        "kissinger-the-negotiator": ("#0e1716", "#172522", "#e4f0ec", "#9eb7ae"),
        "nuclear-folly": ("#180e0c", "#281512", "#f5e5df", "#c8a098"),
        "richard-nixon": ("#10151b", "#1a222c", "#e8edf0", "#a5b3bf"),
        "the-man-who-ran-washington": ("#15140f", "#222018", "#eee9da", "#b9b19b"),
        "thirteen-days": ("#190f0d", "#281815", "#f4e6df", "#c6a29a"),
        "high-output-management": ("#111813", "#1d2821", "#e9f0e7", "#a7b6a8"),
        "the-brothers-karamazov": ("#100e18", "#1d1a29", "#f0eafa", "#b5a9c7"),
        "black-swan": ("#0e1019", "#191d2a", "#e9ebf5", "#a4abc5"),
        "antifragile": ("#101710", "#1b261a", "#e9f0e5", "#a9b99f"),
    }
    bg, surface, text, muted = palettes[slug]
    css = f'''/* {meta['title']} — subject-specific reading colors */
:root, html[data-theme="dark"] {{
  --bg: {bg}; --bg-elevated: {surface}; --bg-soft: color-mix(in srgb, {surface} 82%, black);
  --surface: color-mix(in srgb, {surface} 88%, white); --border: color-mix(in srgb, {accent} 20%, transparent);
  --border-strong: color-mix(in srgb, {accent} 38%, transparent); --text: {text};
  --text-muted: {muted}; --text-faint: color-mix(in srgb, {muted} 62%, transparent);
  --accent: {accent}; --accent-soft: color-mix(in srgb, {accent} 14%, transparent);
  --accent-hover: color-mix(in srgb, {accent} 78%, white); --copper: {accent}; --reader-max: 52rem;
}}
html[data-theme="sepia"] {{ --bg: #f3eee3; --bg-elevated: #e9e1d3; --bg-soft: #ded5c4; --surface: #fffdf8; --text: #24201b; --text-muted: #675f55; --accent: {accent}; --border: color-mix(in srgb, {accent} 24%, transparent); }}
html[data-theme="light"] {{ --bg: #faf9f5; --bg-elevated: #ffffff; --bg-soft: #f0eee8; --surface: #ffffff; --text: #1d201e; --text-muted: #626b66; --accent: {accent}; --border: color-mix(in srgb, {accent} 22%, transparent); }}
.cover-grid {{ background-image: linear-gradient(color-mix(in srgb, {accent} 6%, transparent) 1px, transparent 1px), linear-gradient(90deg, color-mix(in srgb, {accent} 6%, transparent) 1px, transparent 1px); background-size: 58px 58px; }}
.cover-glow {{ background: radial-gradient(ellipse at 50% 38%, color-mix(in srgb, {accent} 18%, transparent) 0%, color-mix(in srgb, {accent} 6%, transparent) 42%, transparent 72%); }}
.title-line.accent {{ color: var(--accent); }}
'''
    (BOOKS / slug / "theme.css").write_text(css, encoding="utf-8")


def build_chapter_art(meta: dict) -> int:
    """Create one stable, inlineable chapter plate per imported chapter."""
    slug = meta["slug"]
    book_dir = BOOKS / slug
    toc = json.loads((book_dir / "data" / "toc.json").read_text(encoding="utf-8"))
    motifs = {
        "zero-to-one": ("schoolbook", "compass", "blueprint", "coin"),
        "being-nixon": ("portrait", "mask", "radio", "door"),
        "bismarck": ("crown", "map", "seal", "sword"),
        "deng-xiaoping": ("map", "road", "door", "globe"),
        "diplomacy": ("globe", "map", "scroll", "ship"),
        "kissinger": ("globe", "chess", "phone", "plane"),
        "kissinger-the-negotiator": ("table", "balance", "bridge", "handshake"),
        "nuclear-folly": ("radar", "missile", "clock", "ship"),
        "richard-nixon": ("portrait", "ballot", "door", "archive"),
        "the-man-who-ran-washington": ("capitol", "phone", "ledger", "seal"),
        "thirteen-days": ("clock", "globe", "radio", "ship"),
        "high-output-management": ("workflow", "lever", "team", "calendar", "factory", "chart"),
        "the-brothers-karamazov": ("flame", "cross", "door", "moon"),
        "black-swan": ("bird", "feather", "cloud", "coin"),
        "antifragile": ("branch", "stone", "balance", "wind"),
    }[slug]
    glyphs = {
        "schoolbook": '<path d="M0-52q-42-24-88-14v112q46-10 88 14 42-24 88-14v-112q-46-10-88 14zM0-52v112"/>',
        "compass": '<circle r="78"/><path d="M0-64 18-10 66 0 18 11 0 64-18 11-66 0-18-10z"/>',
        "blueprint": '<path d="M-72-58h144v116H-72zM-36-58v116m72-116v116M-72 0H72M-55 42 45-42"/>',
        "coin": '<circle r="72"/><circle r="52"/><path d="M-24-24h48v48h-48zM-38 0h76"/>',
        "portrait": '<path d="M0-68c-38 0-62 28-62 68 0 36 21 66 62 88 41-22 62-52 62-88 0-40-24-68-62-68z"/><path d="M-31-7h17m45 0h-17M-22 27q22 17 44 0"/>',
        "mask": '<path d="M-70-50q70-30 140 0v58q-20 52-70 62-50-10-70-62z"/><path d="M-42-8q15-16 30 0m24 0q15-16 30 0M-24 31q24 14 48 0"/>',
        "radio": '<path d="M-72-40h144v96H-72zM-52-64l104 24"/><circle cx="-30" cy="8" r="19"/><path d="M5-9h46M5 11h46M5 31h33"/>',
        "door": '<path d="M-55 68V-64h110V68M-22 68V-28h62V68M27 21h3"/>',
        "crown": '<path d="M-72 44h144l-12 28h-120zM-72 44l14-78 44 38 28-70 29 70 44-38 13 78"/>',
        "map": '<path d="m-72-54 48-16 48 16 48-16v124L24 70l-48-16-48 16zM-24-70v124m48-108V70"/>',
        "seal": '<circle r="65"/><path d="M-22-28h44v56h-44zM-42 0h84"/><path d="M-24 65l-12 44 36-18 36 18-12-44"/>',
        "sword": '<path d="m-14 54 56-56 22-68-68 22-56 56zM-44 20l24 24m-40-2 18 18"/>',
        "road": '<path d="M-54 70q26-52 0-140M54 70q-26-52 0-140M0 58V31m0-30v-27m0-30v-24"/>',
        "globe": '<circle r="70"/><path d="M-70 0h140M0-70v140M-52-48q52 48 0 96m104-96q-52 48 0 96M-60-32h120m-120 64h120"/>',
        "scroll": '<path d="M-55-58h98a22 22 0 0 1 0 44h-88a22 22 0 0 0 0 44h90a22 22 0 0 1 0 44h-98"/><path d="M-48-36h66m-66 40h47m-47 40h68"/>',
        "ship": '<path d="M-68 30h136l-22 34h-92zM0 30V-62l-48 50h96zM0-55 48-6"/><path d="M-78 75q26-16 52 0t52 0 52 0"/>',
        "chess": '<path d="M-44 60h88l-14-20v-18h-60v18zM-28-15h56v37h-56zM-38-15v-25h76v25zM-26-40v-18h52v18zM-16-58v-17h32v17"/>',
        "phone": '<path d="M-34-68q-25 0-22 24 10 76 101 116 22 10 33-9l15-25-45-30-20 20q-30-17-43-43l19-18-29-35z"/>',
        "plane": '<path d="M-74 4 72-30 24 8l20 44-18 6-34-35-38 25-10-2 15-39-33 6z"/>',
        "table": '<path d="M-68-28h136v24H-68zM-50-4v67m100-67v67M-78 63h156"/><circle cx="-33" cy="-42" r="11"/><circle cx="0" cy="-42" r="11"/><circle cx="33" cy="-42" r="11"/>',
        "balance": '<path d="M0-62v112m-50-80h100M0-62l-20-22h40zM-48-30l-26 38h52zM48-30 22 8h52zM-60 55h120"/>',
        "bridge": '<path d="M-72 38h144M-60 38v-62m120 62v-62M-60-24q60-75 120 0M-38 38v-42m38 42v-55m38 55v-42"/>',
        "handshake": '<path d="m-68-15 36-34 28 18 28-18 44 38-29 41-33-24-32 24zM-32-49l-20 41m56-23 35 31m-61-21 30 27"/>',
        "radar": '<circle r="72"/><circle r="48"/><circle r="22"/><path d="M0 0 48-48M0-70v140M-70 0h140"/>',
        "missile": '<path d="M0-75q38 31 38 86L0 50-38 11q0-55 38-86zM-30 28l-24 39 46-17m38-22 24 39-46-17M0-42v40"/>',
        "clock": '<circle r="68"/><path d="M0-48v50l38 23M0-74v12M74 0H62"/>',
        "archive": '<path d="M-68-53h136v106H-68zM-78-68h156v15H-78zM-38-26h76M-38-5h76M-38 16h50"/>',
        "ballot": '<path d="M-58-68h116v136H-58zM-34-35h68M-34-8h68M-34 19h28"/><path d="m-8 40 13 13 30-35"/>',
        "ledger": '<path d="M-62-70h124v140H-62zM-38-70v140"/><path d="M-24-42h68M-24-14h68M-24 14h68M-24 42h48"/><circle cx="-50" cy="-42" r="3"/><circle cx="-50" cy="-14" r="3"/><circle cx="-50" cy="14" r="3"/><circle cx="-50" cy="42" r="3"/>',
        "capitol": '<path d="M-68-12 0-62 68-12zM-58-5h116M-45-5v62m30-62v62m30-62v62m30-62v62M-68 58h136M-78 72h156"/><circle cy="-38" r="12"/>',
        "flame": '<path d="M0-72c-8 28-40 42-40 78 0 31 17 50 40 50s40-19 40-50C40-22 22-40 12-52 9-29 2-20-8-15c7-20 7-38 8-57z"/>',
        "cross": '<path d="M-18-68h36v47h47v36H18v53h-36v-53h-47v-36h47z"/>',
        "moon": '<path d="M28-70C-12-52-30-13-21 24-11 61 22 78 60 64 40 88-5 91-36 69-78 38-84-17-52-54-31-77 0-84 28-70z"/>',
        "bird": '<path d="M-74 26q49-91 111-36 31 27 60-1-9 66-83 75-50 6-88-38zM16-18Q8-74 45-91q4 43 42 56-30 30-71 17z"/>',
        "feather": '<path d="M-55 62Q-40-60 57-74q-1 101-98 136M-55 62l67-78m-34 39 2-30m17 14 4-33m20 9 8-31"/>',
        "cloud": '<path d="M-66 30h122q31 0 31-29 0-28-30-28-9-39-48-39-35 0-48 33-34-9-45 19-13 34 18 44z"/><path d="M-40 52v16m40-16v16m40-16v16"/>',
        "branch": '<path d="M0 70V-70m0 48-47-42m47 64 54-47m-54 82-52-31m52-9 48 35"/><circle cx="-47" cy="-64" r="12"/><circle cx="54" cy="-47" r="12"/><circle cx="-52" cy="22" r="12"/><circle cx="48" cy="35" r="12"/>',
        "stone": '<path d="m-54 47-11-58 35-48 61-3 39 48-10 61-47 31zM-30-59l20 46 60-1m-115 53 43-53 60 1 36 60"/>',
        "wind": '<path d="M-74-35h92q28 0 28-24 0-21-20-21-17 0-20 15M-74 0H65q24 0 24 24T66 48q-16 0-20-16M-74 35h85q21 0 21 20t-19 20q-14 0-17-14"/>',
        "workflow": '<rect x="-68" y="-52" width="46" height="40" rx="5"/><rect x="22" y="-52" width="46" height="40" rx="5"/><rect x="-23" y="30" width="46" height="40" rx="5"/><path d="M-22-32h44m23 0v22q0 20-22 20h-23v20m0-30v10"/>',
        "lever": '<path d="M-74-36 68-4M-16 68 0 20 18 68zM-66-54l-12 36 34 8 12-36zM52-24l-12 36 34 8 12-36z"/><circle cx="0" cy="20" r="8"/>',
        "team": '<circle cx="0" cy="-42" r="22"/><circle cx="-52" cy="-25" r="17"/><circle cx="52" cy="-25" r="17"/><path d="M-38 66q0-55 38-55t38 55M-78 62q0-42 26-50m104 0q26 8 26 50"/>',
        "calendar": '<rect x="-62" y="-56" width="124" height="124" rx="6"/><path d="M-62-20h124M-34-70v28m68-28v28M-34 2h18m32 0h18M-34 28h18m32 0h18M-34 52h18"/>',
        "factory": '<path d="M-70 66v-66l43 24v-36L18 12v-64h30v82l22-14v50zM31-52v-22h30v22M-48 40h15m18 0h15m18 0h15m18 0h15"/><circle cx="45" cy="-36" r="5"/>',
        "chart": '<path d="M-68 62v-124M-68 62h138M-48 36V4h24v32m12 0v-58h24v58m12 0v-92h24v92"/><path d="m-48-10 32-20 30 8 38-40m-18 0h18v18"/>',
    }
    symbols = []
    manifest = {"version": 1, "cover": {"src": "art/cover.svg", "class": "plate"},
                "default": {"class": "plate"}, "chapters": {}}
    count = 0
    for pi, part in enumerate(toc["parts"], 1):
        for ci, ch in enumerate(part["chapters"], 1):
            count += 1
            cid = f"p{pi}c{ci}"
            motif = motifs[(count - 1) % len(motifs)]
            sid = f"chapter-{cid}"
            glyph = glyphs[motif]
            symbols.append(f'<symbol id="{sid}" viewBox="0 0 400 240"><rect x="12" y="12" width="376" height="216" rx="5" fill="var(--bg-elevated)" stroke="var(--border-strong)"/><path d="M32 52H368M32 198H368" stroke="var(--border)"/><text x="34" y="41" fill="var(--text-muted)" font-size="11" letter-spacing="2">{escape(part["roman"])}</text><g transform="translate(200 126)" fill="none" stroke="var(--accent-hover,var(--accent))" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">{glyph}</g><path d="M34 216h42m248 0h42" stroke="var(--accent)" stroke-width="2"/></symbol>')
            manifest["chapters"][cid] = {"src": "art/chapter-plates.svg", "symbol": sid, "class": "plate", "motif": motif, "caption": ch["title"]}
    (book_dir / "design" / "chapters.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (book_dir / "art" / "chapter-plates.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg">\n<defs>\n' + "\n".join(symbols) + "\n</defs>\n</svg>\n", encoding="utf-8")
    return count


def update_catalog(new_meta: list[dict]) -> None:
    path = ROOT / "catalog.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    books = catalog["books"]
    by_slug = {book["slug"]: book for book in books}
    for meta in new_meta:
        by_slug[meta["slug"]] = meta
    old_order = [book["slug"] for book in books]
    added_order = [meta["slug"] for meta in new_meta]
    result = [by_slug[slug] for slug in old_order]
    result.extend(by_slug[slug] for slug in added_order if slug not in old_order)
    catalog["books"] = result
    path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    source_files = [*PDFS.values(), *EPUBS.values()]
    discovered = {path.name for path in ROOT.iterdir()
                  if path.is_file() and path.suffix.casefold() in {".pdf", ".epub"}}
    expected = set(source_files) | {"Brothers karamazov_1.pdf"}
    if discovered != expected:
        missing = sorted(expected - discovered)
        unregistered = sorted(discovered - expected)
        raise SystemExit(f"Root source census mismatch; missing={missing}, unregistered={unregistered}")
    absent = [name for name in source_files if not (ROOT / name).is_file()]
    if absent:
        raise SystemExit("Missing expected source files: " + ", ".join(absent))
    # The duplicate Karamazov PDF is intentionally a single literary work.
    karamazov_files = [ROOT / "Brothers karamazov.pdf", ROOT / "Brothers karamazov_1.pdf"]
    if not all(path.is_file() for path in karamazov_files):
        raise SystemExit("Both Karamazov source copies must be present for the duplicate audit")
    hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in karamazov_files]
    if hashes[0] != hashes[1]:
        raise SystemExit("The two Karamazov PDFs differ; review before importing both editions")
    print(f"Source inventory: {len(source_files) + 1} files; duplicate PDF confirmed byte-identical")
    imported = []
    for slug, filename in PDFS.items():
        print(f"Importing {slug}…")
        imported.append(import_pdf(slug, filename))
    for slug, filename in EPUBS.items():
        print(f"Importing {slug}…")
        imported.append(import_epub(slug, filename))

    # Attach provenance, subject index, covers, reader themes, and chapter art.
    subjects = {
        "zero-to-one": ["economics"], "being-nixon": ["biographies", "history"],
        "bismarck": ["biographies", "history"], "deng-xiaoping": ["biographies", "history"],
        "diplomacy": ["history", "other"], "kissinger": ["biographies", "history"],
        "kissinger-the-negotiator": ["history", "other"],
        "nuclear-folly": ["history"], "richard-nixon": ["biographies", "history"],
        "the-man-who-ran-washington": ["biographies", "history"],
        "thirteen-days": ["biographies", "history"], "high-output-management": ["economics"],
        "the-brothers-karamazov": ["novels"],
        "black-swan": ["philosophy", "economics"], "antifragile": ["philosophy", "economics"],
    }
    for meta in imported:
        meta["subjects"] = subjects[meta["slug"]]
        (BOOKS / meta["slug"] / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_book_art(meta)
        write_theme(meta)
        count = build_chapter_art(meta)
        (BOOKS / meta["slug"] / "index.html").write_text(page_builder.book_html(meta), encoding="utf-8")
        print(f"  ✓ {meta['slug']}: {count} chapter plates and book-specific cover/theme")
    update_catalog(imported)

    # Reader pages are generated by the existing non-destructive site builder.
    subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_book_pages.py")], check=True, cwd=ROOT)
    print(f"Imported {len(imported)} distinct books into catalog.json")


if __name__ == "__main__":
    main()
