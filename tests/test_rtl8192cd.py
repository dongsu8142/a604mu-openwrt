"""Exercise real driver functions with small host-side HAL and netdev stubs."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from tools.prepare_rtl8192cd import mib_names, prepare, verify_module

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "patches/rtl8192cd"


class VendorSnapshotTest(unittest.TestCase):
    def test_packaged_radio_inputs(self):
        names = mib_names(ROOT)
        self.assertTrue({"powerpercent", "acladdr", "amsdu", "vap_enable"} <= names)
        table = b"".join(key.encode().ljust(32, b"\0") for key in sorted(names))
        radio = ROOT / "rtl8192cd/WlanHAL/Data"
        fw2 = (radio / "8197F/rtl8197Ffw.bin").read_bytes()
        fw5 = (radio / "8822B/rtl8822Bfw.bin").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp) / "rtl8192cd.ko"
            module.write_bytes(table + fw2 + fw5)
            verify_module(ROOT, module)
            module.write_bytes(table.replace(b"powerpercent", b"_" * 12) + fw2 + fw5)
            with self.assertRaisesRegex(ValueError, "powerpercent"):
                verify_module(ROOT, module)
            module.write_bytes(table + fw2)
            with self.assertRaisesRegex(ValueError, "8822B"):
                verify_module(ROOT, module)

    def test_unmodified_driver(self):
        # See SOURCES.md for the pinned archive. Track names, contents, link
        # targets and the executable bit, independent of checkout timestamps.
        root = ROOT / "rtl8192cd"
        digest = hashlib.sha256()
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                kind, data = b"L", os.readlink(path).encode()
            elif path.is_file():
                kind = b"X" if path.stat().st_mode & 0o111 else b"F"
                data = path.read_bytes()
            else:
                continue
            digest.update(kind + path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(data).digest())
        self.assertEqual(digest.hexdigest(),
                         "1968b08f35c3a488f78a18e6fbb07adc64b7334437d8358ba0c31acfeb588092")


def extract(src, start, end):
    begin = src.index(start)
    return src[begin:src.index(end, begin)]


def run_c(source):
    with tempfile.TemporaryDirectory() as td:
        program = Path(td) / "check"
        subprocess.run(["cc", "-std=c99", "-O2", "-x", "c", "-", "-o", program],
                       input="#include <assert.h>\n#include <stdint.h>\n#include <stddef.h>\n" + source,
                       text=True, check=True)
        subprocess.run([program], cwd=td, check=True)


class DriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        kernel = Path(tmp.name)
        cls.driver = kernel / "drivers/net/wireless/rtl8192cd"
        prepare(ROOT, cls.driver)
        for patch in sorted(PATCHES.glob("[0-9][0-9][0-9]-*.patch")):
            # The integration patch targets the parent kernel Makefile and Kconfig.
            if patch.name == "737-wlan-rtl8192cd.patch":
                continue
            subprocess.run(["patch", "-f", "-s", "-p1", "-F0", "-i", str(patch)],
                           cwd=kernel, check=True)

    def test_radio_inputs(self):
        for chip, expected in (
            ("8197F", "61d6ef42cd8ff6af6c83649fdf18ea654abc9a62a43cc12f9369a2732a509515"),
            ("8822B", "1c7db03afcd76c3962e2c481728d0217df6d33ad9fa440c5a5d98bda1b3e929a"),
        ):
            with self.subTest(chip=chip):
                table = (self.driver / f"data_rtl{chip}fw.c").read_bytes()
                firmware = bytes(int(b, 16) for b in re.findall(rb"0x([0-9a-f]{2})", table))
                self.assertEqual(hashlib.sha256(firmware).hexdigest(), expected)
                vendor = ROOT / "rtl8192cd/WlanHAL/Data" / chip
                self.assertEqual(firmware, (vendor / f"rtl{chip}fw.bin").read_bytes())

    def test_hal_rx_poll_budget(self):
        src = (self.driver / "core/8192cd_core_rx.c").read_text(errors="replace")
        drain = extract(src, "int rtl_rx_drain(", "void rtl88XX_rx_isr(")
        head = extract(drain, "while (cur_host_idx != hw_idx)", "#if defined (CONFIG_RTK_VOIP_QOS)")
        end = extract(drain, "done = cur_host_idx", "out_unlock:")
        run_c(r"""
