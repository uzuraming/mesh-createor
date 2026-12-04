# Media Mesh 広告配信クラウド（段階1＋QR 申込）

段階1で作るもの：**F1 パネル管理、F2 AI の表示づくり、F10 利用者管理（ZIGEN のみ）**。
段階3から先に、**QR 申込と支払い（F4・F5）**を仮置きの値で作った（ADR-0004、下の「QR 申込」）。
AI で作った動画をダウンロードし、既存製品の「プログラムアップロード」から登録して流す。
機械がクラウドへ取りに行く仕組みは段階2で入れる。

## 構成

```
mmcloud/
├── domain/      業務の決まり（標準ライブラリだけ。Gherkin と単体テストはここを叩く）
│   ├── panels.py     F1 パネル登録・状態一覧・連絡なし検知
│   ├── design.py     F2 AI 案3つ・型だけの案・手直し・書き出し・持ち込み素材
│   ├── users.py      F10 アカウント・権限・操作記録
│   ├── applications.py F4・F5 QR 申込・日付の押さえ・承認／差し戻し・毎日の処理
│   ├── templates.py  絵柄の型（11種＋JSON を置けば追加）
│   ├── text_rules.py 1行目6文字・2行目7文字・帯
│   └── ports.py      外のサービスとの差し替え口
├── adapters/    外のサービスの実装
│   ├── gcp.py        Firestore、Cloud Storage
│   ├── gemini.py     Vertex AI の Gemini
│   ├── auth.py       Firebase Authentication（本番）／開発用ログイン
│   ├── renderer.py   Pillow + ffmpeg でドット数どおりに書き出す
│   ├── mailer.py     SendGrid（Web API v3）／ログに出すだけ
│   ├── payments.py   Stripe Checkout（カードの仮押さえ）／テスト用の支払い画面
│   └── memory.py     手元・テスト用の代わり
├── web/         管理画面（Flask）と QR 申込画面（apply.py、templates/apply/）。見た目は ZIGEN のデザインシステム（static/zigen/、ADR-0003）
├── config.py    環境変数から部品を組み立てる（一覧は先頭の表）
├── wsgi.py      Cloud Run の入口
└── cli.py       最初の管理者を作るコマンド
compose.yaml     手元で本番に近い構成を動かす（エミュレータと偽物）
dev/emulators/   Firestore と Firebase Authentication のエミュレータ
```

## docker compose で動かす（おすすめ）

外のサービスをエミュレータと偽物に置き換え、本番と同じコードの道筋で動かす。データは残る。

```bash
cd projects/media-mesh-ad-cloud/src
docker compose up --build
```

| 開くところ | 中身 |
|---|---|
| http://localhost:8000 | 管理画面。`admin@example.com` / `password` でログイン |
| http://localhost:4000 | エミュレータの画面。Firestore の中身と Firebase のアカウント |
| http://localhost:3000 | 偽の SendGrid に届いたメール |

| 本番 | compose での代わり |
|---|---|
| Firestore、Firebase Authentication | Firebase のエミュレータ（`dev/emulators`） |
| Cloud Storage | fake-gcs-server |
| SendGrid | sendgrid-mock |
| Cloud Scheduler | 5分ごとに連絡なしの確認と、申込の毎日の処理を呼ぶだけのコンテナ |
| Gemini | 代わりはない。決まった案を返す偽物（`MMCLOUD_AI=fake`） |
| Stripe | キーがなければ「テスト用の支払い画面」（`MMCLOUD_PAYMENT=fake`）。本物のテストモードは `MMCLOUD_PAYMENT=stripe STRIPE_API_KEY=sk_test_... docker compose --profile stripe up`（Stripe CLI が通知を転送する） |

- データを消して最初からやり直す: `docker compose down -v`
- Firestore のデータは、エミュレータを止めるときに書き出して次の起動で読み込む。`docker compose kill` で止めると書き出されない
- Docker Hub の取得回数制限（429）に当たったら、`mirror.gcr.io/library/python:3.13-slim` のように
  Google のミラーから取って `docker tag` で元の名前を付ける
- 本番の設定（`MMCLOUD_ENV=production`）では、エミュレータ向けの環境変数が残っていると起動しない

