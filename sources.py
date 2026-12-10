"""Where the clips in the library come from: one table, a folder's merged view, or a collection.

Also: collections and projects (stored on this computer), relinking moved footage, run estimates,
and a check that a table is not being written by another task.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import sift as engine

QUICK = "sift-quick.csv"
REQUESTS_PER_CLIP = {"lite": 1, "standard": 2, "deep": 4}
SECONDS_PER_CLIP = {"lite": 6, "standard": 12, "deep": 25}


# ---------------------------------------------------------------- tables of a folder
def folder_tables(folder: Path) -> list[Path]:
    """Result tables of a footage folder, newest first: the ones in the central place and any older ones kept inside
    the footage folder. Given a central table subfolder, it also finds the footage folder's own tables."""
    folder = Path(folder)
    places = [folder]
    owner = engine.folder_of_tables(folder)
    if owner is not None:
        places.append(owner)
    elif folder.is_dir():
        own = engine.table_dir(folder)
        places.append(own)
        # tables of a folder with the same name that is no longer where it was (drive letter changed, folder moved):
        # shown here so the clips can be relinked
        root = engine.tables_root()
        if root.is_dir():
            prefix = own.name.rsplit("-", 1)[0]
            for sub in root.iterdir():
                if sub != own and sub.is_dir() and sub.name.rsplit("-", 1)[0] == prefix:
                    gone = engine.folder_of_tables(sub)
                    if gone is not None and not gone.exists():
                        places.append(sub)
    found = {}
    for place in places:
        if place.is_dir():
            for p in place.glob("sift-*.csv"):
                if not p.name.startswith("._"):
                    found[str(p.resolve())] = p
    return sorted(found.values(), key=lambda p: p.stat().st_mtime, reverse=True)


def quick_path(folder: Path, create: bool = False) -> Path:
    legacy = Path(folder) / QUICK
    return legacy if legacy.is_file() else engine.table_dir(folder, create) / QUICK


def merged_items(quick_csv: Path) -> list[tuple[dict, Path]]:
    """Every video of the folder, each merged with what the other tables of that folder know about it.

    Returns (row, table) pairs; table is where the clip's preview pictures live."""
    _, base = engine.read_catalog(quick_csv)
    known: dict[str, tuple[dict, Path]] = {}
    for table in folder_tables(quick_csv.parent):
        if table.name == QUICK:
            continue
        try:
            for row in engine.read_catalog(table)[1]:
                merged, _ = known.get(row["file_path"], ({}, table))
                merged.update({k: v for k, v in row.items() if v})
                thumb_table = table if engine.thumb_path(table, row["file_path"]).is_file() else known.get(row["file_path"], ({}, None))[1]
                known[row["file_path"]] = (merged, thumb_table or table)
        except Exception:
            continue
    items = []
    for row in base:
        extra, table = known.get(row["file_path"], ({}, None))
        merged = {**row, **extra}
        own = engine.thumb_path(quick_csv, row["file_path"]).is_file()
        items.append((merged, quick_csv if own or table is None else table))
    return items


def table_busy(path: Path) -> bool:
    """True when a sifting run (in the app or an agent) is writing this table right now."""
    try:
        with path.open("rb+") as stream:
            engine.lock_catalog(stream)
        return False
    except OSError:
        return True


# ---------------------------------------------------------------- collections (local)
def _store(name: str) -> Path:
    return engine.USER_HOME / name


