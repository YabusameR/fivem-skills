"""FiveMマップリソースの組み立てと検査。標準ライブラリだけで動く（Python 3.9以降）。

    python fivem_package.py init  <プロジェクト>
        toolchain.txt と exports/gen8, exports/gen9 を作る（すでにある物は変えない）
    python fivem_package.py sync  <プロジェクト> <リソース> --target legacy [--apply]
        exports から stream へ写す。--apply を付けるまでは、何をするかを表示するだけ
    python fivem_package.py check <リソース> [--resources-root <resourcesフォルダ>] [--override]
        世代の取り違え、偽の .ydr、fxmanifest.lua の書き忘れなどを調べる（変更しない）
        --override は、ゲーム標準のファイルを同じ名前で差し替えるだけのリソースに使う

終了コード: ERRORがあれば1、なければ0。
"""
import argparse
import fnmatch
import hashlib
import re
import shutil
import struct
import sys
import time
from pathlib import Path

GEN_DIR = {"legacy": "gen8", "enhanced": "gen9"}
STREAM_DIR = {"legacy": "stream", "enhanced": "stream_enhanced"}
# RSC7ヘッダーの版。(Gen8, Gen9)。同じ数字の形式は両世代で共通
VERSIONS = {".ydr": (165, 159), ".ydd": (165, 159), ".yft": (162, 171), ".ytd": (13, 5), ".ypt": (68, 71),
            ".ybn": (43, 43), ".ymap": (2, 2), ".ytyp": (2, 2)}
GAME_EXT = set(VERSIONS) | {".ymf", ".ymt", ".ycd", ".ynv", ".ynd", ".yld", ".yed", ".awc", ".gfx"}
MAP_EXT = {".ymap", ".ytyp", ".ybn"}
WARN_MIB = 16  # FiveMサーバーが警告を出し始める値
STALE_SECONDS = 600

TOOLCHAIN = """# toolchain.txt - このプロジェクトで使う道具の版。変えたら日付と理由を残す
# 不具合を調べている間は、どれも更新しない。更新は1つずつ行う
記録日            : {date}
GTA世代           : Legacy (Gen8)  # または Enhanced (Gen9)
ゲームビルド      :                # server.cfg の sv_enforceGameBuild と同じ番号
FXServer          :
Blender           :
Sollumz           :
PyMateria         :                # 入れていなければ「なし」
CodeWalker        :
テクスチャ変換    :                # 例: NVIDIA Texture Tools Exporter

# 変更履歴
"""


def page_size(flags):
    """RSC7のページフラグから、メモリ上の大きさ（バイト）を求める。"""
    total = sum(((flags >> shift) & mask) << i for i, (shift, mask) in enumerate(
        [(27, 1), (26, 1), (25, 1), (24, 1), (17, 0x7F), (11, 0x3F), (7, 0xF), (5, 3), (4, 1)]))
    return (0x200 << (flags & 0xF)) * total


def inspect(path):
    """ファイルの中身から種類を調べる。拡張子は信用しない。"""
    with open(path, "rb") as f:
        head = f.read(64)
    info = {"kind": "unknown", "gen": None, "version": None, "virtual": 0, "physical": 0}
    if head[:4] == b"RSC7" and len(head) >= 16:
        _, version, vflags, pflags = struct.unpack("<4I", head[:16])
        info.update(kind="rsc7", version=version, virtual=page_size(vflags), physical=page_size(pflags))
        pair = VERSIONS.get(path.suffix.lower())
        if pair:
            if version not in pair:
                info["gen"] = "mismatch"
            elif pair[0] == pair[1]:
                info["gen"] = "both"
            else:
                info["gen"] = "gen8" if version == pair[0] else "gen9"
    elif head.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] == b"<":
        info["kind"] = "xml"
    elif head[:4] in (b"PSIN", b"RBF0"):
        info["kind"] = "meta"
    elif head[:4] == b"FXAP":
        info["kind"] = "escrow"
    elif not head:
        info["kind"] = "empty"
    return info