#define jiffies elapsed
static int drain(int count, int budget, int elapsed) {
    struct { struct { unsigned rx_break_by_pkt,rx_break_by_time; } ext_stats; } state={0}, *priv=&state;
    int n=0, max_cnt=170, start_time=0, max_time=2, done=0;
    int cur_host_idx=0, hw_idx=count;
""" + head + """
        cur_host_idx++;
    }
""" + end + """
    return done;
}
int main(void) {
    assert(drain(70,32,0)==32);
    assert(drain(6,32,0)==6);
    assert(drain(0,32,0)==0);
    assert(drain(6,32,3)==32);
    assert(drain(70,0,0)==70);
}
""")

    def test_radio_tx_ring_budget(self):
        cfg = (self.driver / "8192cd_cfg.h").read_text(errors="replace")
        self.assertIn("#define NUM_TX_DESC    A604MU_TX_DESC", cfg)
        flags = (self.driver / "a604mu.mk").read_text()
        count = int(re.search(r"-DA604MU_TX_DESC=(\d+)", flags)[1])
        self.assertEqual(count, 512)
        osdep = (self.driver / "8192cd_osdep.c").read_text(errors="replace")
        self.assertIn("BUILD_BUG_ON(sizeof(struct rtl8192cd_hw) > 1024 * 1024)", osdep)

    def test_mib_length_opt_in(self):
        src = (self.driver / "8192cd_ioctl.c").read_text(errors="replace")
        func = extract(src, "int rtl8192cd_siocdevprivate(", "\n}") + "\n}"
        run_c("""
#define __user
#define RTL8192CD_IOCTL_GET_MIB 2
struct net_device;
struct iwreq { struct { struct { unsigned short length, flags; } data; } u; };
#define ifreq iwreq
static int result;
#define rtl8192cd_ioctl(dev,ifr,cmd) (result)
""" + func + """
int main(void) {
    struct iwreq req = {0};
    req.u.data.length = 1;
    assert(rtl8192cd_siocdevprivate(NULL,&req,NULL,2)==0);
    req.u.data.flags = 0x604d;
    assert(rtl8192cd_siocdevprivate(NULL,&req,NULL,2)==2);
    assert(rtl8192cd_siocdevprivate(NULL,&req,NULL,1)==0);
    result = -1;
    assert(rtl8192cd_siocdevprivate(NULL,&req,NULL,2)==-1);
}
""")

    def test_station_expiry_boundary(self):
        src = (self.driver / "8192cd_osdep.c").read_text(errors="replace")
        assignment = next(line for line in src.splitlines() if "priv->expire_to = (EXPIRETIME" in line)
        run_c("""
