"""plugins/*/skills/* を検査して、dist/<スキル名>.skill（中身はzip）を作る。

使い方: python scripts/build_skill.py [タグ名]
タグ名（例 v1.0.0）を渡すと、marketplace.json の version と一致するかも確かめる。
"""
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
SKIP = {"__pycache__", ".DS_Store", "Thumbs.db"}


def fail(message):
    sys.exit(f"エラー: {message}")


def check(skill):
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    head = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not head:
        fail(f"{skill.name}: SKILL.md の先頭に --- で囲んだ設定がない")
    meta = dict(re.findall(r"^(\w[\w-]*):[ \t]*(.+?)\s*$", head.group(1), re.M))
    if meta.get("name") != skill.name:
        fail(f"{skill.name}: name とフォルダ名が違う（{meta.get('name')}）")
    if not 0 < len(meta.get("description", "")) <= 1024:
        fail(f"{skill.name}: description は1〜1024文字にする")


def build(skill):
    out = DIST / f"{skill.name}.skill"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(skill.rglob("*")):
            if f.is_file() and not SKIP & set(f.relative_to(skill).parts):
                z.write(f, f.relative_to(skill.parent).as_posix())
    print(f"作成: {out.relative_to(ROOT).as_posix()} ({out.stat().st_size} bytes)")


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else None
    skills = sorted(p.parent for p in ROOT.glob("plugins/*/skills/*/SKILL.md"))
    if not skills:
        fail("スキルが見つからない")
    if tag:
        market = ROOT / ".claude-plugin" / "marketplace.json"
        version = json.loads(market.read_text(encoding="utf-8"))["metadata"]["version"]
        if tag != f"v{version}":
            fail(f"タグ {tag} と marketplace.json の version {version} が合わない")
    DIST.mkdir(exist_ok=True)
    for skill in skills:
        check(skill)
        build(skill)


if __name__ == "__main__":
    main()
