# AI朝刊（完全無料・iPhone専用アプリ風AIニュース要約）

毎朝 **6:30 ごろ** に最新のAIニュースを自動収集・日本語3行要約し、iPhoneのホーム画面から専用アプリのようにサクッと読める仕組みです。  
**GitHub Actions + GitHub Pages + Gemini API（無料枠）** のみで構成されており、**完全無料・PC電源オフでも自動更新**されます。

## 主な特徴
- **3分で読めるボリューム**：毎朝バランス重視で厳選5〜7件＋「今朝の30秒まとめ」
- **スマホ最適化UI**：3行要約・押さえどころ解説・カテゴリ絞り込み・読了プログレス・あとで読む保存・バックナンバー（直近30日）
- **iPhoneアプリ感覚**：ホーム画面に追加（PWA）でフルスクリーン起動、地下鉄など電波が弱い場所でも一度開いた記事はオフライン閲覧可能
- **ダークモード対応**：iPhoneの本体設定に自動追従（手動切替も可）

---

## 公開までのセットアップ手順（初回のみ・約5〜10分）

PCに専門ツールを入れなくても、**ブラウザだけ**で公開できます。

### ステップ1：無料の Gemini API キーを取得する
1. [Google AI Studio](https://aistudio.google.com/apikey) にGoogleアカウントでログイン
2. **「APIキーを作成（Create API key）」** をクリック
3. 表示されたキー（`AIza...`）をコピーして控えておく（※クレジットカード登録不要・無料枠で動作します）

### ステップ2：GitHub にリポジトリを作ってアップロードする
1. [GitHub](https://github.com/) にログインし、右上の **「+」→「New repository」** をクリック
2. Repository name に任意の名前（例：`ai-morning-news`）を入力し、**Public** を選んで **Create repository** をクリック  
   （※GitHub Pages無料プランで公開するため Public を選択します）
3. このフォルダ内のファイルをすべてアップロードします
   - **簡単な方法（おすすめ）**：[GitHub Desktop](https://desktop.github.com/) を使うと、隠しフォルダ（`.github`）も含めてワンクリックで丸ごとアップロードできます。
   - **ブラウザだけでアップロードする場合**：
     1. リポジトリ画面の **「uploading an existing file」** から `docs` フォルダ・`scripts` フォルダ・`README.md` をドラッグ＆ドロップして Commit
     2. Windowsでは `.github` フォルダがドラッグで抜けることがあるため、リポジトリ画面で **「Add file」→「Create new file」** を押し、ファイル名欄に `.github/workflows/daily-ai-news.yml` と入力して、このフォルダ内の `.github/workflows/daily-ai-news.yml` の中身を貼り付けて Commit してください。

### ステップ3：APIキーを GitHub Secrets に登録する
1. GitHub リポジトリの上部タブ **「Settings」** を開く
2. 左メニューの **「Secrets and variables」→「Actions」** をクリック
3. **「New repository secret」** をクリックして以下を登録
   - Name: `GEMINI_API_KEY`
   - Secret: ステップ1でコピーした API キー

### ステップ4：GitHub Pages を有効化する
1. 同じく **「Settings」** → 左メニューの **「Pages」** を開く
2. **Build and deployment** の Source を **「Deploy from a branch」** にする
3. Branch で **`main`**、フォルダで **`/docs`** を選択し、**「Save」** をクリック
4. 1〜2分待つと画面上部に公開URL（`https://<ユーザー名>.github.io/ai-morning-news/`）が表示されます

### ステップ5：初回テスト実行する
1. リポジトリ上部タブの **「Actions」** を開く
2. 左の **「Daily AI News Digest」** をクリック
3. 右側の **「Run workflow」→「Run workflow」** をクリック
4. 30秒〜1分ほどで緑のチェックマークになれば成功です！自動的に最新のAIニュースへ更新されます

### ステップ6：iPhone のホーム画面に追加する
1. ステップ4で発行されたURLを **iPhone の Safari** で開く
2. 画面下の **共有ボタン（四角に上矢印）** をタップ
3. **「ホーム画面に追加」** をタップ → 右上の **「追加」** をタップ
4. 完了！翌朝からはホーム画面の **「AI朝刊」** アイコンをタップするだけで最新記事を読めます

---

## カスタマイズ方法
- **ニュース取得元の追加・変更**：`scripts/feeds.json` のRSSリストを編集するだけ
- **更新時間の変更**：`.github/workflows/daily-ai-news.yml` の `cron: '15 21 * * *'` を変更（UTC表記のため、日本時間から9時間引いた時刻を指定）
- **記事数・トーン調整**：`scripts/fetch_and_summarize.py` の `TARGET_ARTICLE_COUNT` やプロンプト文を編集
