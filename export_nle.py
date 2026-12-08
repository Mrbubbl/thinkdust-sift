"""Turn a Sift table into files an editing app can import.

- resolve:  CSV for DaVinci Resolve (File > Import Metadata To > Media Pool, match by file name).
            Labels become Keywords, flags and time ranges go into Comments.
- premiere: Final Cut Pro 7 XML (xmeml) bin for Premiere Pro and Resolve. Every clip carries its
            labels in the description and its time ranges as clip markers.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

import sift as engine


def _profile_and_lang(rows):
    pid = next((r.get("profile") for r in rows if r.get("profile")), None)
    profile = engine.load_profiles().get(pid)
    lang = engine.detect_label_lang(profile, rows) if profile else "zh"
    return profile, lang


def clip_labels(profile, row, lang) -> list[str]:
    labels = []
    if profile:
        for q in profile["questions"]:
            value = row.get(q["id"], "")
            if not value:
                continue
            if q["type"] == "choice":
                option = engine.label_lookup(profile)[q["id"]].get(value)
                if option not in ("none", "other"):
                    labels.append(value)
            elif q["type"] == "yes_no" and value == "TRUE" and (q["flag"] or q["role"] == "junk"):
                labels.append(engine.text(q["label"], lang))
    for extra in ("orientation", "color", "camera", "card"):
        if row.get(extra):
            labels.append(row[extra])
    if row.get("best_take") == "TRUE":
        labels.append("最佳一条" if lang == "zh" else "Best take")
    if row.get("rating"):
        labels.append(("人工评分 " if lang == "zh" else "Rating ") + row["rating"])
    return list(dict.fromkeys(x for x in labels if x))


def clip_markers(profile, row, lang) -> list[tuple[str, float, float]]:
    markers = []
    zh = lang == "zh"
    for name, column in (("可用" if zh else "Usable", "usable_ranges"), ("精华" if zh else "Highlight", "highlight_ranges")):
        markers += [(name, s, e) for s, e in engine.parse_times(row.get(column, ""))]
    if profile:
        for q in profile["questions"]:
            for s, e in engine.parse_times(row.get(f"{q['id']}_times", "")):
                if q["role"] != "junk":
                    markers.append((engine.text(q["label"], lang), s, e))
    return markers


def summary(profile, row, lang) -> str:
    parts = []
    if profile:
        for q in profile["questions"]:
            value = row.get(q["id"], "")
            if value:
                parts.append(f"{engine.text(q['label'], lang)}: {value}")
    return "; ".join(parts)


def write_resolve(rows, target: Path) -> int:
    profile, lang = _profile_and_lang(rows)
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["File Name", "Clip Directory", "Keywords", "Comments", "Description", "Take"])
        for row in rows:
            path = Path(row["file_path"])
            comments = [row.get("flags", "")] + [f"{name} {engine.clock(s)}-{engine.clock(e)}" for name, s, e in clip_markers(profile, row, lang)]
            if row.get("notes"):
                comments.append(row["notes"])
            writer.writerow([path.name, str(path.parent), ", ".join(clip_labels(profile, row, lang)),
                             " | ".join(c for c in comments if c), summary(profile, row, lang), row.get("take_group", "")])
    return len(rows)


def _pathurl(path: str) -> str:
    posix = path.replace("\\", "/")
    if len(posix) > 1 and posix[1] == ":":
        posix = "/" + posix
    return "file://localhost" + quote(posix, safe="/")


def write_premiere(rows, target: Path) -> int:
    profile, lang = _profile_and_lang(rows)
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE xmeml>', '<xmeml version="5">', '<bin>',
           f'<name>Sift {escape(engine.text(profile["name"], lang) if profile else "")}</name>', '<children>']
    for index, row in enumerate(rows, 1):
        try:
            fps = float(row.get("fps") or 25)
        except ValueError:
            fps = 25.0
        base = round(fps)
        ntsc = "TRUE" if abs(fps - base) > 0.01 else "FALSE"
        frames = int(float(row.get("duration_sec") or 0) * fps)
        width, _, height = (row.get("resolution") or "1920x1080").partition("x")
        name = escape(Path(row["file_path"]).name)
        labels = escape(", ".join(clip_labels(profile, row, lang)))
        out += [f'<clip id="clip-{index}">', f'<name>{name}</name>', f'<duration>{frames}</duration>',
                f'<rate><timebase>{base}</timebase><ntsc>{ntsc}</ntsc></rate>',
                f'<file id="file-{index}"><name>{name}</name><pathurl>{escape(_pathurl(row["file_path"]))}</pathurl>',
                f'<rate><timebase>{base}</timebase><ntsc>{ntsc}</ntsc></rate><duration>{frames}</duration>',
                f'<media><video><samplecharacteristics><width>{escape(width)}</width><height>{escape(height)}</height>'
                f'</samplecharacteristics></video></media></file>']
        for label, s, e in clip_markers(profile, row, lang):
            out.append(f'<marker><name>{escape(label)}</name><comment>{escape(label)}</comment>'
                       f'<in>{int(s * fps)}</in><out>{int(e * fps)}</out></marker>')
        good = "TRUE" if row.get("best_take") == "TRUE" else "FALSE"
        out += ['<logginginfo>', f'<description>{labels}</description>',
                f'<scene>{escape(row.get("card", ""))}</scene>', f'<shottake>{escape(row.get("take_group", ""))}</shottake>',
                f'<lognote>{escape(summary(profile, row, lang))}</lognote>', f'<good>{good}</good>', '</logginginfo>',
                f'<comments><mastercomment1>{escape(row.get("flags", ""))}</mastercomment1>'
                f'<mastercomment2>{escape(row.get("notes", ""))}</mastercomment2></comments>', '</clip>']
    out += ['</children>', '</bin>', '</xmeml>']
    target.write_text("\n".join(out), encoding="utf-8")
    return len(rows)


FORMATS = {"resolve": (write_resolve, ".resolve.csv"), "premiere": (write_premiere, ".xml")}


def export(csv_path: Path, fmt: str, target: Path | None = None, rows=None) -> Path:
    if rows is None:
        _, rows = engine.read_catalog(csv_path)
    writer, suffix = FORMATS[fmt]
    target = target or csv_path.with_name(csv_path.stem + suffix)
    writer(rows, target)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export a Sift table for DaVinci Resolve or Premiere Pro")
    parser.add_argument("csv", type=Path)
    parser.add_argument("--format", choices=FORMATS, default="resolve")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    print(export(args.csv, args.format, args.output))


if __name__ == "__main__":
    sys.exit(main())
