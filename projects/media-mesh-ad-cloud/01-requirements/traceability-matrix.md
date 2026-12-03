# トレーサビリティマトリクス / Traceability

> 課題 → 要求 → 要件 → feature → テスト の追跡関係を1枚で見る。
> 目的: 孤立要件（由来のない要件）と抜け（対応 feature/テストのない要件）を検出する。
> 2026-12-03 時点。段階1の feature（panel-management / ai-design / user-management）は作成済みで、
> `bdd/run.py` で 53 シナリオが通る。それ以外の feature は段階2以降で作る。

| 課題ID | 要求ID | 機能要件ID | 非機能要件ID | feature | テスト/シナリオ | 状態 |
|--------|--------|------------|--------------|---------|------------------|------|
| IS-04 | RQ-01 | FR-101〜104 | — | panel-management.feature | 17 シナリオ（@F1） | 実装 |
| IS-01, IS-06 | RQ-02 | FR-201〜208 | NFR-03, 11, 12 | ai-design.feature | 29 シナリオ（@F2）＋ src/tests/test_renderer.py | 実装 |
| IS-01, IS-02 | RQ-03 | FR-301〜306 | NFR-02 | slots-and-schedule.feature | 未作成 | ドラフト |
| IS-02, IS-06 | RQ-04 | FR-401〜405 | NFR-04, 05 | qr-application.feature | 未作成 | ドラフト |
| IS-02 | RQ-05 | FR-501〜504 | — | payment.feature | 未作成 | ドラフト |
| IS-05 | RQ-06 | FR-601〜607, FR-305 | NFR-02, 07 | moderation.feature | 未作成 | ドラフト |
| IS-02, IS-07 | RQ-07 | FR-701〜703 | — | exclusion-rules.feature | 未作成 | ドラフト |
| IS-03 | RQ-08 | FR-801〜805, FR-M04 | NFR-14 | play-log-and-reports.feature | 未作成 | ドラフト |
| IS-02 | RQ-09 | FR-901〜903 | — | location-fee.feature | 未作成 | ドラフト |
| IS-08, IS-05 | RQ-10 | FR-1001〜1004 | NFR-05, 07 | user-management.feature | 7 シナリオ（@F10、段階1分） | 一部実装（ZIGEN のみ） |
| IS-04 | RQ-11 | FR-1101〜1107, FR-M01〜M05 | NFR-01, 02, 09, 10, 14 | device-sync.feature | 未作成 | ドラフト |
| IS-05 | RQ-12 | FR-1201〜1203 | — | ai-design.feature（FR-1201）、legal-compliance.feature | 5 シナリオ（@FR-1201） | 一部実装（区分のみ） |
| IS-02 | RQ-13 | — | NFR-08 | （手動計測：費用試算と請求額） | 未作成 | ドラフト |
| IS-05 | RQ-14 | FR-1204 | NFR-06 | legal-compliance.feature | 未作成 | ドラフト |
| IS-05 | RQ-15 | FR-406, FR-504 | — | qr-application.feature, payment.feature | 未作成 | ドラフト |
| — | — | — | NFR-13 | （コードレビュー） | 未作成 | ドラフト |

> NFR-13（流用元の版の記録）は要求ではなく RK-02（版の取り違え）の対策から来ている。孤立ではない。

## 抜け・孤立チェック
- [x] すべての要求に、対応する機能要件 or 非機能要件がある（RQ-01〜RQ-15）
- [ ] すべての機能要件に、対応する feature がある（段階1分は作成済み。残りは段階2以降）
- [x] すべての feature シナリオに、対応するテストがある（作成済みの3 feature）
- [x] 由来（課題/要求）のない要件が無い（NFR-13 はリスク由来）

## カバレッジサマリ
| 指標 | 値 |
|------|-----|
| 要求 → 要件 カバー率 | 15 / 15 |
| 機能要件 → feature カバー率 | 3 / 12 feature（段階1分。FR-1201 は ai-design.feature で検証） |
| feature → テスト カバー率 | 53 / 53 シナリオ（すべてステップ定義あり・緑） |
