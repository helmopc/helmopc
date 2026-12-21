FROM python:3.12-slim

# helmopc 引擎镜像：无头跑 agent 任务的干净环境（v0.9.17 修：此前只 COPY 了 loadn 兼容壳、漏了 helmopc 本体，镜像装不出引擎）
#   docker build -t helmopc .
#   docker run --rm -v "$PWD:/ws" -w /ws \
#     -e ANTHROPIC_BASE_URL -e ANTHROPIC_AUTH_TOKEN \
#     helmopc -p --dangerously-skip-permissions "任务描述"
RUN apt-get update && apt-get install -y --no-install-recommends \
      ripgrep git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /ws
COPY pyproject.toml README.md LICENSE ./
COPY helmopc ./helmopc
COPY loadn ./loadn            # 兼容壳（import loadn 别名，v1.0 移除）
RUN pip install --no-cache-dir .

# 工具链齐备的镜像里默认开 bypass（容器本身就是边界）；密钥经 env 注入
ENTRYPOINT ["helmopc"]
CMD ["--help"]
