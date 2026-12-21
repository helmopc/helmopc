#!/usr/bin/env bash
# 桌面产件门：dmg/msi 必须在位，不在位把证据抬进 annotations 后红。
# 用法（仓库根执行）：bash desktop/image/bundle-gate.sh mac|win
#
# 2026-12-17 开源项目自检定谳（v0.7.101 Release 资产为 0 的根因，两处都是确定性缺陷）：
#  1) desktop/shell 是 cargo 工作区根（Cargo.toml: members = core, src-tauri），产物落在
#     desktop/shell/target/<triple>/release/bundle/；此前门与上传都盯 src-tauri/target/
#     ——干净检出里那个目录不存在，壳编成功产件也永远「不在位」（mac「无 bundle 目录」同因）。
#  2) GitHub 的 `shell: bash` 默认带 -eo pipefail：失败分支里 grep 无命中即 rc=1，脚本在
#     cat gate.txt / ::error:: 之前就被杀，诊断从未到达 annotations（v0.7.101 实证 0 条 NO_MSI）。
# 因此本脚本开头显式关掉 -e/pipefail；路径按工作区根写死，cargo metadata 另行打印作证据。
set +e
set +o pipefail

os="${1:-}"
case "$os" in
  mac) TRIPLE=aarch64-apple-darwin; EXT=dmg; TITLE=NO_DMG ;;
  win) TRIPLE=x86_64-pc-windows-msvc; EXT=msi; TITLE=NO_MSI ;;
  *) echo "usage: $0 mac|win" >&2; exit 2 ;;
esac
BUNDLE_DIR="desktop/shell/target/$TRIPLE/release/bundle"
LOG="desktop/shell/build.log"
strip_ansi() { sed -E 's/\x1b\[[0-9;]*[A-Za-z]//g'; }

echo "--- cargo metadata target_directory ---"
(cd desktop/shell/src-tauri 2>/dev/null && cargo metadata --format-version 1 --no-deps 2>/dev/null \
   | grep -o '"target_directory":"[^"]*"' | head -1) || echo "(cargo metadata 不可用)"
echo "--- ls $BUNDLE_DIR ---"
ls -la "$BUNDLE_DIR" 2>&1 | head -20

if compgen -G "$BUNDLE_DIR/$EXT/*.$EXT" > /dev/null; then
  echo "OK：$BUNDLE_DIR/$EXT/ 下有 *.$EXT"
  ls -la "$BUNDLE_DIR/$EXT"
  # 2026-12-22（v0.9.20 实证）：壳 tauri.conf.json 的占位版本 0.1.0 原样进了文件名 HelmOPC_0.1.0_* 与
  # msi 的 ProductVersion——文档写 HelmOPC_<ver>_*，MSI 同版本号也不触发升级。tag 触发时产物文件名必须含版本号。
  VER="${DESK_TAG#v}"; [ -z "$VER" ] && VER="${GITHUB_REF_NAME#v}"
  if [[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+ ]]; then
    if ls "$BUNDLE_DIR/$EXT"/*."$EXT" | grep -q "_${VER}[._]"; then
      echo "OK：产物文件名含 tag 版本号 $VER"
    else
      echo "::error title=WRONG_VERSION::产物文件名不含 tag 版本号 $VER（实际：$(ls "$BUNDLE_DIR/$EXT" | tr "\n" " ")）"
      exit 1
    fi
  fi
  exit 0
fi

{
  echo "$TITLE：$BUNDLE_DIR/$EXT 下无 *.$EXT（退出码/错误行通常在 build.log 尾）"
  echo "--- build.log 尾 20 行 ---"; tail -20 "$LOG" 2>&1 | strip_ansi | cut -c1-300
  echo "--- build.log bundle/skip/warn/error 行 ---"
  grep -n -i -E 'bundl|skip|warn|\berror\b|failed|panicked|symlink|LGHT|ICE[0-9]' "$LOG" 2>&1 \
    | strip_ansi | tail -15 | cut -c1-300
  echo "--- find *.$EXT ---"; find desktop/shell -name "*.$EXT" -not -path '*/node_modules/*' 2>/dev/null | head -10
  echo "--- ls desktop/shell/target 顶层 ---"; ls desktop/shell/target 2>&1 | head -10
} > /tmp/gate.txt 2>&1
# 证据抬进 annotations（匿名 API 可读）：每行一条 ::error::，只抬前 10 行（超出被 GitHub 截掉）；
# 行内的 "::" 换成 ":"，免得被工作流命令解析器当成属性分隔符
head -10 /tmp/gate.txt | while IFS= read -r line; do
  line="${line//::/:}"
  echo "::error title=$TITLE::$line"
done
cat /tmp/gate.txt
exit 1