def asset_problem(path, gen):
    """そのままゲームに入れられない理由。問題がなければ None。genは "gen8" / "gen9"。"""
    ext, info = path.suffix.lower(), inspect(path)
    if ext not in VERSIONS:
        return "空のファイル" if info["kind"] == "empty" else None
    if info["kind"] == "xml":
        return f"中身がXML。名前だけ {ext} に変えたファイルなので読めない。CodeWalkerで変換するか、Nativeで書き出す"
    if info["kind"] == "escrow":
        return None
    if info["kind"] != "rsc7":
        return "空のファイル" if info["kind"] == "empty" else "ゲーム用のファイルではない（RSC7の印がない）"
    if info["gen"] == "mismatch":
        return f"{ext} として見慣れない版（{info['version']}）。拡張子を付け替えていないか確認する"
    if info["gen"] in ("gen8", "gen9") and info["gen"] != gen:
        return f"{'Gen8（Legacy）' if info['gen'] == 'gen8' else 'Gen9（Enhanced）'}用のファイル。置き場所の世代と違う"
    return None


def digest(path):
    return hashlib.sha256(path.read_bytes()).digest()


def assets(folder):
    return sorted(p for p in folder.rglob("*") if p.is_file())


def parse_manifest(path):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    text = re.sub(r"--\[\[.*?\]\]", "", text, flags=re.S)
    text = re.sub(r"--[^\n]*", "", text)
    q = r"""['"]([^'"]+)['"]"""
    return {
        "map": bool(re.search(r"\bthis_is_a_map\b", text)),
        "fx_version": bool(re.search(r"\bfx_version\b", text)),
        "game": bool(re.search(r"\bgames?\b\s*[('\"{]", text)),
        "data_files": re.findall(rf"\bdata_file\s*\(?\s*{q}\s*\)?\s*\(?\s*{q}", text),
    }


def matches(pattern, rel):
    pattern = pattern.replace("\\", "/").lstrip("./")
    options = {pattern, pattern.replace("**/", "")}
    return any(fnmatch.fnmatchcase(rel, o) for o in options)


