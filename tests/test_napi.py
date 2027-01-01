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
struct rtl8192cd_priv { struct napi_struct rx_napi; int vap, up, masked, pending; };
struct net_device { struct rtl8192cd_priv *priv; };
static int locked, received, blocked, opened, limit, completed;
static int interrupt_at_completion, arrival_on_unmask;
bool rtl_napi_irq(struct rtl8192cd_priv *p);
#define netif_napi_add_weight(d,n,poll,w) do { (n)->added++; limit=w; } while(0)
#define netif_napi_del(n) ((n)->added--)
#define napi_enable(n) ((n)->enabled++)
#define napi_disable(n) ((n)->enabled--)
#define napi_schedule_prep(n) ((n)->enabled && !(n)->scheduled)
#define __napi_schedule_irqoff(n) ((n)->scheduled++)
#define GET_HAL_INTERFACE(p) (&hal)
static void mask(struct rtl8192cd_priv *p) { p->masked=1; }
static void unmask(struct rtl8192cd_priv *p) {
    assert(locked); p->masked=0;
    if (arrival_on_unmask) {
        p->pending++;
        arrival_on_unmask=0;
    }
}
static struct { void (*DisableRxRelatedInterruptHandler)(struct rtl8192cd_priv *);
                void (*EnableRxRelatedInterruptHandler)(struct rtl8192cd_priv *); } hal={mask,unmask};
static int rtl8192cd_open(struct net_device *d) { d->priv->up=opened; return opened?0:-1; }
static int rtl8192cd_close(struct net_device *d) { d->priv->up=0; return 0; }
static bool napi_complete_done(struct napi_struct *n,int count) {
    if(blocked) return false;
    n->scheduled=0; completed++;
    if (interrupt_at_completion && !locked)
        rtl_napi_irq(container_of(n, struct rtl8192cd_priv, rx_napi));
    return true;
}
static int rtl_rx_drain(struct rtl8192cd_priv *p,int budget) {
    assert(budget>0 && !locked);
    int n=p->pending<budget?p->pending:budget;
    p->pending-=n; received+=n; return n;
}
static bool rtl_rx_pending(struct rtl8192cd_priv *p) {
    assert(locked && !p->masked);
    return p->pending!=0;
}
"""
        body = r"""
int main(void) {
    struct rtl8192cd_priv p={0};
    struct rtl8192cd_priv other={0};
    struct net_device dev={&p};
    struct net_device other_dev={&other};
    struct napi_struct *n=&p.rx_napi;
    p.vap=1;
    assert(!rtl_napi_init(&dev) && !n->added && !rtl_napi_irq(&p));
    p.vap=0;
    assert(!rtl_napi_init(&dev) && n->added && limit==32);
    assert(rtl_napi_open(&dev)<0 && !n->enabled);
    opened=1;
    assert(!rtl_napi_open(&dev) && n->enabled==1);
    assert(rtl_napi_irq(&p) && rtl_napi_irq(&p));
    assert(p.masked && n->scheduled==1);
    p.pending=70;
    assert(!rtl_napi_poll(n,0) && p.pending==70 && !completed);
    assert(rtl_napi_poll(n,32)==32 && p.masked && !completed);
    assert(rtl_napi_poll(n,32)==32 && received==64 && !completed);
    assert(rtl_napi_poll(n,32)==6 && received==70 && completed==1 && !p.masked);
    assert(rtl_napi_irq(&p));
    interrupt_at_completion=1;
    assert(!rtl_napi_poll(n,32));
    assert(n->scheduled == p.masked && "RX IRQ must stay masked while a new poll owns the ring");
    interrupt_at_completion=0;
    assert(rtl_napi_irq(&p));
    arrival_on_unmask=1;
    assert(!rtl_napi_poll(n,32) && p.pending==1 && n->scheduled && p.masked);
    assert(!rtl_napi_init(&other_dev) && !rtl_napi_open(&other_dev));
    other.pending=3;
    assert(rtl_napi_irq(&other) && other.masked);
    assert(rtl_napi_poll(n,32)==1 && received==71 && !n->scheduled && !p.masked);
    assert(other.masked && other.pending==3 && other.rx_napi.scheduled);
    assert(rtl_napi_irq(&p)); blocked=1;
    assert(!rtl_napi_poll(n,32) && p.masked && completed==4);
    blocked=0; p.up=0;
    assert(!rtl_napi_poll(n,32) && p.masked);
    assert(!rtl_napi_stop(&dev) && !n->enabled);
    rtl_napi_uninit(&dev);
    assert(!n->added);
    assert(rtl_napi_irq(&p) && !n->scheduled);
    assert(rtl_napi_poll(&other.rx_napi,32)==3 && received==74 && !other.masked);
    assert(!rtl_napi_stop(&other_dev));
    rtl_napi_uninit(&other_dev);
    use_napi=false;
    assert(!rtl_napi_init(&dev) && !n->added);
    assert(!rtl_napi_open(&dev) && !n->enabled);
    assert(!rtl_napi_irq(&p) && !n->scheduled);
    assert(!rtl_napi_stop(&dev));
    rtl_napi_uninit(&dev);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["cc", "-std=c99", "-x", "c", "-", "-o", "test"],
                           input=stubs+adapter+body, text=True, check=True, cwd=tmp)
            subprocess.run(["./test"], check=True, cwd=tmp)
