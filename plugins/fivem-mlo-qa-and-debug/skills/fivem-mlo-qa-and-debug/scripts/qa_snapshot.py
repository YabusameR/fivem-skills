"""動いた時点のソースと書き出し物を保存し、次の変更と見比べる。標準ライブラリだけで動く（Python 3.9以降）。

    python qa_snapshot.py save <プロジェクト> <リソース> --note "2部屋で往復OK"
    python qa_snapshot.py list <プロジェクト>
    python qa_snapshot.py diff <プロジェクト> <リソース> [--from 番号]
    python qa_snapshot.py restore <プロジェクト> <番号> <空の書き出し先>

保存先は <プロジェクト>/snapshots/。restore は新しいフォルダに取り出すだけで、今のファイルは上書きしない。
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

SKIP_DIRS = {"snapshots", ".git", "__pycache__", ".sollumz_texture_cache"}
SKIP_FILES = re.compile(r"(\.blend\d+|\.blend@|\.tmp)$", re.I)
KIND = {".blend": "ソース", ".ydr": "モデル", ".ydd": "モデル", ".yft": "モデル", ".ytd": "テクスチャ", ".ybn": "当たり判定",
        ".ytyp": "部屋・Portalの定義", ".ymap": "配置", ".ymf": "配置", ".lua": "リソース設定"}


def files(root):
    found = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_file() and not SKIP_DIRS & set(rel.parts[:-1]) and not SKIP_FILES.search(p.name):
            found[rel.as_posix()] = p
    return found


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def collect(project, resource):
    items = {f"project/{k}": p for k, p in files(project).items() if resource not in p.parents}
    items.update({f"resource/{k}": p for k, p in files(resource).items()})
    return items


def snapshots(project):
    out = []
    for p in sorted((project / "snapshots").glob("[0-9][0-9][0-9][0-9]_*/snapshot.json")):
        out.append((int(p.parent.name[:4]), p.parent, json.loads(p.read_text(encoding="utf-8"))))
    return out


def save(project, resource, note):
    items = collect(project, resource)
    if not any(k.startswith("resource/") for k in items):
        sys.exit(f"エラー: リソースにファイルがない: {resource}")
    done = snapshots(project)
    number = done[-1][0] + 1 if done else 1
    label = re.sub(r"[^\w\-]+", "-", note).strip("-")[:40] or "snapshot"
    dst = project / "snapshots" / f"{number:04d}_{label}"
    part = dst.with_name(f"_part_{number:04d}")  # 途中で止まった物を、完成品と間違えないため
    if part.exists():
        shutil.rmtree(part)
    hashes = {}
    for key, p in items.items():
        to = part / key
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, to)
        hashes[key] = digest(to)
    meta = {"note": note, "time": time.strftime("%Y-%m-%d %H:%M"), "files": hashes}
    (part / "snapshot.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    part.rename(dst)
    size = sum(p.stat().st_size for p in items.values()) / 2**20
    print(f"保存した: {number:04d} {note}（{len(items)}ファイル、{size:.1f}MiB）")
    if not any(k.endswith(".blend") for k in items):
        print("注意: .blend が入っていない。ソースがプロジェクトの外にあるなら、別に保存する")


def diff(project, resource, number=None):
    done = snapshots(project)
    if not done:
        sys.exit("エラー: 保存がない。動いた時点で save する")
    chosen = next((d for d in done if d[0] == number), None) if number else done[-1]
    if chosen is None:
        sys.exit(f"エラー: {number:04d} がない")
    old = chosen[2]["files"]
    new = {k: digest(p) for k, p in collect(project, resource).items()}
    changes = [("追加", k) for k in new.keys() - old.keys()] + [("削除", k) for k in old.keys() - new.keys()] + \
              [("変更", k) for k in new.keys() & old.keys() if new[k] != old[k]]
    print(f"{chosen[0]:04d}（{chosen[2]['time']} {chosen[2]['note']}）との差: {len(changes)}件")
    kinds = {}
    for what, key in sorted(changes, key=lambda c: c[1]):
        kind = KIND.get(Path(key).suffix.lower(), "その他")
        if key.startswith("resource/") and kind != "その他":
            kinds.setdefault(kind, set()).add(Path(key).name.lower())
        print(f"  {what}  {key}  [{kind}]")
    if len(kinds) > 1:
        print(f"注意: リソースで {'、'.join(sorted(kinds))} が同時に変わっている。1つの変更の結果か確かめる。別々の変更なら分けて試す")
    if any(k.startswith("project/exports/") for _, k in changes) and not kinds:
        print("注意: 書き出し物は変わったが、リソースは変わっていない。streamへ写したか確かめる")
    return changes


def restore(project, number, dst):
    chosen = next((d for d in snapshots(project) if d[0] == number), None)
    if chosen is None:
        sys.exit(f"エラー: {number:04d} がない")
    if dst.exists() and any(dst.iterdir()):
        sys.exit("エラー: 取り出し先が空ではない。新しいフォルダを指定する")
    shutil.copytree(chosen[1], dst, dirs_exist_ok=True)
    print(f"取り出した: {chosen[0]:04d} -> {dst}（project/ と resource/ に分かれている）")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="動いた時点の保存と比較")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("save", "diff"):
        s = sub.add_parser(cmd)
        s.add_argument("project", type=Path)
        s.add_argument("resource", type=Path)
        if cmd == "save":
            s.add_argument("--note", required=True)
        else:
            s.add_argument("--from", dest="number", type=int)
    s = sub.add_parser("list")
    s.add_argument("project", type=Path)
    s = sub.add_parser("restore")
    s.add_argument("project", type=Path)
    s.add_argument("number", type=int)
    s.add_argument("dest", type=Path)
    a = ap.parse_args(argv)
    project = a.project.resolve()
    if a.cmd == "save":
        save(project, a.resource.resolve(), a.note)
    elif a.cmd == "diff":
        diff(project, a.resource.resolve(), a.number)
    elif a.cmd == "restore":
        restore(project, a.number, a.dest.resolve())
    else:
        for n, _, meta in snapshots(project):
            print(f"{n:04d}  {meta['time']}  {meta['note']}  ({len(meta['files'])}ファイル)")


if __name__ == "__main__":
    main()
