# スキルの足し方と版の出し方

## スキルの足し方

1. `plugins/<スキル名>/.claude-plugin/plugin.json` と `plugins/<スキル名>/skills/<スキル名>/SKILL.md` を作る
2. `.claude-plugin/marketplace.json` の `plugins` と、[README](README.md) の一覧・インストール手順に足す

## 新しい版の出し方

1. 変えたスキルの `plugin.json` と、`.claude-plugin/marketplace.json` の `version` を上げて、`main` に入れる
2. `marketplace.json` と同じ番号のタグを付けて上げる（例: `git tag v1.0.1` のあと `git push origin v1.0.1`）

GitHub Actionsが全部のスキルを `.skill` にして、リリースに置きます。番号が合わないときは止まります。

GitHubの画面からタグとリリースを一緒に作ってもかまいません。その場合は、書いた本文を残したまま `.skill` だけを足します。
