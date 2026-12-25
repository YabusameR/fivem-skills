# fivem-mlo-qa-and-debug

Claudeと一緒に、FiveM向けMLO（内装マップ）をテストサーバーで確かめ、不具合の原因を探すためのスキルです。

動作確認や不具合の相談をしたときに、Claudeが段階ごとの合格条件とチェックリストに沿って進めます。ゲーム内を歩くのはあなた、記録を読んで原因を絞るのがClaudeです。

## できること

- プロップ1個 → 2部屋の最小MLO → 家具や照明、の順に合格条件を決めて進める
- 歩行・部屋の切り替わり・カメラ・再接続・負荷を、もれなく確かめる
- 今いる部屋、Portalの向き、床の穴を、テスト用リソース `mlo_qa` でゲーム内に表示する
- 動いた時点のソースと書き出し物を保存し、壊れたときに何が変わったかを比べる

## 必要なもの

- Claude Code、またはスキルが使えるClaude
- FiveMのテストサーバー
- 保存ツールを動かすPython 3.9以降
- プロファイラの結果を見るときはGoogle Chrome

入れ方は[スキル集のREADME](../../README.md)を見てください。

## 使い方

ふつうに頼むだけで使われます。

> 作った内装をテストサーバーに入れたい。何を確かめればいい？

> 昨日まで動いていたのに、奥の部屋が消えるようになった

`mlo_qa` だけを使うこともできます。`skills/fivem-mlo-qa-and-debug/assets/mlo_qa` をサーバーの `resources` に入れ、`server.cfg` に次の2行を足します。

```
setr mlo_qa true
ensure mlo_qa
```

ゲーム内で `/mloqa`、`/mloqa portals`、`/mloqa scan`、`/mloqa report` が使えます。

## 注意

- `mlo_qa` はテストサーバー専用です。公開サーバーに入れたままにしないでください。
- 床の検査は0.5m間隔です。小さな隙間は見逃すので、歩いて確かめてください。
- 保存ツールはプロジェクトを丸ごと写します。ディスクの空きに注意してください。
- FiveM、Rockstar Games、Sollumz、CodeWalker、Blender、Anthropicの公式のものではありません。
