#!/usr/bin/env python3
"""
电池守护 v2 — Apple Silicon M4 专用
逻辑：插电时
  - 电量 >= 上限 → 强制放电（CHIE=08），让电池自然降到下限
  - 电量 <= 下限 → 恢复正常（CHIE=00 + CHTE=00000000），开始充电
每 60 秒检查一次

依赖：smc @ /usr/local/bin/smc
权限：visudo NOPASSWD 配置在 /etc/sudoers.d/battery-guard
"""

import subprocess
import time
from datetime import datetime

SMC = "/usr/local/bin/smc"
CHECK_INTERVAL = 60

# ====== 阈值（改这里就行）======
LOW  = 30   # 低于此值 → 开充
HIGH = 90   # 高于此值 → 放电
# =================================

# SMC 命令
DISCHARGE_ON  = ["sudo", SMC, "-k", "CHIE", "-w", "08"]
DISCHARGE_OFF = ["sudo", SMC, "-k", "CHIE", "-w", "00"]
CHARGE_ON     = ["sudo", SMC, "-k", "CHTE", "-w", "00000000"]

discharging = None  # None=未知, True=放电中, False=正常


def get_battery_pct():
    r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5)
    for line in r.stdout.splitlines():
        # MUST check for "%" — "Battery" also matches "Now drawing from 'Battery Power'" line
        if "%" in line and ("InternalBattery" in line or "Battery" in line):
            return int(line.split("%")[0].split("\t")[-1].strip())
    return None


def run_smc(cmd, desc):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    ok = r.returncode == 0
    mark = "✓" if ok else "✗"
    err = r.stderr.strip()
    print(f"[SMC] {mark} {desc}" + (f" ({err})" if err else ""), flush=True)
    return ok


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def main():
    global discharging

    log("🔋 电池守护 v2 启动 (M4)")
    log(f"   放电阈值: {HIGH}%")
    log(f"   充电阈值: {LOW}%")

    # 启动自检：读取当前 SMC 状态，如果 CHIE=08 但电量没到上限
    # → 说明是上次崩溃遗留的强制放电状态 → 立即恢复
    r = subprocess.run([SMC, "-k", "CHIE", "-r"], capture_output=True, text=True, timeout=5)
    if "08" in r.stdout:
        pct = get_battery_pct()
        log(f"⚡ 检测到遗留强制放电状态 (CHIE=08)，电量 {pct}%")
        if pct is not None and pct < HIGH:
            log(f"🔧 电量 {pct}% < {HIGH}% → 自动恢复充电")
            run_smc(DISCHARGE_OFF, "CHIE=00 → 停止放电")
            run_smc(CHARGE_ON, "CHTE=00000000 → 允许充电")
            discharging = False
        else:
            log(f"   电量 {pct}% >= {HIGH}%，保持放电")
            discharging = True

    while True:
        try:
            pct = get_battery_pct()
            if pct is None:
                log("⚠️ 无法读取电量")
                time.sleep(CHECK_INTERVAL)
                continue

            log(f"电量 {pct}% | {'放电中' if discharging else '正常'}")

            if pct >= HIGH and discharging is not True:
                log(f"🛑 {pct}% >= {HIGH}%，启动强制放电")
                if run_smc(DISCHARGE_ON, f"CHIE=08 → 强制放电"):
                    discharging = True

            elif pct <= LOW and discharging is not False:
                log(f"🔌 {pct}% <= {LOW}%，恢复正常充电")
                ok1 = run_smc(DISCHARGE_OFF, "CHIE=00 → 停止放电")
                ok2 = run_smc(CHARGE_ON, "CHTE=00000000 → 允许充电")
                if ok1 and ok2:
                    discharging = False

        except Exception as e:
            log(f"❌ {e}")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
