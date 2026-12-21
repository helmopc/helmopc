#!/bin/bash
# arm64 rootfs 资产链（Apple Silicon 的 mac 桌面版用）——与 build-rootfs.sh 平行，产物进 dist-arm64/：
#   rootfs-ext4-<ver>-arm64.raw.gz / vmlinuz-<ver>-arm64 / initrd-<ver>-arm64.img / SHA256SUMS-<ver>-arm64.txt / vfkit
# 背景（2026-12-19 首次真机实证）：此前 CI 只构建 amd64 rootfs，macos 作业从同一份 vm-assets 裁剪——
#   随包 vmlinuz 是 amd64 bzImage，Apple Silicon（VZ 不能跨架构）根本不可引导。
# 用法：build-rootfs-arm64.sh [version]（缺省取 git describe/tag；CI 传 GITHUB_REF_NAME）
# 前置：docker + buildx（binfmt arm64 由本脚本装）、sudo loop mount、e2fsprogs、python3 + pip
set -euo pipefail
cd "$(dirname "$0")/../.."            # 仓库根
IMG=desktop/image
VER="${1:-${VM_VERSION:-$(git describe --tags --exact-match 2>/dev/null || git rev-parse --short HEAD)}}"
AVER="$VER-arm64"
OUT="$IMG/dist-arm64"
PY="${PYTHON_BIN:-python3}"
export HOME="${HOME:-/root}"

echo "[arm64] 0/7 binfmt arm64（qemu 用户态模拟；apt 层走镜像缓存）"
# binfmt 镜像按候选顺序试，每个候选先带超时 pull：BINFMT_IMAGE（本地/境内网络指镜像站）> Docker Hub > daocloud 镜像站。
# 2026-12-19 v0.9.10 实证：缺省走镜像站在 GitHub runner 上拉取失败（docker exit 125，11 秒即红 → macos 作业被跳过、
# Release 缺 dmg；v0.9.9 同一行是过的，属镜像站在境外的不稳定）。runner 直连 Docker Hub 才是稳的，镜像站只做兜底。
BINFMT_PULL_LOG=/tmp/loadn-arm64-binfmt.log
binfmt_ok=0
for img in "${BINFMT_IMAGE:-}" tonistiigi/binfmt docker.m.daocloud.io/tonistiigi/binfmt; do
  [ -n "$img" ] || continue
  echo "[arm64] binfmt 镜像候选：$img"
  if timeout "${BINFMT_PULL_TIMEOUT:-180}" docker pull -q "$img" >"$BINFMT_PULL_LOG" 2>&1 \
     && docker run --privileged --rm "$img" --install arm64 >>"$BINFMT_PULL_LOG" 2>&1; then
    binfmt_ok=1
    break
  fi
  echo "[arm64] binfmt 镜像不可用：$img —— $(tail -n 2 "$BINFMT_PULL_LOG" | tr '\n' ' ')"
done
[ "$binfmt_ok" = 1 ] || { echo "ABORT：binfmt 镜像全部不可用（BINFMT_IMAGE / Docker Hub / 镜像站）"; exit 125; }
docker buildx ls | grep -q "linux/arm64" || { echo "ABORT：buildx 无 linux/arm64"; exit 2; }