static unsigned seconds(unsigned EXPIRETIME) {
    struct { unsigned expire_to; } sta, *priv = &sta;
""" + assignment + """
    return sta.expire_to;
}
int main(void) {
    assert(seconds(0) == 86400);
    assert(seconds(100) == 1);
    assert(seconds(200) == 2);
    assert(seconds(30000) == 300);
}
""")

    def test_ra_watchdog(self):
        source = (self.driver / "phydm/phydm_rainfo.c").read_text()
        level = extract(source, "static u8 phydm_initial_rate_level", "void phydm_ra_registed")
        watchdog = extract(source, "void phydm_ra_mask_watchdog", "u8 phydm_vht_en_mapping")
        run_c(r"""
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
struct ra_sta_info { int disable_ra, disable_pt, rssi_level; };
struct cmn_sta_info { struct ra_sta_info ra_info; struct { int rssi; } rssi_stat; };
struct ra_table { void (*record_ra_info)(void *, int, struct cmn_sta_info *, u64); };
struct dm_struct {
    struct ra_table dm_ra_table;
    int support_ability, is_linked, phydm_sys_up_time;
    struct cmn_sta_info *phydm_sta_info[1];
};
#define ODM_BB_RA_MASK 1
#define ODM_ASSOCIATE_ENTRY_NUM 1
#define PHYDM_DBG(...)
#define is_sta_active(s) ((s) != NULL)
#define phydm_get_bb_mod_ra_mask(dm, i) 1
#define phydm_rssi_lv_dec(dm, rssi, old) (new_level)
static unsigned new_level, calls, last;
#define phydm_ra_h2c(dm, idx, ra, pt, bw, lv, mask) do { ++calls; last=(lv); } while (0)
""" + level + watchdog + r"""
int main(void) {
    struct cmn_sta_info sta = {0};
    struct dm_struct dm = {.support_ability=1, .is_linked=1, .phydm_sta_info={&sta}};
    assert(phydm_initial_rate_level(1)==0 && phydm_initial_rate_level(2)==3);
    assert(phydm_initial_rate_level(20)==3 && phydm_initial_rate_level(21)==2);
    assert(phydm_initial_rate_level(40)==2 && phydm_initial_rate_level(41)==1);
    new_level=4;
    sta.rssi_stat.rssi=-1;
    phydm_ra_mask_watchdog(&dm);
    assert(!calls && !sta.ra_info.rssi_level);
    sta.rssi_stat.rssi=44;
    for (int i=0; i<32; i++) phydm_ra_mask_watchdog(&dm);
    assert(calls==1 && last==1 && sta.ra_info.rssi_level==4);
    new_level=6;
    sta.rssi_stat.rssi=58;
    phydm_ra_mask_watchdog(&dm);
    assert(calls==2 && last==1 && sta.ra_info.rssi_level==6);
}
""")

    def test_l2_follows_accepted_association_response(self):
        sme = (self.driver / "8192cd_sme.c").read_text(errors="replace")
        # The station state bit is set before the request can still be rejected.
        # Open and PSK associations both send the result through issue_asocrsp.
        request = extract(sme, "pstat->state |= WIFI_ASOC_STATE;",
                          "if (status != _STATS_SUCCESSFUL_)")
        response = extract(sme, "void issue_asocrsp(", "issue_asocrsp_fail:")
        submit = response[response.index("if ((rtl8192cd_firetx("):]
        run_c(r"""
#define WIFI_ASOC_STATE 0x400
#define _STATS_SUCCESSFUL_ 0
#define SUCCESS 1
#define rtl8192cd_firetx(priv, tx) (queued)
struct stat_info { int state; struct { unsigned char mac_addr[6]; } cmn_info; };
static int registrations;
int rtl819x_wifi_sta_l2_sync(const unsigned char *mac, int add) {
    registrations += add;
    return 0;
}
static void rtl_sta_l2_attach(struct stat_info *s) {
    rtl819x_wifi_sta_l2_sync(s->cmn_info.mac_addr, 1);
}
static void associate(struct stat_info *pstat, int status, int queued) {
""" + request + submit + r"""
}
int main(void) {
    struct stat_info sta = {0};
    associate(&sta, 18, 1); /* rejection delivered */
    assert(registrations == 0);
    associate(&sta, 0, 0); /* accepted, but TX failed */
    assert(registrations == 0);
    associate(&sta, 0, 1);
    assert(registrations == 1);
}
""")

    def test_l2_station_ownership(self):
        util = (self.driver / "8192cd_util.c").read_text(errors="replace")
        # Disassociation and reauthentication can release and reinitialize a
        # station directly, without going through free_stainfo.
        release = extract(util, "void release_stainfo(", "\n}")
        self.assertTrue("rtl_sta_l2_detach(pstat)" in release,
                        "release_stainfo must drop the station's L2 reference")
        free = extract(util, "free_stainfo(struct rtl8192cd_priv", "\n}")
        self.assertFalse("rtl819x_wifi_sta_l2_sync(" in free,
                         "free_stainfo must not delete a second reference")
        attach = extract(util, "void rtl_sta_l2_attach(", "\n}") + "\n}\n"
        detach = extract(util, "void rtl_sta_l2_detach(", "\n}") + "\n}\n"
        run_c(r"""