## QR 申込（F4・F5、仮置き）

1. 管理画面の「パネル」→ 各行の「QR」で発行する。PNG と印刷用の SVG を保存できる。作り直すと前の QR は使えない
2. スマホで QR を読むと `/q/<token>` → そのパネルの申込ページ。ログインはいらない
3. 種類（お店の告知 7日／個人・非営利 1日。お祝いなど）と文 → AI の案3つから選ぶ → 空いている日を選ぶ → メールと同意 → カードで支払う
   - 支払いは**仮押さえ**。承認すると確定し、差し戻すと請求しない（FR-502）
   - 支払い画面に進むと、支払い画面の期限（35分）までその日を押さえる。ほかの人はその間その日を選べない
4. 支払いが済むと、AI が内容を確かめる（悪口、他人の名前、個人情報、性的な内容、政治・宗教、競合）。
   競合は「設置先」の画面に書いた「競合として扱う店・業種」で判断する。AI が失敗しても受け付け、毎日の処理で確かめ直す
5. 管理画面の「申込」（承認待ちの数と AI の指摘が出る）で内容を見て、承認か差し戻し（理由を選ぶ）。決めるのは人（FR-602）
   - 承認すると、パネルのドット数で表示物ができる（「表示物」からダウンロードして既存製品で流す）
6. 状態が変わるたびに申込者へメール（受け付け／承認／表示開始／差し戻し／日が埋まった）

申込ページには「テスト中」の帯が出る。特商法の表記などは JSON を `MMCLOUD_LEGAL_FILE` で渡す
（キー: `seller` `representative` `address` `phone` `email` `price_note` `payment_timing` `delivery` `refund` `content_rules`）。
**本番でこの JSON がないと申込ページは閉じたまま**になる。

毎日の処理 `POST /tasks/daily`（`X-Task-Token`）が、送れなかったメールの送り直し、表示中・終了への切り替え、
メールアドレスの消去を行う。何度呼んでも同じ結果になる。

### Stripe の準備（本番）
- 制限付きキー（Checkout Sessions と PaymentIntents の書き込み）を作り、Secret Manager の `mmcloud-stripe-secret-key` に入れる
- Webhook のあて先 `https://<URL>/webhooks/stripe`、イベントは `checkout.session.completed`。署名の鍵を `mmcloud-stripe-webhook-secret` に入れる
- 通知が届かなくても、申込者が戻ってきたときにも支払いを確かめる

## 画面のデザイン

ZIGEN のデザインシステムをそのまま使う（ADR-0003）。ダークが基本で、右上のボタンでライトに切り替わる。

- `mmcloud/web/static/zigen/`：デザインシステムから写した `bundle.css`・`bundle.js`・`tokens.json`（手で直さない）と、
  `tokens.json` から作る `tokens.css`
- デザインシステムが更新されたら、3つのファイルを差し替えて `python3 mmcloud/web/static/zigen/build_tokens.py` を流す
- `mmcloud/web/static/style.css` は並べ方だけ。色・余白・角丸はトークン（`var(--…)`）だけを使う
- 主操作（オレンジのボタン）は1画面に1つ。ボタンの文言は動詞で終える。状態は色だけでなくアイコンと文言で出す

## 手元で動かす（Docker なし）

ffmpeg と日本語フォント（IPAゴシックなど）が要る。外のサービスは使わず、データはメモリに置く（止めると消える）。

```bash
cd projects/media-mesh-ad-cloud/src
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
MMCLOUD_DEV_ADMIN=you@example.com flask --app mmcloud.wsgi run --debug
# → http://127.0.0.1:5000/ を開き、you@example.com でログイン
```

AI は代わりの部品で決まった案を返す。本物の Gemini を試すなら、GCP にログインした状態で
`MMCLOUD_AI=gemini GOOGLE_CLOUD_PROJECT=<プロジェクト>` を足す。

## テスト

```bash
# 振る舞い（Gherkin、標準ライブラリだけ。CI でも走る）
python3 bdd/run.py --features projects/media-mesh-ad-cloud/02-behavior \
                   --steps projects/media-mesh-ad-cloud/tests/steps
# 単体テスト（書き出しは Pillow+ffmpeg、画面は Flask が無ければ飛ばす）
cd projects/media-mesh-ad-cloud/src && python3 -m unittest discover -s tests -t .
```

