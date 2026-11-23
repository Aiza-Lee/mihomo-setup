#!/usr/bin/env bash
# ==============================================================================
# 应用本地 custom-rules.yaml 到当前 config.yaml 并平滑重启 Mihomo
# 用法: ./scripts/apply-custom-rules.sh
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${WORKSPACE_DIR}/config/config.yaml"
PROVIDER_FILE="${WORKSPACE_DIR}/config/providers/my-subscription.yaml"
CUSTOM_RULES_FILE="${WORKSPACE_DIR}/config/custom-rules.yaml"
BACKUP_FILE="${CONFIG_FILE}.bak.$(date +%Y%m%d%H%M%S)"

if [ ! -f "${CONFIG_FILE}" ]; then
    echo "错误: 未找到 ${CONFIG_FILE}" >&2
    exit 1
fi

if [ ! -f "${CUSTOM_RULES_FILE}" ]; then
    echo "错误: 未找到 ${CUSTOM_RULES_FILE}" >&2
    exit 1
fi

cp -f "${CONFIG_FILE}" "${BACKUP_FILE}"
echo "[OK] 已备份当前配置至: ${BACKUP_FILE}"

SUB_SRC="${PROVIDER_FILE}"
if [ ! -f "${SUB_SRC}" ]; then
    SUB_SRC="${BACKUP_FILE}"
fi

python3 "${SCRIPT_DIR}/merge-config.py" \
    --sub "${SUB_SRC}" \
    --config "${CONFIG_FILE}" \
    --custom "${CUSTOM_RULES_FILE}"

echo "正在校验新配置语法完整性..."
if ! "${WORKSPACE_DIR}/bin/mihomo" -t -d "${WORKSPACE_DIR}/config" -f "${CONFIG_FILE}" >/dev/null; then
    echo "错误: 合并自定义规则后语法校验失败，正在自动还原备份..." >&2
    cp -f "${BACKUP_FILE}" "${CONFIG_FILE}"
    exit 1
fi
echo "[OK] 语法校验通过！"

if systemctl --user is-active --quiet mihomo.service 2>/dev/null || pgrep -f "${WORKSPACE_DIR}/bin/mihomo" >/dev/null 2>&1; then
    "${SCRIPT_DIR}/restart.sh"
fi