#include <stdbool.h>
#include <errno.h>
#define pr_warn_ratelimited(...)
struct stat_info { int l2_registered; struct { unsigned char mac_addr[6]; } cmn_info; };
static int refs, error, adds, deletes;
int rtl819x_wifi_sta_l2_sync(const unsigned char *mac, int add) {
    if (add) adds++; else deletes++;
    if (error) return error;
    refs += add ? 1 : -1;
    return 0;
}
""" + attach + detach + r"""
int main(void) {
    struct stat_info old = {0}, next = {0};
    error = -ENOSPC;
    rtl_sta_l2_attach(&old);
    rtl_sta_l2_detach(&old);
    assert(adds == 1 && !deletes && !old.l2_registered);
    error = 0;
    rtl_sta_l2_attach(&old);
    rtl_sta_l2_attach(&old); /* duplicate association */
    assert(adds == 2 && refs == 1);
    rtl_sta_l2_attach(&next); /* same MAC on another radio */
    rtl_sta_l2_detach(&old);
    rtl_sta_l2_detach(&old);
    assert(refs == 1 && deletes == 1);
    rtl_sta_l2_detach(&next);
    assert(!refs && deletes == 2);
}
""")

    def test_leave_and_recovery(self):
        source = (self.driver / "HalDMOutSrc.c").read_text()
        detect = extract(source, "void DetectSTAExistance88XX", "\n}\n#endif") + "\n}"
        run_c(r"""
#define CONFIG_PCI_HCI
#define RTL_HCI_PCIE 1
#define GET_CHIP_VER(p) 0x22
#define VERSION_8812F 0x12
#define VERSION_8192F 0x92
#define GET_HCI_TYPE(priv) 1
#define GET_HAL_INTERFACE(priv) (priv)
#define DEBUG_WARN(...)
#define INCREASE 1
#define DECREASE 0
#define STA_DM_CTRL_ACTIVE 1
struct stat_info {
    unsigned int tx_conti_fail, tx_conti_fail_cnt, leave, txpdrop_flag;
    unsigned int tx_pkts2, tx_pkts2_pre2;
    unsigned long tx_last_good_time, rx_last_good_time;
    struct { int dm_ctrl; } cmn_info;
};
struct rtl8192cd_priv {
    unsigned long up_time;
    struct { struct { int sta_leave_extra_condition; } dot11OperationEntry; } *pmib;
    struct { unsigned long tx_leave_events, tx_leave_deferred; } ext_stats;
    void (*UpdateHalMSRRPTHandler)(struct rtl8192cd_priv *, struct stat_info *, int);
};
struct tx_rpt { int txok, txfail; };
static int updates, flushed;
static void free_sta_tx_skb(struct rtl8192cd_priv *p, struct stat_info *s) {
    flushed++;
}
static void update(struct rtl8192cd_priv *p, struct stat_info *s, int on) {
    updates += on ? 1 : -1;
}
""" + detect + r"""
int main(void) {
    struct rtl8192cd_priv p = {.up_time=20, .UpdateHalMSRRPTHandler=update};
    struct stat_info s = {.tx_last_good_time=16, .rx_last_good_time=19};
    struct tx_rpt fail = {0,10}, ok = {1,0};
    for (int i=0; i<3; ++i) DetectSTAExistance88XX(&p,&fail,&s);
    assert(!s.leave && !updates && !flushed && p.ext_stats.tx_leave_deferred==1);
    p.up_time=22;
    DetectSTAExistance88XX(&p,&fail,&s);
    assert(s.leave && s.txpdrop_flag && updates==-1 && flushed==1 && p.ext_stats.tx_leave_events==1);
    DetectSTAExistance88XX(&p,&ok,&s);
    assert(!s.leave && !s.txpdrop_flag && updates==0 && !s.tx_conti_fail_cnt);
    fail.txfail=100;
    s.rx_last_good_time=22;
    for (int i=0; i<2; ++i) DetectSTAExistance88XX(&p,&fail,&s);
    assert(!s.leave);
    DetectSTAExistance88XX(&p,&fail,&s);
    assert(s.leave && s.txpdrop_flag && p.ext_stats.tx_leave_events==2);
}
""")

    def test_mu_pairing(self):
        source = (self.driver / "Beamforming.c").read_text(errors="replace")
        grouping = extract(source, "static void beamform_mu_budget(", "\n#endif\n\nenum rt_status")
        table = extract((self.driver / "8812_vht_gen.c").read_text(),
                        "const u2Byte VHT_MCS_DATA_RATE", "enum _VHT_SUPPORT_RATE_MAP_")
        rate = extract((self.driver / "8192cd_proc.c").read_text(), "int query_mu_vht_rate(", "\n#endif")
        run_c(r"""