## GCP へのデプロイ（まだ実際には流していない手順）

> この手順は、このリポジトリの作業環境から GCP にログインできないため、実際には試していない。
> 初回は1行ずつ確かめながら進めること。

```bash
PROJECT=<プロジェクト ID>
REGION=asia-northeast1
gcloud config set project $PROJECT
gcloud services enable run.googleapis.com firestore.googleapis.com storage.googleapis.com \
  aiplatform.googleapis.com secretmanager.googleapis.com cloudscheduler.googleapis.com \
  artifactregistry.googleapis.com cloudbuild.googleapis.com identitytoolkit.googleapis.com

# Firestore（ネイティブモード）とバケット
gcloud firestore databases create --location=$REGION
gcloud storage buckets create gs://$PROJECT-media --location=$REGION --uniform-bucket-level-access

# サービスアカウント（Cloud Run が使う）
gcloud iam service-accounts create mmcloud-run
SA=mmcloud-run@$PROJECT.iam.gserviceaccount.com
for role in roles/datastore.user roles/aiplatform.user roles/firebaseauth.admin; do
  gcloud projects add-iam-policy-binding $PROJECT --member=serviceAccount:$SA --role=$role
done
gcloud storage buckets add-iam-policy-binding gs://$PROJECT-media \
  --member=serviceAccount:$SA --role=roles/storage.objectAdmin

# 秘匿値は Secret Manager へ（値は画面に出さない）
python3 -c "import secrets;print(secrets.token_hex(32))" | gcloud secrets create mmcloud-secret-key --data-file=-
python3 -c "import secrets;print(secrets.token_hex(32))" | gcloud secrets create mmcloud-task-token --data-file=-
# SendGrid の API キー（権限は Mail Send だけにして発行する）
printf '%s' '<SendGrid の API キー>' | gcloud secrets create mmcloud-sendgrid-api-key --data-file=-
for s in mmcloud-secret-key mmcloud-task-token mmcloud-sendgrid-api-key; do
  gcloud secrets add-iam-policy-binding $s --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor
done

# デプロイ（最小インスタンス0）
gcloud run deploy mmcloud --source . --region=$REGION --service-account=$SA \
  --min-instances=0 --max-instances=2 --memory=1Gi --cpu=1 --allow-unauthenticated \
  --set-env-vars=MMCLOUD_ENV=production,MMCLOUD_STORE=gcp,MMCLOUD_AI=gemini,MMCLOUD_AUTH=firebase,MMCLOUD_MAIL=sendgrid,GOOGLE_CLOUD_PROJECT=$PROJECT,MMCLOUD_BUCKET=$PROJECT-media,FIREBASE_API_KEY=<Webアプリのキー>,FIREBASE_AUTH_DOMAIN=$PROJECT.firebaseapp.com,MAIL_FROM=<SendGrid で認証済みの送信元アドレス> \
  --set-secrets=MMCLOUD_SECRET_KEY=mmcloud-secret-key:latest,MMCLOUD_TASK_TOKEN=mmcloud-task-token:latest,SENDGRID_API_KEY=mmcloud-sendgrid-api-key:latest

# SendGrid 側の準備: 送信元のドメイン認証（Domain Authentication）か、単一送信元の認証を済ませておく

# 最初の管理者（Firestore に書く）
MMCLOUD_STORE=gcp MMCLOUD_BUCKET=$PROJECT-media GOOGLE_CLOUD_PROJECT=$PROJECT \
  python -m mmcloud.cli create-admin --email <メール> --name <名前>
# 同じメールアドレスのアカウントを Firebase Authentication（メール/パスワード）に作る

# QR 申込を開くとき（特商法の表記などの JSON を用意してから）
#   printf '%s' '<sk_... または rk_...>' | gcloud secrets create mmcloud-stripe-secret-key --data-file=-
#   printf '%s' '<whsec_...>' | gcloud secrets create mmcloud-stripe-webhook-secret --data-file=-
#   （それぞれ secretAccessor を $SA に付け、デプロイに
#    --set-env-vars=MMCLOUD_PAYMENT=stripe,MMCLOUD_PUBLIC_URL=<公開URL>,MMCLOUD_LEGAL_FILE=<JSON の置き場>
#    --set-secrets=STRIPE_SECRET_KEY=mmcloud-stripe-secret-key:latest,STRIPE_WEBHOOK_SECRET=mmcloud-stripe-webhook-secret:latest を足す）
# 申込の毎日の処理を日本時間 0:05 に
#   gcloud scheduler jobs create http mmcloud-daily --location=$REGION --schedule='5 0 * * *' \
#     --time-zone=Asia/Tokyo --uri=$URL/tasks/daily --http-method=POST \
#     --headers=X-Task-Token=$(gcloud secrets versions access latest --secret=mmcloud-task-token)

# 連絡なしの確認を5分ごとに（段階2で機械が問い合わせ始めてから意味を持つ）
URL=$(gcloud run services describe mmcloud --region=$REGION --format='value(status.url)')
gcloud scheduler jobs create http mmcloud-check-silent --location=$REGION --schedule='*/5 * * * *' \
  --uri=$URL/tasks/check-silent --http-method=POST \
  --headers=X-Task-Token=$(gcloud secrets versions access latest --secret=mmcloud-task-token)

# Firestore のルール（クライアントからは触らせない）
firebase deploy --only firestore:rules   # または コンソールで firestore.rules を貼る

# 予算アラート（必ず入れる。GCP は自動では止まらない）
gcloud billing budgets create --billing-account=<請求先アカウント> --display-name=mmcloud \
  --budget-amount=5000JPY --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0
```

