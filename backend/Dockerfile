# --- KataGo を Eigen(CPU) バックエンドでソースビルド(arm64/amd64 両対応) ---
FROM debian:bookworm-slim AS katago-build

RUN apt-get update && apt-get install -y --no-install-recommends \
    git cmake g++ make libzip-dev zlib1g-dev libeigen3-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ARG KATAGO_VERSION=v1.15.3
RUN git clone --depth 1 --branch ${KATAGO_VERSION} \
    https://github.com/lightvector/KataGo.git /katago-src
WORKDIR /katago-src/cpp
RUN cmake . -DUSE_BACKEND=EIGEN -DCMAKE_BUILD_TYPE=Release \
    && make -j"$(nproc)" katago

# --- ランタイム ---
# katago-build ステージ(bookworm)とライブラリを揃えるため bookworm に固定
FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    libzip4 zlib1g curl unzip ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=katago-build /katago-src/cpp/katago /usr/local/bin/katago

# CPU で実用速度が出る小型ネット(b10c128)。より強くしたい場合は
# https://katagotraining.org/networks/ の b18c384nbt に差し替え可
ARG MODEL_URL=https://katagoarchive.org/g170/neuralnets/g170e-b10c128-s1141046784-d204142634.bin.gz
RUN mkdir -p /app/katago && curl -fsSL "$MODEL_URL" -o /app/katago/model.bin.gz \
    && test -s /app/katago/model.bin.gz

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY katago/analysis.cfg ./katago/analysis.cfg
COPY scripts ./scripts
# 同梱の問題データセット(初回起動時に空 DB へ取り込まれる)
COPY data ./data

ENV DB_PATH=/data/gogo.db
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
