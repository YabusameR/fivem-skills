# fivem-sollumz-material-and-shader

Claudeに、FiveM向けモデルのマテリアルとテクスチャをSollumzで設定してもらうためのスキルです。

GTA Vシェーダーへの変換、UVと頂点カラーの設定、テクスチャの圧縮や `.ytd` への分割を頼んだときに、Claudeがこのルールと確認手順に沿って作業します。

## できること

- 用途に合うGTA Vシェーダーを選び、通常のBlenderマテリアルを置き換える
- UVマップと頂点カラーの名前・形式・色を、内装用と外装用に整える
- テクスチャを埋め込むか、`.ytd` に分けるかを、枚数と容量から決める
- 書き出しで消える面、入らないテクスチャ、重複した埋め込み、容量の超過をスクリプトで検査する
- 「真っ黒」「反映されない」「室内だけ暗い」などの原因を切り分ける

## 必要なもの

- Claude Code、またはスキルが使えるClaude
- Blender 4.2以降と、Blenderに接続するMCP
- [Sollumz](https://docs.sollumz.org)
- テクスチャをDDSにするツール（NVIDIA Texture Tools Exporterなど）
- 表示の確認にCodeWalker

入れ方は[スキル集のREADME](../../README.md)を見てください。

## 使い方

ふつうに頼むだけで使われます。

> このカウンターに木目のテクスチャを付けて、FiveM用のプロップにして

> サーバーにOversized assetsの警告が出る。どのテクスチャが重いか調べて

## 注意

- 作業の前に、`.blend` のバックアップを取ってください。
- 検査はシーンを変更しませんが、頂点カラーを塗る関数は対象のメッシュを変更します。
- Sollumzの挙動は2.9.1の開発版で確認しました。版によって違うことがあります。
- 頂点カラーの強さとテクスチャの大きさは目安です。最後はゲーム内で確かめてください。
- 寸法や座標は [fivem-mlo-modeling-and-scale](../fivem-mlo-modeling-and-scale/README.md) が担当します。
- FiveM、Rockstar Games、Sollumz、CodeWalker、Blender、NVIDIA、Anthropicの公式のものではありません。