予算額の 5,000円は仮置き（Q-21「月数千円の上限」が決まったら直す）。

## 決まっていないことの仮置き

| 何 | 今の値 | 変える場所 | 質問 |
|---|---|---|---|
| 連絡なしの閾値 | 15分 | MMCLOUD_SILENT_MINUTES | Q-15 |
| 持ち込み素材 | png/jpg/gif/webp/mp4/mov/webm、50MB まで | domain/design.py | Q-20 |
| 動画の画素形式 | 偶数ドットは yuv420p、奇数は yuv444p | MMCLOUD_VIDEO_PIX_FMT | 既存製品の形式に合わせる |
| 表示1本の秒数 | 10秒（3〜60秒） | 画面で選ぶ | — |
| QR 申込の料金 | お店の告知 3,000円（7日）／個人・非営利 1,000円（1日） | MMCLOUD_QR_PRICE_NOTICE / _PERSONAL | Q-12 |
| 1日に受ける申込 | パネルごとに1件（F3 ができるまでの代わり） | MMCLOUD_QR_DAILY_CAPACITY | F3 |
| 差し戻しの理由 | 4つ | domain/applications.py `REJECT_REASONS` | Q-10 |
| 競合を挙げたときの扱い | 承認画面で知らせるだけ（受付は止めない） | domain/applications.py `_check` | Q-31 |
| 個人のお祝いの相手の名前 | 下の名前・愛称だけなら AI は挙げない | adapters/gemini.py `CHECK_PROMPT` | FR-601 |
| 個人・非営利の帯（空のとき） | 「Media Mesh」 | domain/applications.py `QrSettings` | — |
| 内容の基準・特商法の表記・返金の決まり | 【未定】の表示 | MMCLOUD_LEGAL_FILE | Q-06・Q-10・Q-23 |

回答で決まった値（`00-intake/open-questions.md` の D-03〜D-08）: 3日後から60日先まで選べる（MMCLOUD_QR_LEAD_DAYS）、メールアドレスは表示が終わって30日で消す（MMCLOUD_QR_RETENTION_DAYS）、AI の作り直しは管理画面5回・QR 申込3回、連続投稿は同じ端末から1時間に5件、支払いの間は日付を支払い画面の期限（35分）まで押さえる、お祝いなどは区分「個人・非営利」、QR の申込は AI が確かめてから ZIGEN が判定する。
| 前段のプロキシを信じるか | 信じない | MMCLOUD_TRUST_PROXY | Cloud Run で確かめる |