def _load(name: str) -> list:
    try:
        return json.loads(_store(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(name: str, data: list):
    target = _store(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(target)


def collections() -> list:
    return _load("collections.json")


def collection_save(cid: str | None, name: str | None, add: list[str] = (), remove: list[str] = ()) -> dict:
    data = collections()
    item = next((c for c in data if c["id"] == cid), None) if cid else None
    if item is None:
        if not (name or "").strip():
            raise ValueError("name_missing")
        item = next((c for c in data if c["name"] == name.strip()), None)
    if item is None:
        item = {"id": uuid.uuid4().hex[:10], "name": name.strip(), "items": [], "created": time.time()}
        data.append(item)
    if name and name.strip():
        item["name"] = name.strip()
    for path in add:
        if path not in item["items"]:
            item["items"].append(path)
    if remove:
        drop = set(remove)
        item["items"] = [p for p in item["items"] if p not in drop]
    item["updated"] = time.time()
    _save("collections.json", data)
    return item


def collection_delete(cid: str):
    _save("collections.json", [c for c in collections() if c["id"] != cid])


def tables_for(path: Path, cache: dict) -> list[Path]:
    """Result tables that may describe this clip: in its folder or up to three folders above."""
    found = []
    folder = path.parent
    for _ in range(4):
        if folder not in cache:
            cache[folder] = folder_tables(folder)
        found += cache[folder]
        if folder.parent == folder:
            break
        folder = folder.parent
    return found


def collection_items(cid: str) -> tuple[dict, list[tuple[dict, Path]]]:
    item = next((c for c in collections() if c["id"] == cid), None)
    if item is None:
        raise ValueError("collection_missing")
    cache, rows_cache, items = {}, {}, []
    for file_path in item["items"]:
        merged, thumb_table = {"file_path": file_path, "file_name": Path(file_path).name,
                               "source_folder": engine.source_folder(file_path)}, None
        for table in tables_for(Path(file_path), cache):
            if table not in rows_cache:
                try:
                    rows_cache[table] = {r["file_path"]: r for r in engine.read_catalog(table)[1]}
                except Exception:
                    rows_cache[table] = {}
            row = rows_cache[table].get(file_path)
            if row:
                merged.update({k: v for k, v in row.items() if v and k not in merged})
                if thumb_table is None and engine.thumb_path(table, file_path).is_file():
                    thumb_table = table
        items.append((merged, thumb_table or collection_dir() / f"{cid}.csv"))
    return item, items


def collection_dir() -> Path:
    target = engine.USER_HOME / "collections"
    target.mkdir(parents=True, exist_ok=True)
    return target


def collection_csv(cid: str) -> Path:
    """Write the collection as a normal table so it can be exported to editors like any other."""
    item, items = collection_items(cid)
    columns = ["file_path"]
    for row, _ in items:
        for key in row:
            if key not in columns:
                columns.append(key)
    target = collection_dir() / f"{cid}.csv"
    engine.write_catalog(target, columns, [row for row, _ in items])
    return target


# ---------------------------------------------------------------- projects (several folders)
def projects() -> list:
    return _load("projects.json")


def project_save(pid: str | None, name: str, folders: list[str]) -> dict:
    data = projects()
    item = next((p for p in data if p["id"] == pid), None) if pid else None
    if item is None:
        item = {"id": uuid.uuid4().hex[:10], "created": time.time()}
        data.append(item)
    item.update(name=name.strip() or "项目", folders=[f for f in dict.fromkeys(folders) if f], updated=time.time())
    _save("projects.json", data)
    return item


def project_delete(pid: str):
    _save("projects.json", [p for p in projects() if p["id"] != pid])


# ---------------------------------------------------------------- relink moved footage
def _relink_one(table: Path, folder: Path, by_name: dict, moves: dict | None = None) -> tuple[int, int]:
    columns, rows = engine.read_catalog(table)
    missing = [r for r in rows if not Path(r["file_path"]).is_file()]
    fixed = 0
    for row in missing:
        candidates = []
        rel = row.get("rel_path")
        if rel and (folder / rel).is_file():
            candidates.append(folder / rel)
        candidates += by_name.get(Path(row["file_path"]).name.casefold(), [])
        for candidate in candidates:
            fp = row.get("fingerprint")
            try:
                if fp and engine.fingerprint(candidate) != fp:
                    continue
            except OSError:
                continue
            old_cover = engine.thumb_path(table, row["file_path"])
            new_cover = engine.thumb_path(table, str(candidate))
            for i in (1, 0, 2):  # previews are named after the path: carry them over
                source, target = engine.frame_path(old_cover, i), engine.frame_path(new_cover, i)
                if source.is_file() and not target.exists():
                    try:
                        source.replace(target)
                    except OSError:
                        pass
            if moves is not None:
                moves[row["file_path"]] = str(candidate)
            row["file_path"] = str(candidate)
            if "source_folder" in row:
                row["source_folder"] = engine.source_folder(str(candidate))
            fixed += 1
            break
    if fixed:
        engine.write_catalog(table, columns, rows)
    return len(missing), fixed


def _relink_collections(moves: dict) -> int:
    """Collections keep file paths: point them at the clips' new places too."""
    if not moves:
        return 0
    data = collections()
    changed = 0
    for item in data:
        new_items = []
        for path in item.get("items", []):
            if path in moves:
                changed += 1
            new_items.append(moves.get(path, path))
        item["items"] = list(dict.fromkeys(new_items))
    if changed:
        _save("collections.json", data)
    return changed


def _old_roots(table: Path) -> set[Path]:
    """Footage folders this table's missing clips used to live in (from their relative paths)."""
    roots = set()
    owner = engine.folder_of_tables(table.parent)
    if owner is not None and not owner.exists():
        roots.add(owner)
    try:
        rows = engine.read_catalog(table)[1]
    except Exception:
        return roots
    for row in rows:
        file_path, rel = Path(row["file_path"]), row.get("rel_path")
        if rel and not file_path.is_file():
            parts = Path(rel).parts
            if len(file_path.parts) > len(parts) and file_path.parts[-len(parts):] == parts:
                roots.add(Path(*file_path.parts[:-len(parts)]))
    return roots


def relink(table: Path, folder: Path) -> dict:
    """Point rows whose file is gone at the same clip under `folder` (matched by relative path or name, checked by
    fingerprint). Every other Sift table of the old folder is fixed too, with its preview pictures, and the old
    folder's subfolder in the central table place is handed over to the new folder."""
    if table_busy(table):
        raise ValueError("busy_csv")
    by_name: dict[str, list[Path]] = {}
    for video in engine.scan_videos(folder, lambda exc: None):
        by_name.setdefault(video.name.casefold(), []).append(video)
    roots = _old_roots(table)
    moves: dict[str, str] = {}
    missing, fixed = _relink_one(table, folder, by_name, moves)
    siblings = {str(p.resolve()): p for p in folder_tables(table.parent)}
    for root in roots:
        siblings.update({str(p.resolve()): p for p in folder_tables(engine.table_dir(root))})
    others = 0
    for sibling in siblings.values():
        if sibling.resolve() != table.resolve() and not table_busy(sibling):
            try:
                others += _relink_one(sibling, folder, by_name, moves)[1]
            except Exception:
                continue
    result = {"missing": missing, "fixed": fixed, "other_tables_fixed": others,
              "collections_fixed": _relink_collections(moves)}
    try:
        import ask
        result["index_moved"] = ask.rename_in_indexes(moves)
    except Exception:
        pass
    new_dir = engine.table_dir(folder)
    for root in roots:
        old_dir = engine.table_dir(root)
        if root.exists() or not old_dir.is_dir() or new_dir.exists():
            continue
        try:
            old_dir.rename(new_dir)
            (new_dir / engine.SOURCE_NOTE).unlink(missing_ok=True)
            engine.table_dir(folder, create=True)  # writes the note for the new place
            if table.parent.resolve() == old_dir.resolve():
                result["table"] = str(new_dir / table.name)
        except OSError:
            pass
    return result


# ---------------------------------------------------------------- estimates
def estimate(folder: Path, table: Path | None, depth: str) -> dict:
    videos = list(engine.scan_videos(folder, lambda exc: None)) if folder.is_dir() else []
    done = set()
    if table and table.is_file():
        try:
            done = {engine.path_key(Path(r["file_path"])) for r in engine.read_catalog(table)[1]}
        except Exception:
            done = set()
    new = sum(1 for v in videos if engine.path_key(v) not in done)
    per = REQUESTS_PER_CLIP.get(depth, 2)
    return {"videos": len(videos), "done": len(videos) - new, "new": new, "requests": new * per,
            "minutes": round(new * SECONDS_PER_CLIP.get(depth, 12) / 2 / 60, 1)}


# ---------------------------------------------------------------- subtitles
def export_subtitles(picked: list, folder: Path | None) -> dict:
    """picked: [(video path, table)]. Writes <video name>.srt beside each video (folder None) or into folder.
    Clips without timed subtitles are counted: transcribing them again (speech on) creates the timing."""
    written, missing, names = 0, 0, {}
    for video, table in picked:
        video = Path(video)
        source = engine.subs_path(Path(table), str(video)) if table else None
        if source is None or not source.is_file():
            missing += 1
            continue
        target_dir = video.parent if folder is None else folder
        stem = video.stem
        if folder is not None:  # two clips with the same name from different folders
            names[stem] = names.get(stem, 0) + 1
            if names[stem] > 1:
                stem = f"{stem}-{names[stem]}"
        try:
            (target_dir / f"{stem}.srt").write_text(source.read_text(encoding="utf-8"), encoding="utf-8-sig")
            written += 1
        except OSError:
            missing += 1
    return {"exported": written, "missing": missing}
