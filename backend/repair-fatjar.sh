#!/bin/bash
# repair-fatjar.sh — 检测并修复损坏的 Spring Boot fat-jar。
#
# 场景：在 x64/其它机器上直接把整个项目目录 zip 打包(默认 DEFLATED 压缩)，
# 导致 fat-jar 内 BOOT-INF/lib/*.jar 嵌套依赖被压缩存储。Spring Boot 的
# loader 要求嵌套 jar 必须 STORED(不压缩)，压缩存储会报：
#   "It has been compressed and nested jar files must be stored without compression"
# 从而 java -jar 无法启动。
#
# 本脚本用系统自带的 jar 工具无损重打包为全 STORED 的合法 Boot 包
# (注意：不依赖 Maven、不依赖网络)。仅当检测到损坏时才重打。
#
# 用法：./repair-fatjar.sh <fatjar路径>
#   修复前会把原 jar 备份为 <fatjar>.broken.bak；修复后原地替换 <fatjar>。

set -u

JAR_PATH="${1:?用法: ./repair-fatjar.sh <fatjar路径>}"

# 转成绝对路径，避免后续 cd 到临时目录后相对路径失效。
case "$JAR_PATH" in
    /*) ;;
    *) JAR_PATH="$(pwd)/$JAR_PATH" ;;
esac

if ! command -v jar >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
    echo "[repair-fatjar] 需要 jar 与 python3，跳过自动修复。"
    exit 0
fi
if [ ! -f "$JAR_PATH" ]; then
    exit 0
fi

# 1) 检测：BOOT-INF/lib/ 下是否存在被压缩的嵌套 jar
NEEDS_REPAIR=$(python3 - "$JAR_PATH" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
bad = [n for n in z.namelist()
       if n.startswith('BOOT-INF/lib/') and n.endswith('.jar')
       and z.getinfo(n).compress_type != zipfile.ZIP_STORED]
print("1" if bad else "0")
PY
)

if [ "$NEEDS_REPAIR" != "1" ]; then
    # 正常 jar，无需处理
    exit 0
fi

echo "[repair-fatjar] 检测到 $JAR_PATH 的嵌套依赖被压缩，正在无损重打包为合法 Boot 包..."

# 2) 解压到临时目录
WORK="$(mktemp -d)"
if ! ( cd "$WORK" && jar -xf "$JAR_PATH" ); then
    echo "[repair-fatjar] 解压失败，跳过修复。"
    rm -rf "$WORK"
    exit 0
fi

# 3) 重打包（全 STORED，MANIFEST 第一项）
OUT="$JAR_PATH.repacked"
rm -f "$OUT"
# 注意：jar c0fM 语法兼容 JDK8。需要清单在最前，其余目录按序加入。
if ! ( cd "$WORK" && \
     jar c0fM "$OUT" -C "$WORK" META-INF/MANIFEST.MF \
        -C "$WORK" META-INF -C "$WORK" BOOT-INF -C "$WORK" org 2>/dev/null ); then
    echo "[repair-fatjar] 重打包失败，跳过修复。"
    rm -rf "$WORK"
    exit 0
fi
rm -rf "$WORK"

if [ -f "$OUT" ]; then
    cp "$JAR_PATH" "$JAR_PATH.broken.bak"
    mv "$OUT" "$JAR_PATH"
    echo "[repair-fatjar] 修复完成。原包备份为 $JAR_PATH.broken.bak"
    echo "[repair-fatjar] 提示：若你是在联网构建机上正常用 spring-boot-maven-plugin 打包，
    不会出现此问题；该修复仅在遇到压缩嵌套库时发生。"
else
    echo "[repair-fatjar] 重打包产物未生成，跳过。"
fi
exit 0
