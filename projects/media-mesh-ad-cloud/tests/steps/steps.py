"""この案件の 02-behavior/*.feature を実行するステップ定義。
`bdd/run.py` から読み込まれる。案件の実装(API/DB等)へ橋渡しする。

  python3 bdd/run.py --features projects/<案件>/02-behavior --steps projects/<案件>/tests/steps
"""
from gherkin_runner import given, when, then  # noqa: F401

# 例:
# @given(r'ユーザー "(?P<email>[^"]+)" が登録されている')
# def _(ctx, email):
#     ...
