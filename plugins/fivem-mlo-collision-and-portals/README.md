# fivem-mlo-collision-and-portals

Claudeに、FiveM向けMLO（内装マップ）の当たり判定と部屋の構造を作ってもらうためのスキルです。

コリジョンの作成、部屋番号やPortalの設定、既存建物とのつなぎ込みを頼んだときに、Claudeがこのルールと確認手順に沿って作業します。

## できること

- 「2部屋・出入口1つ」の最小構成から、段階を分けてMLOを組み立てる
- 床の部屋番号、Portalの向き、limboまでのつながりをスクリプトで検査する
- 床の穴、浮いた当たり判定、見えない段差、開口のはみ出しを見つける
- 既存建物に残る当たり判定や遮蔽ボックスを洗い出す
- 「床抜けする」「部屋が消える」「室内なのに屋外扱いになる」などの原因を切り分ける

## 必要なもの

- Claude Code、またはスキルが使えるClaude
- Blender 4.2以降と、Blenderに接続するMCP
- [Sollumz](https://docs.sollumz.org)
- CodeWalker

入れ方は[スキル集のREADME](../../README.md)を見てください。

## 使い方

ふつうに頼むだけで使われます。

> この店の内装に当たり判定と部屋の設定を付けて、FiveMで歩けるようにして

> ドアをくぐると奥の部屋が消える。原因を調べて

## 注意

- 作業の前に、`.blend` と、ゲームから取り出した `.ybn` `.ymap` のバックアップを取ってください。
- 検査スクリプトはシーンを変更しません。0.15m以内のずれは見逃します。
- Sollumzの挙動は2.9.1の開発版で確認しました。版によって違うことがあります。
- 検査に通っても、最後はゲーム内で歩いて確かめてください。
- 寸法は [fivem-mlo-modeling-and-scale](../fivem-mlo-modeling-and-scale/README.md)、マテリアルは [fivem-sollumz-material-and-shader](../fivem-sollumz-material-and-shader/README.md) が担当します。
- FiveM、Rockstar Games、Sollumz、CodeWalker、Blender、Anthropicの公式のものではありません。
