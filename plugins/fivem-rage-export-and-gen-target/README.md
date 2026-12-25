# fivem-rage-export-and-gen-target

Claudeに、FiveM向けのマップやプロップを書き出して、リソースにまとめてもらうためのスキルです。

Sollumzからの書き出し、CodeWalkerでの変換と配置、`fxmanifest.lua` の作成を頼んだときに、Claudeがこのルールと確認手順に沿って作業します。

## できること

- Legacy（Gen8）とEnhanced（Gen9）のファイルを分け、取り違えを中身から見つける
- 書き出しフォルダから `stream` へ、検査してから写す
- 書き出しに失敗して残った古いファイルや、名前だけ変えた `.ydr` を見つける
- `fxmanifest.lua` の書き忘れや、ほかのリソースとの名前の重なりを調べる
- 使った道具の版を `toolchain.txt` に残す

## 必要なもの

- Claude Code、またはスキルが使えるClaude
- Blender 4.2以降と [Sollumz](https://docs.sollumz.org)
- CodeWalker
- スクリプトを動かすPython 3.9以降

入れ方は[スキル集のREADME](../../README.md)を見てください。

## 使い方

ふつうに頼むだけで使われます。

> この内装を書き出して、FiveMのリソースにまとめて

> モデルを直したのに、サーバーに入れても古いままになる。原因を調べて

検査スクリプトだけを動かすこともできます。リソースは変更しません。

```
python fivem_package.py check resources/vv_shop
```

## 注意

- 写す前に、いまの `stream` フォルダのバックアップを取ってください。写すと同じ名前のファイルは上書きされます。
- `sync` は `--apply` を付けるまで何も写しません。`stream` のファイルを自動で消すこともありません。
- FiveM for GTAV Enhancedは早期アクセス中で、仕様が変わることがあります。
- Sollumzの挙動は2.9.1の開発版で確認しました。版によって違うことがあります。
- FiveM、Rockstar Games、Sollumz、CodeWalker、Blender、Anthropicの公式のものではありません。