echo "[arm64] 1/7 payload aarch64（git archive HEAD + ui dist + aarch64 wheelhouse → VM 内 python3.11）"
PAY="$IMG/payload"
rm -rf "$PAY" /tmp/loadn-payload-stage; mkdir -p "$PAY/wheelhouse" /tmp/loadn-payload-stage
git archive HEAD | tar -x -C /tmp/loadn-payload-stage
rm -rf /tmp/loadn-payload-stage/ui/dist; cp -r ui/dist /tmp/loadn-payload-stage/ui/dist
if [ -n "${REUSE_WHEELHOUSE:-}" ] && [ -d "$REUSE_WHEELHOUSE" ]; then
  # 本地重建捷径（2026-12-21）：pip download aarch64 在会话网络下会卡死；已有完整 wheelhouse 时直接复用
  cp "$REUSE_WHEELHOUSE"/*.whl "$PAY/wheelhouse"/ && echo "[arm64] payload wheelhouse 复用 $REUSE_WHEELHOUSE（$(ls "$PAY/wheelhouse" | wc -l) 个）"
else
  "$PY" -m pip download -q -r requirements.prod.lock -d "$PAY/wheelhouse" \
    --python-version 3.11 --implementation cp \
    --platform manylinux2014_aarch64 --platform manylinux_2_17_aarch64 --platform manylinux_2_28_aarch64 --only-binary=:all:
fi
tar -czf "$PAY/release.tar.gz" -C /tmp/loadn-payload-stage .
echo "$VER" > "$PAY/VERSION"; rm -rf /tmp/loadn-payload-stage
echo "[arm64] payload: $(du -sh "$PAY" | cut -f1) wheels=$(ls "$PAY/wheelhouse" | wc -l)"

echo "[arm64] 2/7 Dockerfile.rootfs-arm64 与 Dockerfile.rootfs 同步校验（只允许内核包不同）"
if diff <(grep -vE '^\s*#' "$IMG/Dockerfile.rootfs" | sed 's/linux-image-cloud-amd64/KERNEL/') \
        <(grep -vE '^\s*#' "$IMG/Dockerfile.rootfs-arm64" | sed 's/linux-image-arm64/KERNEL/') >/dev/null; then
  echo "[arm64] Dockerfile 同步：ok"
else
  echo "ABORT：Dockerfile.rootfs-arm64 与 Dockerfile.rootfs 漂移（除内核包外还有差异）——先同步再构建"; exit 2
fi

echo "[arm64] 3/7 buildx --platform linux/arm64"
docker buildx build --platform linux/arm64 -f "$IMG/Dockerfile.rootfs-arm64" -t "loadn-vm-arm64:$AVER" --load "$IMG" 2>&1 | tail -n 3

echo "[arm64] 4/7 export + 提取启动件"
mkdir -p "$OUT"; rm -f "$OUT"/*"$AVER"* "$OUT/vfkit"
CID=$(docker create "loadn-vm-arm64:$AVER"); docker export "$CID" > "$OUT/rootfs-$AVER.tar"; docker rm "$CID" >/dev/null
docker run --rm --entrypoint bash "loadn-vm-arm64:$AVER" -c 'cat /boot/vmlinuz-*' > "$OUT/vmlinuz-$AVER"
docker run --rm --entrypoint bash "loadn-vm-arm64:$AVER" -c 'cat /boot/initrd.img-*' > "$OUT/initrd-$AVER.img"
file "$OUT/vmlinuz-$AVER" "$OUT/initrd-$AVER.img"

echo "[arm64] 5/7 内核未压缩化（VZ 只认未压缩 arm64 Image；debian arm64 已是裸 Image 时原样）"
"$PY" - "$OUT/vmlinuz-$AVER" "$OUT/vmlinuz-$AVER.image" <<'PYEOF'
import sys, zlib
src, dst = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read()
if len(d) > 64 and d[56:60] == b'ARM\x64':
    open(dst, 'wb').write(d); print(f"already uncompressed arm64 Image ({len(d)}B)"); sys.exit(0)
for i in range(len(d)):
    if d[i:i+3] != b'\x1f\x8b\x08':
        continue
    try:
        out = zlib.decompressobj(16 + 31).decompress(d[i:])
        if len(out) > 5_000_000 and out[56:60] == b'ARM\x64':
            open(dst, 'wb').write(out); print(f"gzip@{i} -> arm64 Image {len(out)}B"); sys.exit(0)
    except Exception:
        pass
print('ABORT：vmlinuz 既不是裸 arm64 Image 也没解出 arm64 Image'); sys.exit(1)
PYEOF
mv -f "$OUT/vmlinuz-$AVER.image" "$OUT/vmlinuz-$AVER"
file "$OUT/vmlinuz-$AVER" | grep -q "ARM64" || { echo "ABORT：vmlinuz 不是 ARM64 Image"; exit 2; }

echo "[arm64] 6/7 ext4 磁盘（${ROOTFS_SIZE_GB:-8}G 稀疏 + loop mount 灌 tar）"
IMGF="$OUT/rootfs-ext4-$AVER.raw"
rm -f "$IMGF" "$IMGF.gz"
truncate -s "${ROOTFS_SIZE_GB:-8}G" "$IMGF"
/usr/sbin/mkfs.ext4 -q -F -L loadn-root -E lazy_itable_init=0 "$IMGF"
MNT=$(mktemp -d)
sudo mount -o loop "$IMGF" "$MNT"
sudo tar -xf "$OUT/rootfs-$AVER.tar" -C "$MNT" --numeric-owner
sudo umount "$MNT" && rmdir "$MNT"
rm -f "$OUT/rootfs-$AVER.tar"
gzip -1 "$IMGF"

echo "[arm64] 7/7 vfkit + SHA256SUMS"
curl -fsSL -o "$OUT/vfkit" "${VFKIT_URL:-https://github.com/crc-org/vfkit/releases/download/v0.6.4/vfkit}" && chmod +x "$OUT/vfkit"
(cd "$OUT" && sha256sum "rootfs-ext4-$AVER.raw.gz" "vmlinuz-$AVER" "initrd-$AVER.img" > "SHA256SUMS-$AVER.txt")
ls -la "$OUT" | grep -E "$AVER|vfkit"
echo "[arm64] 完成：$OUT"