#define MAX_NUM_BEAMFORMEE_MU 6
#define BEAMFORMEE_ENTRY_NUM 8
#define MAX_NUM_MU_PARTNER 1
#define TXBF_TYPE_MU 1
#define GDEBUG(...) assert(0)
#define MIN_NUM(a,b) ((a)<(b)?(a):(b))
#define ODM_RATEVHTSS1MCS0 44
#define ODM_RATEVHTSS4MCS9 83
typedef void VOID;
typedef uint8_t u1Byte;
typedef uint16_t u2Byte;
typedef uint32_t u4Byte;
struct stat_info {
    int muPartner_num, isSendNDPA, isRssiApplyMU, rssi;
    unsigned int mu_rate, mu_tx_rate, tx_bw;
    unsigned char mu_deq_num, muFlagForAMSDU;
    struct stat_info *muPartner[1];
};
struct entry {
    int bUsed, is_mu_sta, mu_reg_index, priv;
    struct stat_info *pSTA;
};
typedef struct entry *PRT_BEAMFORMING_ENTRY;
struct info { struct entry BeamformeeEntry[8]; };
typedef struct info *PRT_BEAMFORMING_INFO;
struct shared {
    struct info BeamformingInfo;
    struct { unsigned int dqnum; } rf_ft_var;
    struct { unsigned char mu1_rate[30]; } dm_ra_table;
};
struct rtl8192cd_priv { struct shared *pshare; };
#define ODMPTR (priv->pshare)
""" + table + rate + grouping + r"""
int main(void) {
    struct shared shared = {0};
    struct rtl8192cd_priv priv={&shared};
    struct stat_info s[6]={0};
    u1Byte result[6];
    for (int i=0; i<6; ++i) {
        s[i].isSendNDPA=s[i].isRssiApplyMU=1;
        shared.BeamformingInfo.BeamformeeEntry[i]=(struct entry){1,1,i,0,&s[i]};
    }
    shared.rf_ft_var.dqnum=16;
    beamform_MUGrouping(&priv,1,result);
    assert(!s[0].mu_tx_rate && s[0].mu_deq_num==16 && s[1].mu_deq_num==16);
    s[1].tx_bw=2;
    shared.dm_ra_table.mu1_rate[1]=44;
    shared.dm_ra_table.mu1_rate[0]=53 | 0x80;
    beamform_MUGrouping(&priv,1,result);
    assert(s[0].mu_tx_rate==6 && s[1].mu_tx_rate==433);
    assert(s[0].mu_deq_num==1 && s[1].mu_deq_num==31);
    for (unsigned budget=0; budget<=256; ++budget) {
        beamform_mu_budget(&s[0],&s[1],budget);
        assert(s[0].mu_deq_num+s[1].mu_deq_num==2*MIN_NUM(budget,255));
        if (budget) assert(s[0].mu_deq_num && s[1].mu_deq_num);
    }
    shared.dm_ra_table.mu1_rate[0]=0xff;
    beamform_MUGrouping(&priv,1,result);
    assert(!s[1].mu_tx_rate && s[0].mu_deq_num==16 && s[1].mu_deq_num==16);
    for (int count=6; count>=1; --count) {
        unsigned available=0;
        for (int i=0; i<6; ++i) {
            s[i].isSendNDPA=i<count;
            s[i].rssi=30+(i*3)%7;
            for (int j=i+1; j<count; ++j)
                available |= 1u << (i*(11-i)/2+j-i-1);
        }
        for (int mask=32767; mask>=0; --mask) {
            beamform_MUGrouping(&priv,mask,result);
            int n=0;
            for (int i=0; i<6; ++i) {
                if (!s[i].muPartner_num) {
                    assert(!s[i].muPartner[0] && !result[i]);
                    continue;
                }
                int j=result[i];
                assert(i<count && j<count && j!=i && result[j]==i);
                assert(s[i].muPartner[0]==&s[j] && s[j].muPartner[0]==&s[i]);
                if (j>i) {
                    assert(mask & (1 << (i*(11-i)/2+j-i-1)));
                    n++;
                }
            }
            assert((n!=0)==((mask & available)!=0));
        }
    }
    s[1].isSendNDPA=1;
    shared.BeamformingInfo.BeamformeeEntry[1].priv=1;
    beamform_MUGrouping(&priv,1,result);
    assert(!s[0].muPartner_num && !s[1].muPartner_num);
}
""")

    def test_swq_deadlines(self):
        source = (self.driver / "core/8192cd_core_tx.c").read_text()
        timers = extract(source, "static UINT32 get_swq_tri_time(", "__inline__ static int rtl8192cd_swq_enqueue")
        run_c(r"""
