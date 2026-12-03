# ADR-0001: クラウドは GCP（東京）、言語は Python、AI は Vertex AI の Gemini にする

- **Status**: 承認
- **日付**: 2026-12-03（原本の未決事項に「決定済み」と記載）
- **決定者**: 小林
- **スコープ**: 案件固有
- **関連**: NFR-08, NFR-13, RK-02, RK-04, RK-06

## Context（背景・課題）
- パネル10面までは、AI 利用料を除いて月数千円で動かしたい（NFR-08）
- 既存製品の映像処理（`media_processing.py`、`generate_message_mv.py`）は Python で、流用したい
- 機械からの問い合わせは5分おき×10台（月約8.6万回）で、普段のアクセスは少ない
- AI には短い文を返させるだけでよい

## Decision（決定）
GCP 東京リージョン（asia-northeast1）で、Python で組む。AI は Vertex AI の Gemini を使う。
主な部品は原本の「技術構成」のとおり：Cloud Run（最小インスタンス0）、Cloud Run jobs（ffmpeg）、
Cloud Tasks、Cloud Scheduler、Firestore、Cloud Storage（期限付き URL）、Firebase Authentication、
Secret Manager（機械の鍵）、Stripe Checkout、メール送信は SendGrid（2026-12-03 決定）、Cloud Logging/Monitoring と予算アラート。

## Consequences（結果・トレードオフ）
- 良い影響:
  - アクセスがないときはほぼ料金がかからず、10面まではほぼ無料枠に収まる見込み
  - 既存の映像処理をそのまま流用できる
- 悪い影響 / 受け入れるコスト:
  - Firestore は集計が苦手。再生記録を1件ずつ書くと書き込みの無料枠を超えうる（RK-04）→ まとめ書き・集計値保存で設計する
  - GCP にはメール送信機能がなく、外部サービス（SendGrid）が1つ増える
  - GCP は予算を超えても自動では止まらない → 予算アラートを必ず入れる
  - Cloud Run の最小インスタンス0は、最初のアクセスが遅くなる（コールドスタート）
- 見送った代替案とその理由:
  - Cloud SQL：常時料金がかかり、費用目標に合わない

## 横断性の判定（案件ADRの場合）
- [x] この決定は他案件にも当てはまる → 本丸へ昇格候補（knowledge/ADRへ）
  - 「少数の端末＋低頻度アクセスを月数千円で動かす GCP サーバーレス構成」と
    「Firestore の書き込み無料枠に対し、端末ログはまとめ書きする」は匿名化して本丸 knowledge へ上げられる。
    実際に費用が目標内に収まったことを確かめてから上げる
- [ ] この案件固有 → 本丸には上げない
