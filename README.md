# GIMP 3: 選択範囲の外側1pxを白に

現在の選択範囲の**直外側一画素だけ**を、選択中の描画対象上で不透明な白へ
書き換える GIMP 3 用 Python プラグイン。

処理する領域は、曖昧な「縁取り」ではなく次の差分として作る。`B` は元の
選択マスクを GIMP の `Gimp.Selection.sharpen` と同じ 50% 閾値で二値化した範囲。

```text
外側一画素 = 一画素拡大した B - B
```

元の選択範囲の内側は塗らず、処理後には元の選択範囲を復元する。画素変更と
一時選択の操作は一つの取り消し群にまとめてある。

## 導入

1. GIMP 3 の `設定` → `フォルダー` → `プラグイン` を開き、個人用の
   プラグイン検索先を確認する。
2. この `white-outside-selection` フォルダーを、検索先の直下へ丸ごと置く。
   最終配置は次の形でなければならない。

   ```text
   <plug-ins>/
   └── white-outside-selection/
       └── white-outside-selection.py
   ```

3. macOS または Linux では、端末から実行権限を付ける。

   ```sh
   chmod u+x "<plug-ins>/white-outside-selection/white-outside-selection.py"
   ```

4. GIMP を完全に終了して、起動し直す。

macOS の標準的な個人用検索先は
`~/Library/Application Support/GIMP/<版>/plug-ins` だが、`3.0` と `3.2`
でもディレクトリが分かれる。固定パスを決め打ちせず、GIMP の設定画面に
表示された検索先を使うのが確実。

## 使用

1. 編集するレイヤーなどの描画対象を**一つだけ**選ぶ。
2. 非空の選択範囲を作る。
3. `選択` → `選択範囲の外側1pxを白に` を実行する。

元の選択マスクを未挿入の複製へ保存し、作業用の選択を先に二値化してから外周を
求め、不透明度100%、標準描画方式で白く塗る。そのため、元の選択境界に半透明値が
あっても、実際に塗られる外周画素は不透明な白になる。元の選択マスク自体は保存した
値へ戻す。
一時複製は画像のチャンネル一覧へ挿入しないので、既存チャンネルの選択状態も
変えない。

## 安全側の挙動

- 選択範囲が空なら処理しない。GIMP では「選択なし」の塗りが描画対象全体へ
  作用するため、明示的に拒否している。
- 選択範囲が画像全体を覆い、画像内に外側一画素が存在しない場合は何も塗らない。
- PDB から別画像の描画対象を渡された場合は、画素変更前に拒否する。
- 画素固定、アルファ固定、レイヤー群、複数の描画対象は処理せず、理由を表示する。
- 選択マスク自身は、復元時に塗り結果が消えるため対象外。
- 文字・ベクター・連結レイヤーは編集性を失わせないため対象外。先に通常の画素
  レイヤーへ変換してから使う。
- RGB・RGBA・灰色・灰色アルファの描画対象に対応する。配色表に純白がない場合が
  あるため、索引色画像は対象外。
- 外周は画像境界で切られる。画像の外に画素は作らない。
- 描画対象が画像より小さい場合、その描画対象と外周が交わる箇所だけが変わる。
- 穴のある選択では、穴側も「選択範囲の外側」なので、その内周一画素も白くなる。
- GIMP 2.10 では動かない。対象は GIMP 3 系。

## 確認手順

導入後、透明な通常レイヤーで次を試せばよい。

1. 小さな矩形を選び、実行後に内側が不変で外側一画素だけ白いこと。
2. 凹形状、離れた複数領域、穴のある選択でも形に追従すること。
3. 数画素ぼかした選択でも、50%輪郭の直外側一画素に欠けが出ないこと。
4. 画像端に接する選択では、画像内に存在する側だけ白くなること。
5. 画像全体を選んだ場合、全面白塗りが起きないこと。
6. 実行後も選択範囲と既存チャンネルの選択状態が同じで、一回の取り消しで
   画素変更を戻せること。

## 公式資料

- [GIMP 3 Python プラグイン教程](https://developer.gimp.org/resource/writing-a-plug-in/tutorial-python/)
- [`Gimp.Channel.copy`](https://developer.gimp.org/api/3.0/libgimp/method.Channel.copy.html)
- [`Gimp.Selection.sharpen`](https://developer.gimp.org/api/3.0/libgimp/type_func.Selection.sharpen.html)
- [`Gimp.Selection.grow`](https://developer.gimp.org/api/3.0/libgimp/type_func.Selection.grow.html)
- [`Gimp.Channel.combine_masks`](https://developer.gimp.org/api/3.0/libgimp/method.Channel.combine_masks.html)
- [`Gimp.Drawable.edit_fill`](https://developer.gimp.org/api/3.0/libgimp/method.Drawable.edit_fill.html)
