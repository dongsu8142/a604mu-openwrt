#!/bin/sh
# Run via ssh root@192.168.1.1 'sh -s -- wlan1 5 12' < tools/profile_wifi.sh
# Read only. Interval (1..60 seconds), number of intervals (1..86400).
set -eu
radio=${1:-wlan1}
interval=${2:-5}
count=${3:-12}
case "$radio" in wlan0|wlan1) ;; *) exit 2 ;; esac
case "$interval$count" in *[!0-9]*) exit 2 ;; esac
[ "$interval" -ge 1 ] && [ "$interval" -le 60 ] || exit 2
[ "$count" -ge 1 ] && [ "$count" -le 86400 ] || exit 2
[ "$(cat /tmp/sysinfo/board_name)" = iptime,a604mu ] || exit 1
cd "/proc/$radio"

# Keep the collector and clock on the router. Only numeric counters and
# whitelisted station fields cross SSH. Never read the key tables.
awk -v dev="$radio" -v interval="$interval" -v count="$count" '
function read_stats(   i, name) {
    if ((getline < "/proc/uptime") <= 0) exit 1
    t=$1
    close("/proc/uptime")
    if ((getline < "/proc/stat") <= 0) exit 1
    ticks=0
    for (i=2;i<=9;i++) ticks+=$i
    idle=$5+$6
    softirq=$8
    close("/proc/stat")
    while ((getline < "/proc/meminfo")>0) if ($1=="MemAvailable:") mem=$2
    close("/proc/meminfo")
    rx=tx=-1
    while ((getline < "/proc/net/dev")>0) if ($1==dev ":") {rx=$2; tx=$10}
    close("/proc/net/dev")
    if (rx<0) exit 1
    for (name in current) delete current[name]
    for (name in reason) delete reason[name]
    while ((getline < "stats")>0) {
        name=$1
        sub(/:$/, "", name)
        if (name in wanted) current[name]=$2+0
        if (name=="rx_deauth_reason" || name=="rx_disassoc_reason") reason[name]=$2+0
    }
    close("stats")
    if (!("tx_fails" in current)) exit 1
}
function stations(   active) {
    while ((getline < "sta_info")>0) {
        if ($1=="aid:") {
            if (active) printf "\n"
            printf "  aid=%d", $2
            active=1
        }
        if (!active) continue
        if ($1~/^(rssi|tx_fail|bDrop|isSendNDPA|isRssiApplyMU|muPartner_num|maxAggNum):$/)
            printf " %s%s", $1, $2
        if ($1=="current_tx_rate:") printf " rate=%s %s %s", $2,$3,$4
        if ($1=="aggre" && $2=="mthd:") printf " aggregation=%s", $3
    }
    if (active) printf "\n"
    close("sta_info")
}
function delta(now, old) {return now>=old ? now-old : now+4294967296-old}
BEGIN {
    n=split("tx_fails tx_drops tx_drops_leave tx_leave_events tx_leave_deferred rx_class3_null rx_disassoc_count rx_deauth_count sta_expired mu_BB_ok mu_BB_fail mu_single_no_pair swq_residual_drop_pkt swq_overflow_drop_pkt", keys)
    for (k=1;k<=n;k++) wanted[keys[k]]=1
    printf "radio=%s", dev
    while ((getline < "mib_11n")>0) if ($1=="ampdu:" || $1=="amsdu:") printf " %s%d",$1,$2
    close("mib_11n")
    print ""
    for (j=0;j<=count;j++) {
        read_stats()
        if (!j) {
            # Recover the last known totals even when a previous SSH link failed.
            printf "baseline uptime=%.2f", t
            for (k=1;k<=n;k++) {
                key=keys[k]
                if (key in current) printf " %s=%.0f",key,current[key]
            }
            for (key in reason) printf " %s=%d",key,reason[key]
            print ""
            fflush()
        } else {
            dt=t-last
            cpu=ticks-prev_ticks
            if (dt<=0 || cpu<=0) exit 1
            printf "uptime=%.2f tx_Mbps=%.3f rx_Mbps=%.3f busy_pct=%.1f softirq_pct=%.1f available_KiB=%d", t,delta(tx,prev_tx)*8/dt/1e6,delta(rx,prev_rx)*8/dt/1e6,100*(1-(idle-prev_idle)/cpu),100*(softirq-prev_soft)/cpu,mem
            for (k=1;k<=n;k++) {
                key=keys[k]
                if (!(key in current) || !(key in prev)) continue
                change=delta(current[key],prev[key])
                printf " %s=%.0f",key,change
                field=key
                if (change && sub(/_count$/, "_reason", field) && (field in reason))
                    printf " %s=%d",field,reason[field]
            }
            print ""
            stations()
            fflush()
        }
        for (key in prev) delete prev[key]
        for (key in current) prev[key]=current[key]
        last=t; prev_tx=tx; prev_rx=rx; prev_ticks=ticks; prev_idle=idle; prev_soft=softirq
        if (j<count && system("sleep " interval)!=0) exit 1
    }
}'
