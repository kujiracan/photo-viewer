# Photo Viewer

Windows フォトビューアーのような、すぐ起動してすぐ画像を表示できるシンプルな画像ビューアーです。
標準のフォトビューアーでは開けない AVIF・WebP・HEIC・JPEG XL などの新しい形式も表示できます。

## 対応形式

| 種類 | 拡張子 |
|---|---|
| 新しい形式 | `.avif` `.webp` `.heic` `.heif` `.jxl` |
| 一般的な形式 | `.jpg` `.png` `.gif` `.bmp` `.tif` `.ico` など |
| アニメーション | GIF、WebP、APNG、AVIF |

- JPEG の EXIF 情報に従って、画像の向きを自動で補正します。
- 16bit グレースケールや CMYK の画像も表示できます。

## ダウンロード（exe 版）

Python がなくても使える exe 版を、GitHub の Releases で配布しています。

1. [最新のリリース](https://github.com/kujiracan/photo-viewer/releases/latest)を開き、「Assets」にある **`PhotoViewer-win64.zip`** をダウンロードします。
2. ダウンロードした ZIP を右クリックし、「すべて展開」で好きな場所に展開します。
3. 展開したフォルダの中にある `PhotoViewer.exe` を起動します。

- `PhotoViewer.exe` は、同じフォルダの `_internal` フォルダと一緒に置いたまま使ってください。exe だけを別の場所に移すと起動しません。
- 署名していない exe なので、初回の起動時に Windows SmartScreen の警告が出ることがあります。その場合は「詳細情報」→「実行」で起動できます。
- 画像を右クリックして「プログラムから開く」→「別のプログラムを選択」で `PhotoViewer.exe` を選ぶと、画像をダブルクリックで開けるようになります。
- 新しいバージョンに更新するときは、古いフォルダを削除してから新しい ZIP を展開してください。設定は `%APPDATA%\PhotoViewer\settings.ini` にあるので、更新しても引き継がれます。
- 動作環境は Windows 10 / 11（64bit）です。

## ソースから実行する

### 必要な環境

- Windows 10 / 11
- Python 3.9 以上（3.13 で動作を確認しています）

### インストール

```powershell
git clone https://github.com/kujiracan/photo-viewer.git
cd photo-viewer
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

### 使い方

```powershell
.venv\Scripts\python main.py                 # 起動だけする
.venv\Scripts\python main.py photo.avif      # ファイルを開く
.venv\Scripts\python main.py D:\Pictures     # フォルダを開く
```

## exe 化と配布

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

次の 2 つができます。

- `dist\PhotoViewer\PhotoViewer.exe`: アプリ本体。同じフォルダの `_internal` が必要です。
- `dist\PhotoViewer-win64.zip`: 配布用の ZIP（約 43 MB）

起動を速くするため、exe 1 つにまとめる形式ではなく、フォルダごと配る形式にしています。ZIP を受け取った人の使い方は、上の「ダウンロード（exe 版）」と同じです。

新しいバージョンを Releases に公開するときは、ビルドした ZIP を添付してリリースを作ります（例: `v1.1.0`）。

```powershell
gh release create v1.1.0 dist\PhotoViewer-win64.zip --title "Photo Viewer v1.1.0" --notes "変更内容"
```

## 操作方法

- ファイルを開くと、同じフォルダにある画像を前後に送って見られます。並び順はエクスプローラーと同じです。
- 起動後は Ctrl+O で開くか、ウィンドウに画像をドラッグ＆ドロップしても開けます。
- ウィンドウの位置・サイズ・最大化の状態と表示モードは閉じるときに保存され、次に起動したときに元に戻ります。保存先は設定ファイル `%APPDATA%\PhotoViewer\settings.ini` で、レジストリは使いません。このファイルを削除すると初期状態に戻ります。

| キー / マウス | 動作 |
|---|---|
| ← / → / マウスホイール | 前 / 次の画像（端まで行くと反対側に戻る） |
| Alt+← / Alt+→ / マウスのサイドボタン（戻る / 進む） | 前 / 次の画像 |
| チルトホイール（左 / 右） | 前 / 次の画像 |
| Home / End | 最初 / 最後の画像 |
| Ctrl+ホイール / `+` `-` | ズーム（Ctrl+ホイールはカーソル位置が中心） |
| `0` | 表示モード「ウィンドウに合わせる」 |
| `1` | 表示モード「実際のサイズ（100%）」 |
| ドラッグ | 表示位置を移動 |
| F11 / ダブルクリック | 全画面表示の切り替え |
| F5 | スライドショーの開始 / 停止（間隔はメニューで 2〜10 秒から選べます） |
| Esc | スライドショーや全画面表示を終了 |
| Space | アニメーションの一時停止 / 再生 |
| Ctrl+O | ファイルを開く |
| Ctrl+W | 終了 |

### 表示モード

「表示」メニューで、画像の表示のしかたを選べます。選んだモードは画像を送っても維持され、アプリを閉じるときに保存されます。

| モード | 内容 |
|---|---|
| 大きい画像のみ縮小（初期値） | ウィンドウより大きい画像だけを縮小する。小さい画像は 100% のまま |
| ウィンドウに合わせる（`0`） | 小さい画像も拡大して、ウィンドウいっぱいに表示する |
| 実際のサイズ（`1`） | 100% で表示する。大きい画像は中央を表示する |

ズーム操作で倍率を変えても、モードは変わりません。次の画像は、選んでいるモードで表示されます。

## しくみ

- 画像の読み込みは Pillow で行います。HEIC は [pillow-heif](https://github.com/bigcat88/pillow_heif)、JPEG XL は [pillow-jxl-plugin](https://github.com/Isotr0py/pillow-jpegxl-plugin) を使っています。
- 画面は PySide6 で作っています。
- 画像の読み込みは裏で行います。表示中の画像の前後 1 枚も先読みしておくので、画像送りが速くなります。
- 縮小表示のときは、高品質に縮小した画像を描き直して、ギザギザを抑えます。
- アニメーション全体の大きさが約 500MB を超える場合は、最初のフレームだけを表示します。

## ファイル構成

```
main.py                     起動処理
build.ps1                   exe のビルドと ZIP 作成
PhotoViewer.spec            PyInstaller の設定
tools/make_icon.py          アイコン（assets/icon.ico）の生成
photoviewer/
  formats.py                対応形式とプラグインの登録
  loader.py                 画像の読み込み（Pillow → QImage）
  cache.py                  裏での読み込みと先読みキャッシュ
  folder.py                 フォルダ内の画像一覧（エクスプローラーと同じ並び順）
  image_view.py             画像の表示、ズーム、アニメーション再生
  main_window.py            ウィンドウ、メニュー、キー操作、全画面、スライドショー
```