#define MU_BEAMFORMING_SUPPORT 1
#define MAX_NUM_MU_PARTNER 1
typedef uint32_t UINT32;
struct sk_buff { int delay; };
struct stat_info {
    int muPartner_num;
    struct stat_info *muPartner[1];
    struct {
        int swq_prev_timeout[1], swq_timeout_change[1], swq_tri_time[1];
        int swq_empty[1], swq_timer_status[1], swq_timer_id[1], q_aggnum[1];
        struct sk_buff *swq_queue[1];
    } swq;
};
struct shared {
    int swq_use_hw_timer;
    struct { UINT32 timeout; } swq_timer[1];
    struct { UINT32 qtime; } rf_ft_var;
};
struct rtl8192cd_priv { struct shared *pshare; };
static UINT32 jiffies=100, tsf=1000, armed;
static int add_result;
#define RTL_R32(reg) tsf
#define RTL_MILISECONDS_TO_JIFFIES(ms) (ms)
#define skb_peek(queue) (*(queue))
#define skb_queue_len(queue) 1
#define get_swq_tri_time_using_hw_timer(priv, skb, sta) ((skb)->delay)
#define get_swq_tri_time_using_sw_timer(sta) 12
#define rtl8192cd_swq_addtimer(p,s,q,t) add_result
#define rtl8192cd_swq_settimer(p,t) (armed=(t), 0)
""" + timers + r"""
int main(void) {
    struct shared shared={.swq_use_hw_timer=1};
    struct rtl8192cd_priv priv={&shared};
    struct stat_info a={0}, b={0}, *partner;
    struct sk_buff one={2}, two={5};
    int pn, visited=0;
    a.muPartner_num=2; /* an inconsistent count must not overrun the array */
    b.muPartner_num=1;
    a.muPartner[0]=&b;
    a.swq.q_aggnum[0]=b.swq.q_aggnum[0]=8;
    a.swq.swq_empty[0]=b.swq.swq_empty[0]=1;
    a.swq.swq_queue[0]=&one;
    b.swq.swq_queue[0]=&two;
    swq_arm_pending(&priv,&a,0);
    assert(armed==3000);
    for_each_mu_partner(&a,partner) {
        assert(partner==&b);
        swq_arm_pending(&priv,partner,0);
        assert(armed==6000);
        visited++;
    }
    assert(visited==1);
    shared.rf_ft_var.qtime=10;
    swq_arm_pending(&priv,&a,0);
    assert(armed==11000 && a.swq.swq_tri_time[0]==10);
    tsf=0u-10000;
    swq_arm_pending(&priv,&b,0);
    assert(armed==1);
    shared.swq_use_hw_timer=0;
    swq_arm_pending(&priv,&a,0);
    assert(armed==112);
    a.swq.swq_timer_id[0]=a.swq.swq_timer_status[0]=1;
    shared.swq_timer[0].timeout=123;
    swq_arm_pending(&priv,&a,0);
    assert(armed==123);
    armed=0;
    swq_arm_pending(&priv,&a,0);
    assert(!armed); /* already scheduled */
    a.swq.swq_timer_id[0]=0;
    add_result=-1;
    swq_arm_pending(&priv,&a,0);
    assert(!armed); /* no free slots */
    add_result=0;
    a.swq.swq_queue[0]=NULL;
    swq_arm_pending(&priv,&a,0);
    assert(!armed); /* already dequeued */
}
""")

    def test_swq_delay_buckets(self):
        source = (self.driver / "core/8192cd_core_tx.c").read_text()
        delay = extract(source, "static UINT32 get_swq_tri_time_using_hw_timer", "/* A timer stores")
        proto = next(line for line in (self.driver / "core/core.h").read_text().splitlines()
                     if line.startswith("#define IS_UDP_PROTO("))
        run_c(r"""
