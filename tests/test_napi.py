"""Exercise the real A604MU NAPI adapter with simulated RX rings and IRQs."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ADAPTER = Path(__file__).resolve().parents[1] / "files/rtl8192cd/a604mu_napi.c"


class NapiTest(unittest.TestCase):
    def test_poll_and_lifecycle(self):
        src = ADAPTER.read_text()
        adapter = src[src.index("static bool use_napi"):]
        stubs = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#define module_param_named(...)
#define MODULE_PARM_DESC(...)
#define container_of(x,type,m) ((type *)((char *)(x)-offsetof(type,m)))
#define GET_DEV_PRIV(d) ((d)->priv)
#define IS_ROOT_INTERFACE(p) (!(p)->vap)
#define IS_DRV_OPEN(p) ((p)->up)
#define SAVE_INT_AND_CLI(f) do { assert(!locked); locked=1; } while(0)
#define RESTORE_INT(f) do { assert(locked); locked=0; } while(0)
struct napi_struct { int enabled, scheduled, added; };
struct sk_buff { int packet; };
struct sk_buff_head { int len; };
struct rtl8192cd_priv { struct napi_struct rx_napi; int vap, up; };
struct net_device { struct rtl8192cd_priv *priv; };
static int locked, masked, pending, received, blocked, opened, limit, completed;
#define netif_napi_add_weight(d,n,poll,w) do { (n)->added++; limit=w; } while(0)
#define netif_napi_del(n) ((n)->added--)
#define napi_enable(n) ((n)->enabled++)
#define napi_disable(n) ((n)->enabled--)
#define napi_schedule_prep(n) ((n)->enabled && !(n)->scheduled)
#define __napi_schedule_irqoff(n) ((n)->scheduled++)
#define GET_HAL_INTERFACE(p) (&hal)
static void mask(struct rtl8192cd_priv *p) { masked++; }
static void unmask(struct rtl8192cd_priv *p) { assert(locked); masked--; }
static struct { void (*DisableRxRelatedInterruptHandler)(struct rtl8192cd_priv *);
                void (*EnableRxRelatedInterruptHandler)(struct rtl8192cd_priv *); } hal={mask,unmask};
static int rtl8192cd_open(struct net_device *d) { d->priv->up=opened; return opened?0:-1; }
static int rtl8192cd_close(struct net_device *d) { d->priv->up=0; return 0; }
static bool napi_complete_done(struct napi_struct *n,int count) {
    assert(!locked); if(blocked) return false;
    n->scheduled=0; completed++; return true;
}
static int rtl_rx_drain(struct rtl8192cd_priv *p,int budget,struct sk_buff_head *batch) {
    assert(budget>0 && batch && !locked);
    int n=pending<budget?pending:budget;
    pending-=n; batch->len=n; return n;
}
#define __skb_queue_head_init(q) ((q)->len=0)
static struct sk_buff *__skb_dequeue(struct sk_buff_head *q) {
    static struct sk_buff skb;
    if(!q->len) return NULL;
    q->len--; return &skb;
}
static void napi_gro_receive(struct napi_struct *n,struct sk_buff *skb) {
    assert(!locked && n->enabled); received++;
}
"""
        body = r"""
int main(void) {
    struct rtl8192cd_priv p={0};
    struct net_device dev={&p};
    struct napi_struct *n=&p.rx_napi;
    assert(!use_napi);
    assert(!rtl_napi_init(&dev) && !n->added && !rtl_napi_irq(&p));
    use_napi=true; p.vap=1;
    assert(!rtl_napi_init(&dev) && !n->added && !rtl_napi_irq(&p));
    p.vap=0;
    assert(!rtl_napi_init(&dev) && n->added && limit==32);
    assert(rtl_napi_open(&dev)<0 && !n->enabled);
    opened=1;
    assert(!rtl_napi_open(&dev) && n->enabled==1);
    assert(rtl_napi_irq(&p) && rtl_napi_irq(&p));
    assert(masked==1 && n->scheduled==1);
    pending=70;
    assert(!rtl_napi_poll(n,0) && pending==70 && !completed);
    assert(rtl_napi_poll(n,32)==32 && masked && !completed);
    assert(rtl_napi_poll(n,32)==32 && received==64 && !completed);
    assert(rtl_napi_poll(n,32)==6 && received==70 && completed==1 && !masked);
    assert(rtl_napi_irq(&p)); blocked=1;
    assert(!rtl_napi_poll(n,32) && masked && completed==1);
    blocked=0; p.up=0;
    assert(!rtl_napi_poll(n,32) && masked);
    assert(!rtl_napi_stop(&dev) && !n->enabled);
    rtl_napi_uninit(&dev);
    assert(!n->added);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["cc", "-std=c99", "-x", "c", "-", "-o", "test"],
                           input=stubs+adapter+body, text=True, check=True, cwd=tmp)
            subprocess.run(["./test"], check=True, cwd=tmp)