def check(resource, resources_root=None, override=False):
    out = []
    need = "INFO" if override else "ERROR"  # 差し替えだけなら、マップとしての登録は必須ではない
    add = lambda level, target, msg: out.append((level, str(target), msg))
    manifest_path = resource / "fxmanifest.lua"
    manifest = None
    if manifest_path.is_file():
        manifest = parse_manifest(manifest_path)
        for key in ("fx_version", "game"):
            if not manifest[key]:
                add("ERROR", "fxmanifest.lua", f"{key} がない")
    else:
        add("ERROR", resource.name, "fxmanifest.lua がない。フォルダが1段深くなっていないか確認する")

    sets = {}
    for target, folder_name in STREAM_DIR.items():
        folder = resource / folder_name
        if not folder.is_dir():
            continue
        files = assets(folder)
        rel = lambda p: p.relative_to(resource).as_posix()
        sets[target] = {p.name.lower(): p for p in files if p.suffix.lower() in GAME_EXT}
        if not files:
            add("WARN" if target == "legacy" else "ERROR", folder_name, "空のフォルダ"
                + ("。このフォルダがあると、Enhancedはstreamを読まない" if target == "enhanced" else ""))
        by_name = {}
        for p in files:
            ext = p.suffix.lower()
            if ext not in GAME_EXT:
                hint = "CodeWalkerで変換してから入れる" if p.name.lower().endswith(".xml") else "作業用のファイルなら外へ出す"
                add("WARN", rel(p), f"ゲーム用ではないファイル。{hint}")
                continue
            by_name.setdefault(p.name.lower(), []).append(p)
            problem = asset_problem(p, GEN_DIR[target])
            if problem:
                add("ERROR", rel(p), problem)
            info = inspect(p)
            size = max(info["virtual"], info["physical"]) / 2**20
            if size > WARN_MIB:
                add("WARN", rel(p), f"メモリ上で {size:.1f}MiB 使う。{WARN_MIB}MiB以下に減らす")
            if re.search(r"[^a-z0-9_@+.\-]", p.name):
                add("WARN", rel(p), "名前に大文字・空白・全角などがある。半角小文字・数字・_ にそろえる")
        for name, same in by_name.items():
            if len(same) > 1:
                add("ERROR", name, f"同じ名前が{len(same)}個ある: {', '.join(rel(p) for p in same)}")

        # --- マップとしての登録 ---
        ytyps = [p for p in files if p.suffix.lower() == ".ytyp"]
        ymaps = [p for p in files if p.suffix.lower() == ".ymap"]
        if manifest:
            if not (target == "enhanced" and "legacy" in sets) and any(p.suffix.lower() in MAP_EXT for p in files) and not manifest["map"]:
                add(need, "fxmanifest.lua", "this_is_a_map 'yes' がない")
            requests = [path for kind, path in manifest["data_files"] if kind == "DLC_ITYP_REQUEST"]
            if target == "legacy" or "legacy" not in sets:
                for p in ytyps:
                    if not any(matches(r, rel(p)) for r in requests):
                        add(need, "fxmanifest.lua", f"data_file 'DLC_ITYP_REQUEST' '{rel(p)}' がない（標準の.ytypの差し替えなら不要。--override で調べ直す）")
        ymf = [p for p in files if p.suffix.lower() == ".ymf"]
        if ymaps and ytyps and not ymf:
            add("WARN", folder_name, "_manifest.ymf がない。自作の .ytyp を使うYMAPでは、CodeWalkerで作って入れる")
        elif ymaps and ymf:
            newest = max(p.stat().st_mtime for p in ymf)
            for p in ymaps:
                if p.stat().st_mtime > newest + 60:
                    add("WARN", rel(p), "_manifest.ymf より新しい。配置を変えたなら作り直す（コピーで日付が変わっただけなら無視してよい）")

    if not sets:
        add("ERROR", resource.name, "stream フォルダがない")
    if manifest:
        for kind, path in manifest["data_files"]:
            if kind == "DLC_ITYP_REQUEST" and not path.startswith(("x64", "common:", "dlc")) and not any(
                    matches(path, p.relative_to(resource).as_posix()) for p in assets(resource)):
                add("ERROR", "fxmanifest.lua", f"data_fileの '{path}' に合うファイルがない")
    if len(sets) == 2 and sets["enhanced"]:
        for name in sorted(set(sets["legacy"]) - set(sets["enhanced"])):
            add("ERROR", f"stream_enhanced/{name}", "streamにはあるが、こちらにない。Enhancedはstreamを読まないので抜け落ちる")
        for name in sorted(set(sets["enhanced"]) - set(sets["legacy"])):
            add("WARN", f"stream/{name}", "stream_enhancedにはあるが、こちらにない")

    # --- ほかのリソースとの名前の重なり ---
    if resources_root:
        mine = {n for s in sets.values() for n in s if n != "_manifest.ymf"}
        for p in sorted(resources_root.rglob("*")):
            if p.name.lower() in mine and p.is_file() and resource not in p.parents and {"stream", "stream_enhanced"} & set(p.parts):
                add("WARN", p.name, f"別のリソースにも同じ名前がある: {p.relative_to(resources_root).as_posix()}。片方しか効かない")
    return out