typedef uint32_t UINT32;
#define __KERNEL__ 1
#define skb_headlen(s) ((s)->len)
#define MBPS_TO_BIT(n) ((n)*1000)
#define KBPS_TO_BIT(n) (n)
#define TRAFFIC_MODE_RX 1
struct rf_finetune_var {
    int tri_time1,tri_time2,tri_time3,tri_time4,tri_time5,tri_time6,tri_time7,tri_time8;
    int udp_tri_time1,udp_tri_time2,udp_tri_time3,udp_tri_time4;
    int udp_tri_time5,udp_tri_time6,udp_tri_time7,udp_tri_time8;
    int swqmaxturbotime,tri_time_rx,swq_turbo_sta_th;
};
struct shared {
    struct rf_finetune_var rf_ft_var;
    int swq_numActiveSTA, swq_turbo_time, traffic_mode;
};
struct rtl8192cd_priv { struct shared *pshare; int up_time; };
struct stat_info { unsigned int tx_avarage; };
struct sk_buff { unsigned char *data; int len; };
""" + proto + "\n" + delay + r"""
int main(void) {
    struct shared sh={{1,2,3,4,5,6,7,8,11,12,13,14,15,16,17,18,1,30,2}};
    struct rtl8192cd_priv p={&sh};
    struct stat_info sta;
    unsigned char data[28]={0};
    struct sk_buff skb={data,28};
    unsigned rates[]={110001,110000,15000,5000,2200,2000,800,200};
    for (unsigned i=0;i<8;i++) {
        sta.tx_avarage=rates[i];
        data[12]=8; data[23]=6;
        assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==i+1);
        data[23]=17;
        assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==i+11);
        data[12]=0x81; data[16]=8; data[27]=17;
        assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==i+11);
    }
    skb.len=27;
    assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==8);
    data[12]=8; skb.len=24;
    assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==18);
    skb.len=0; skb.data=NULL;
    assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==8);
    sh.traffic_mode=TRAFFIC_MODE_RX;
    assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==30);
    sh.swq_numActiveSTA=3;
    assert(get_swq_tri_time_using_hw_timer(&p,&skb,&sta)==20);
}
""")
