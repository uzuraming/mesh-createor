# Firebase のエミュレータ（Firestore と Authentication）。手元の開発専用。
FROM node:22-trixie-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless \
 && rm -rf /var/lib/apt/lists/* \
 && npm install -g firebase-tools@15.38.0 \
 && npm cache clean --force
# エミュレータ本体（jar と画面）を先に取っておく。起動のたびに取りに行かない
RUN firebase setup:emulators:firestore && firebase setup:emulators:ui
WORKDIR /emulators
COPY firebase.json firestore.rules ./
# 止めるときに中身を /data へ書き出し、次の起動で読み込む（データを残す）
# 前回書き出したものがあれば読み込む。exec で firebase に停止の合図を直接届け、止めるときに書き出させる
# 書き出し先はボリュームの一段下にする（ボリュームの根元は消して作り直せないため）
CMD ["sh", "-c", "IMPORT=''; [ -f /data/export/firebase-export-metadata.json ] && IMPORT='--import /data/export'; exec firebase emulators:start --project ${PROJECT_ID} $IMPORT --export-on-exit /data/export"]
