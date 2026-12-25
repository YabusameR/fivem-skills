---
name: fivem-rage-export-and-gen-target
description: FiveM / GTA V向けに、SollumzからRAGEアセット（.ydr / .ybn / .ytyp / .ytd）を書き出し、CodeWalkerで変換・配置し、fxmanifest.luaを書いてリソースにまとめるときの手順と検査。Gen8（Legacy）とGen9（Enhanced）の分離、書き出し先とstreamフォルダの管理、_manifest.ymfの作成、道具の版の記録を頼まれたら使う。「直したのに反映されない」「古いモデルのまま」「入れたらクラッシュする」「invalid fixupと出る」「CodeWalkerでは見えるのにゲームで出ない」「LegacyとEnhancedのどちらに入れるのか」という相談では、書き出しやGen8と言われなくても、FiveMやGTAのマップ・プロップの話なら必ず使う。モデリングやマテリアルそのもの、車両や服のMOD、Luaスクリプトの処理、サーバー本体の構築には使わない。
---

# FiveM 書き出しとパッケージング

反映されない・クラッシュする原因の多くは、モデルではなく**ファイルの取り違え**にある。古いファイル、違う世代のファイル、名前だけ変えたファイルが混ざらないように、流れを一方通行にする。

```text
Blender ──書き出し──> exports/gen8/ ──検査して写す──> <リソース>/stream/ ──> サーバー
                       exports/gen9/ ──検査して写す──> <リソース>/stream_enhanced/
```

- `stream/` へ直接書き出さない。`stream/` の中のファイルを手で直さない。
- マテリアルや当たり判定の中身は、ほかの `fivem-` スキルの担当。あればそちらの検査を先に通す。
- Sollumzの挙動は2.9.1開発版（2026年12月）で、書き出して確認したもの。

## 1. 最初に決めること

### 世代
**混ぜない。** モデルとテクスチャは、世代が違うと読めないか、クラッシュする。

| | Gen8 | Gen9 |
|---|---|---|
| ゲーム | GTA V **Legacy** | GTA V **Enhanced** |
| FiveM | 従来のFiveM | FiveM for GTAV Enhanced（2026年7月から早期アクセス。別のクライアント） |
| 置き場所 | `stream/` | `stream_enhanced/` |
| `.ydr` `.ydd` の版 | 165 | 159 |
| `.yft` の版 | 162 | 171 |
| `.ytd` の版 | 13 | 5 |
| `.ybn` `.ymap` `.ytyp` の版 | 43 / 2 / 2 | 同じ |

- 拡張子は両方とも同じなので、名前では見分けられない。ファイルの5バイト目からの版の数字で判定する（検査スクリプトが行う）。
- サーバーがどちらか分からなければ、書き出す前にユーザーへ聞く。「FiveM」とだけ言われたら、Legacyの可能性が高いが確認する。
- リソースに `stream_enhanced/` があると、Enhancedは `stream/` を**読まない**。`.ybn` や `.ytyp` のように両世代で同じ物も、両方のフォルダに入れる。
- 既存のGen8の素材をGen9にするには、Cfx.re公式の変換ツール **Alchemist** がある。元の `.blend` があるなら、Sollumzから書き出すほうがよい。

### toolchain.txt
プロジェクト直下に置き、道具の版を記録する。`init` がひな形を作る。

- 記録する物: Blender、Sollumz、PyMateria、CodeWalker、GTA世代、ゲームビルド（`sv_enforceGameBuild`）、FXServerの版。
- 版は推測で書かない。実際に調べるか、ユーザーに聞く。分からない欄は空けておく。
- **不具合を調べている間は、どの道具も更新しない。** 更新は1つずつ行い、日付と理由を残す。
- 作業を始めるときに、今の版と食い違っていないかを見る。

## 2. Sollumzから書き出す

### 開き方
`File > Export` の **RAGE Asset** の項目、または3Dビューで `V` → **Export RAGE Assets**。古い解説にある「Codewalker XML」という名前のメニューや、形式ごとの個別メニューは、今の版の手順ではない。

### 設定

| 項目 | 選び方 |
|---|---|
| Format: **Native** | 通常はこちら。`.ydr` などをそのまま出す。PyMateriaが必要で、Windowsだけ |
| Format: **CW XML** | 中身を調べるとき、Nativeが使えないとき。CodeWalkerでの変換が要る |
| Version | サーバーに合わせて**片方だけ**選ぶ。初期値は両方 |
| Limit to Selected | 1つを直すときは有効。全体を作り直すときは切る |
| Export YTYPs / Texture Dictionaries | **初期値は切**。`.ytyp` や `.ytd` を変えたら入れる。`Selected` / `All` は対象の範囲 |

全体を出すときは、参照用の建物にSollumzの型が残っていないかを先に確かめる。非表示でも書き出される。

### 書き出し先でつまずく点
- **`gen8/` `gen9/` に分かれるのは、両方のVersionを選んだときだけ。** 片方だけ選ぶと、指定したフォルダの直下に出る。片方だけのときは、書き出し先に `exports/gen8` を直接指定する。
- これを知らずに設定を変えると、新しいファイルは `exports/` 直下に、古いファイルは `exports/gen8/` に残る。そのまま `gen8/` を使うと、直したはずの物が反映されない。

### Info Logを読む
- 書き出しは、**失敗した物があっても「完了」で終わる**。失敗した物の古いファイルは消えずに残るので、フォルダを見ても気づけない。
- 1件ずつ確認する: `Successfully exported`、`with WARNINGS or ERRORS`、`Failed to export`。
- 書き出したい物の数と、成功した数を突き合わせる。更新日時が古いままのファイルがないかも見る。

