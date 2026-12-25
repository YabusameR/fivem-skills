# fivem-mlo-modeling-and-scale

Claudeに、FiveM向けのMLO（内装マップ）をBlenderで作ってもらうためのスキルです。

部屋のシェルや開口の制作、家具の配置、外部モデルの持ち込み、書き出し前の点検を頼んだときに、Claudeがこのルールと確認手順に沿って作業します。

## できること

- 大きさが変わる、配置するとズレる、当たり判定が合わない、といった不具合の原因を切り分ける
- 表示用・当たり判定・参照用のコレクションを分け、参照モデルの書き出しを防ぐ
- スケールの未適用、初期名のままの物、ポリゴン数の超過、室内から見える裏面をスクリプトで検査する
- ドアや通路の、実際に通れる幅を測る
- GLB・FBX・PLATEAU・OSMなどの外部モデルを、持ち込む前に整える

## 必要なもの

- Claude Code、またはスキルが使えるClaude
- Blender 4.2以降と、Blenderに接続するMCP
- [Sollumz](https://docs.sollumz.org)
- 配置の確認にCodeWalker

入れ方は[スキル集のREADME](../../README.md)を見てください。

## 使い方

ふつうに頼むだけで使われます。

> FiveM用に、カウンターのある小さな店の内装をBlenderで作って

> このMLO、ゲームに入れると家具だけ小さくなる。原因を調べて

検査スクリプトだけを動かすこともできます。シーンは変更しません。

```
blender -b shop.blend --python mlo_check.py -- --prefix vv_shop --point 2,2,1.6
```

`--point` は室内の点（部屋の中央、目の高さ）です。

## 注意

- 作業の前に、`.blend` のバックアップを取ってください。
- Sollumzの挙動は2.9.1の開発版で確認しました。版によって違うことがあります。
- ドアの幅やポリゴン数は目安です。最後はゲーム内で歩いて確かめてください。
- 部屋・ポータル・YTYPの設定、テクスチャ、ライトは扱いません。
- FiveM、Rockstar Games、Sollumz、CodeWalker、Blender、Anthropicの公式のものではありません。
