# language: ja
@F10 @段階1
機能: 利用者管理（段階1：ZIGEN のみ）
  段階1では ZIGEN（運営）のアカウントだけを作れる。誰がいつ何をしたかを残す。

  背景:
    前提 ZIGEN の管理者 "admin@example.com" がログインしている

  @FR-1001 @正常系
  シナリオ: ZIGEN のアカウントを追加できる
    もし "sato@example.com" を名前 "佐藤" で ZIGEN として追加する
    ならば "sato@example.com" は ZIGEN として登録されている
    かつ 操作記録に "user.create" が残る

  @FR-1001 @異常系
  シナリオアウトライン: 段階1では設置先・広告主のアカウントは作れない
    もし "x@example.com" を名前 "X" で "<役割>" として追加する
    ならば 追加できず "role" に理由が示される

    例:
      | 役割       |
      | site       |
      | advertiser |

  @FR-1001 @異常系
  シナリオ: 同じメールアドレスは2回登録できない
    もし "ADMIN@example.com" を名前 "重複" で ZIGEN として追加する
    ならば 追加できず "email" に理由が示される

  @FR-1001 @NFR-05 @異常系
  シナリオ: 止めたアカウントは操作できない
    前提 "sato@example.com" を名前 "佐藤" で ZIGEN として追加してある
    もし "sato@example.com" のアカウントを止める
    ならば "sato@example.com" ではパネルを登録できない
    かつ 操作記録に "user.deactivate" が残る

  @FR-1001 @境界
  シナリオ: 自分自身は止められない
    もし "admin@example.com" のアカウントを止める
    ならば 止められず "active" に理由が示される

  @FR-1003 @NFR-07 @正常系
  シナリオ: 操作記録には誰がいつ何をしたかが残り、消す手段はない
    前提 設置先 "テスト商店街" が登録されている
    ならば 操作記録の "site.create" には操作した人 "admin@example.com" と時刻が入っている
    かつ 操作記録には追記と参照の手段しかない