def sync(project, resource, target, apply=False):
    gen = GEN_DIR[target]
    src, dst = project / "exports" / gen, resource / STREAM_DIR[target]
    out = []
    add = lambda level, name, msg: out.append((level, str(name), msg))
    if not src.is_dir():
        add("ERROR", src, "書き出しフォルダがない。init で作り、Sollumzの書き出し先にする")
        return out
    loose = [p.name for p in (project / "exports").glob("*") if p.is_file()]
    if loose:
        add("WARN", "exports", f"直下にファイルがある（{', '.join(sorted(loose)[:5])}）。1世代だけ選ぶとSollumzはgen8/gen9に分けない。書き出し先を exports/{gen} にする")
    found = [p for p in assets(src) if p.suffix.lower() in GAME_EXT]
    xmls = [p for p in assets(src) if p.name.lower().endswith(".xml")]
    if not found:
        add("ERROR", src, f"ゲーム用のファイルがない（XMLは{len(xmls)}個）。Nativeで書き出すか、CodeWalkerで変換する")
        return out
    names = {}
    for p in found:
        names.setdefault(p.name.lower(), []).append(p)
    for name, same in names.items():
        if len(same) > 1:
            add("ERROR", name, f"書き出しフォルダに同じ名前が{len(same)}個ある")
    for p in found:
        problem = asset_problem(p, gen)
        if problem:
            add("ERROR", p.name, problem)
    for x in xmls:
        built = src / x.name[:-4]
        if built.is_file() and x.stat().st_mtime > built.stat().st_mtime + STALE_SECONDS:
            add("WARN", built.name, "XMLのほうが新しい。XMLから変換し直していない可能性がある")
    if any(level == "ERROR" for level, *_ in out):
        add("ERROR", "sync", "問題があるので、何も写さなかった")
        return out

    newest = max(p.stat().st_mtime for p in found)
    current = {p.name.lower(): p for p in assets(dst)} if dst.is_dir() else {}
    for p in found:
        age = newest - p.stat().st_mtime
        if age > STALE_SECONDS:
            add("WARN", p.name, f"最新の書き出しより {age / 3600:.1f}時間 古い。今回の書き出しで失敗・除外されていないか、Info Logを見る")
        old = current.get(p.name.lower())
        if old and digest(old) == digest(p):
            continue
        add("INFO", p.name, ("更新" if old else "追加") + ("した" if apply else "する予定"))
        if apply:
            to = old or dst / p.name
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, to)
    for name, p in sorted(current.items()):
        if name not in names and p.suffix.lower() in GAME_EXT:
            add("WARN", p.relative_to(resource).as_posix(), "書き出しフォルダにない。CodeWalkerで作った物か、不要になった古いファイルかを確認する（自動では消さない）")
    if not any(level == "INFO" for level, *_ in out):
        add("INFO", "sync", "変わったファイルはない。直したはずなら、書き出し先か書き出しの失敗を疑う")
    elif not apply:
        add("INFO", "sync", "まだ写していない。よければ --apply を付ける")
    return out


def init(project):
    made = []
    for gen in GEN_DIR.values():
        d = project / "exports" / gen
        if not d.is_dir():
            d.mkdir(parents=True)
            made.append(d)
    f = project / "toolchain.txt"
    if not f.exists():
        f.write_text(TOOLCHAIN.format(date=time.strftime("%Y-%m-%d")), encoding="utf-8")
        made.append(f)
    return [("INFO", p.relative_to(project).as_posix(), "作成した") for p in made] or [("INFO", project.name, "すべてそろっている")]


def format_report(report):
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    n = {k: sum(r[0] == k for r in report) for k in order}
    lines = [f"ERROR {n['ERROR']} / WARN {n['WARN']} / INFO {n['INFO']}"]
    return "\n".join(lines + [f"[{lv}] {t}: {m}" for lv, t, m in sorted(report, key=lambda r: order[r[0]])])


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windowsのコンソールでも日本語を出す
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="FiveMマップリソースの組み立てと検査")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init")
    s.add_argument("project", type=Path)
    s = sub.add_parser("sync")
    s.add_argument("project", type=Path)
    s.add_argument("resource", type=Path)
    s.add_argument("--target", choices=GEN_DIR, required=True)
    s.add_argument("--apply", action="store_true")
    s = sub.add_parser("check")
    s.add_argument("resource", type=Path)
    s.add_argument("--resources-root", type=Path)
    s.add_argument("--override", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "init":
        report = init(a.project.resolve())
    elif a.cmd == "sync":
        report = sync(a.project.resolve(), a.resource.resolve(), a.target, a.apply)
    else:
        report = check(a.resource.resolve(), a.resources_root.resolve() if a.resources_root else None, a.override)
    print(format_report(report))
    return int(any(r[0] == "ERROR" for r in report))


if __name__ == "__main__":
    sys.exit(main())