## 3. CodeWalkerで変換・配置する

### XMLから変換する
- **`.ydr.xml` の名前を `.ydr` に変えてはいけない。** 中身はXMLのままなので、ゲームは読めない。
- CodeWalkerのRPF ExplorerでXMLを取り込み、変換された `.ydr` を取り出す。テクスチャを埋め込んだ物は、同じ名前のフォルダ（中に `.dds`）もXMLの隣に置く。
- 変換した物は `exports/gen8/` に置く。XMLを直したら変換もやり直す。

### YMAPを編集したら
保存する前に毎回行う。物を動かしたり、足したりするたびにやり直す。
1. **Calculate Extents**: 範囲が古いと、近づいても表示されない、離れると消える。
2. **Calculate All Flags**
3. YMAPを保存する
4. 自作の `.ytyp` を使うなら、`Tools > Manifest Generator` で **`_manifest.ymf`** を作り直す。YMAPと `.ytyp` のつながりを書いたファイルで、ないと「CodeWalkerでは見えるのにゲームで出ない」となる。

`.ymap` と `_manifest.ymf` も `exports/gen8/` に保存し、写す流れを1つにする。

## 4. リソースにまとめる

```text
vv_shop/
├─ fxmanifest.lua
├─ stream/              Gen8（Legacy）
│  ├─ vv_shop.ymap
│  ├─ vv_shop.ytyp
│  ├─ vv_shop_col.ybn
│  ├─ vv_shop_shell.ydr
│  ├─ vv_shop.ytd
│  └─ _manifest.ymf
└─ stream_enhanced/     Gen9（Enhanced）。使うときだけ作る
```

```lua
fx_version 'cerulean'
game 'gta5'

this_is_a_map 'yes'

-- 自作の .ytyp ごとに1行
data_file 'DLC_ITYP_REQUEST' 'stream/vv_shop.ytyp'
```

- `this_is_a_map` は、リソースを読み込むときにマップの情報を読み直させる指定。
- 自作の `.ytyp` があるのに `data_file` の行がないと、モデルが登録されず表示されない。
- 例外: ゲーム標準の `.ybn` や `.ytyp` を**同じ名前で差し替えるだけ**なら、`data_file` は必須ではない。
- `stream/` の中のファイルを `files` に並べる必要はない。
- 使わない `stream_enhanced/` を空のまま置かない。
- `stream/` に `.xml` `.dds` `.blend` を入れない。

## 5. スクリプト

`scripts/fivem_package.py` を使う。Python 3.9以降だけで動く。

```bash
python fivem_package.py init  D:/work/vv_shop                       # toolchain.txt と exports/ を作る
python fivem_package.py sync  D:/work/vv_shop <リソース> --target legacy          # 予定を見る
python fivem_package.py sync  D:/work/vv_shop <リソース> --target legacy --apply  # 写す
python fivem_package.py check <リソース> --resources-root <resourcesフォルダ>
```

- `sync` は、違う世代のファイルや偽の `.ydr` が1つでもあれば、何も写さない。古いまま残ったファイルも知らせる。
- `sync` は `stream/` のファイルを消さない。「書き出しフォルダにない」と出た物は、不要かどうかをユーザーに確かめてから消す。
- `check` は何も変更しない。`ERROR` を0件にしてからサーバーに入れる。標準ファイルの差し替えだけのリソースには `--override` を付ける。
- 有償リソースの暗号化されたファイル（Asset Escrow）は中を調べない。

## 6. サーバーで確かめる

1. リソースを `ensure` で入れ直す。プレイヤーは一度抜けて入り直す。
2. サーバーのコンソールで、容量の警告と読み込みの失敗を見る。
3. 変えた物を1つ、見れば分かる形で確かめる（位置を大きく動かすなど）。
4. それでも古いままなら、7章の順に調べる。キャッシュの削除は最後にする。先に消すと、本当の原因が分からなくなる。

稼働中のサーバーへの配置と再起動は、ユーザーの了解を得てから行う。

## 7. 症状からの切り分け

| 症状 | 調べる順番 |
|---|---|
| 直したのに反映されない | ①Info Logの失敗 ②`exports/` 直下と `gen8/` のどちらに出たか ③`stream/` に写したか ④同じ名前のファイルを持つ別のリソース ⑤クライアントのキャッシュ |
| `.ytyp` の変更だけ反映されない | `Export YTYPs` が切れていないか |
| 入れるとクラッシュする・`invalid fixup` | 世代の取り違え。`check` で版を見る |
| CodeWalkerでは見えるがゲームで出ない | `_manifest.ymf`、`data_file` の行、YMAPの範囲とフラグ |
| Legacyでは出るがEnhancedで一部が出ない | `stream_enhanced/` に足りないファイル |
| 近づくと消える・現れる | Calculate Extents のやり直し |
| 昨日まで動いていた | `toolchain.txt` と今の版の差。ゲームビルドの変更 |

道具の版、世代、モデルを同時に変えない。1つ変えたら1回試す。

## 8. 報告の形

- 対象の世代と、書き出したファイルの一覧（追加・更新・変化なし）
- Info Logの警告と失敗。なければ「なし」
- `check` の結果（ERROR / WARNの件数と、残したWARNの理由）
- `fxmanifest.lua` に足した行
- サーバーとゲーム内で確認したか。していなければ「未確認」と書く
