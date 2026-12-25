# fivem-skills

りょうまが作った、FiveM制作向けのClaudeスキル集です。

## スキル一覧

| スキル | できること |
|---|---|
| [fivem-mlo-modeling-and-scale](plugins/fivem-mlo-modeling-and-scale/README.md) | MLO（内装マップ）をBlenderで作るときの、寸法・座標・コレクション設計のルールと書き出し前の検査 |
| [fivem-sollumz-material-and-shader](plugins/fivem-sollumz-material-and-shader/README.md) | メッシュをDrawableにするときの、シェーダー・UV・頂点カラー・テクスチャの設定ルールと書き出し前の検査 |
| [fivem-mlo-collision-and-portals](plugins/fivem-mlo-collision-and-portals/README.md) | MLOの当たり判定・部屋・Portalを設計・修正するときのルールと書き出し前の検査 |
| [fivem-rage-export-and-gen-target](plugins/fivem-rage-export-and-gen-target/README.md) | 書き出しからリソース化までの手順と、Gen8 / Gen9や古いファイルの取り違えを防ぐ検査 |
| [fivem-mlo-qa-and-debug](plugins/fivem-mlo-qa-and-debug/README.md) | テストサーバーでの動作確認と、不具合の原因を切り分ける手順。ゲーム内で使うテスト用リソース付き |

## 入れ方

### Claude Code

最初に1回だけ、このスキル集を登録します。

```
/plugin marketplace add YabusameR/fivem-skills
```

使いたいスキルを入れます。

```
/plugin install fivem-mlo-modeling-and-scale@ryoma-fivem-skills
/plugin install fivem-sollumz-material-and-shader@ryoma-fivem-skills
/plugin install fivem-mlo-collision-and-portals@ryoma-fivem-skills
/plugin install fivem-rage-export-and-gen-target@ryoma-fivem-skills
/plugin install fivem-mlo-qa-and-debug@ryoma-fivem-skills
```

### .skill ファイルを使う

[最新のリリース](https://github.com/YabusameR/fivem-skills/releases/latest)から、使いたい `.skill` をダウンロードして、Claudeのスキル設定画面からアップロードします。

中身はzipです。展開してできるフォルダを `~/.claude/skills/` に置けば、Claude Codeでも使えます。

### Google Antigravity

`SKILL.md` の形式が同じなので、フォルダを置くだけで読み込めます。Antigravityでの動作は、まだ確認していません。

1. [最新のリリース](https://github.com/YabusameR/fivem-skills/releases/latest)から `.skill` をダウンロードし、拡張子を `.zip` に変えて展開する
2. 出てきたフォルダを、次のどちらかに置く

| 使う範囲 | 置き場所 |
|---|---|
| 1つのプロジェクト | `<プロジェクト>/.agents/skills/` |
| 全部のプロジェクト | `~/.gemini/config/skills/` |

`.agents/skills/fivem-mlo-modeling-and-scale/SKILL.md` のように、フォルダのすぐ下に `SKILL.md` がある形にします。置き場所は版によって違うことがあるので、読み込まれないときは[公式の説明](https://antigravity.google/docs/skills)を見てください。

リリースを使わずに、このリポジトリの `plugins/<スキル名>/skills/<スキル名>` フォルダをコピーしてもかまいません。

Blenderの中で動かす検査には、AntigravityにもBlenderのMCP接続が必要です。スキルの本文にある `execute_blender_code` は、つなぐMCPによって名前が違うことがあります。

## ライセンス

[MIT License](LICENSE) です。
