#!/usr/bin/env bash
# ==============================================================================
# 启动前等待 external-controller 绑定的本机 IP 就绪
#
# 背景: 当 external-controller 绑定在特定网卡地址（如 Tailscale IP）上时，
#       tailscaled 等网络服务可能是系统级服务，用户级 mihomo.service 可能在它
#       分配到 IP 之前就启动，导致:
#         External controller listen error: bind: cannot assign requested address
#       此时代理端口正常，但 WebUI/API (9090) 永远不可用，需重启服务才能恢复。
#       本脚本在 ExecStart 前等待该 IP 出现，避免开机竞态。
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${WORKSPACE_DIR}/config/config.yaml"
TIMEOUT="${1:-60}"

# 从配置中读取 external-controller 的监听地址
ADDR=$(grep -E '^[[:space:]]*external-controller:' "${CONFIG_FILE}" 2>/dev/null \
    | head -n 1 | awk '{print $2}' | tr -d "'" | tr -d '"' || true)

if [ -z "${ADDR}" ]; then
    echo "[wait-controller-ip] 未配置 external-controller，跳过等待"
    exit 0
fi

# 去掉 IPv6 方括号与端口，仅保留主机部分
HOST="${ADDR%:*}"
HOST="${HOST#[}"
HOST="${HOST%]}"

case "${HOST}" in
    ''|0.0.0.0|::|127.0.0.1|localhost)
        echo "[wait-controller-ip] ${ADDR} 不依赖外部网卡，跳过等待"
        exit 0
        ;;
esac

if ! ip -o -4 addr show 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | grep -qx "${HOST}"; then
    echo "[wait-controller-ip] 等待本机地址 ${HOST} 就绪 (最多 ${TIMEOUT}s)..."
    for _ in $(seq 1 "${TIMEOUT}"); do
        if ip -o -4 addr show 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | grep -qx "${HOST}"; then
            echo "[wait-controller-ip] ${HOST} 已就绪"
            exit 0
        fi
        sleep 1
    done
    # 超时也放行: 保证代理本身可用；控制台需待地址出现后重启服务
    echo "[wait-controller-ip] 警告: ${TIMEOUT}s 内未等到 ${HOST}，继续启动 (控制台可能暂不可用)" >&2
    exit 0
fi

echo "[wait-controller-ip] ${HOST} 已就绪"
