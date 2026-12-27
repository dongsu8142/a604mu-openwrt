# Vendor Realtek rtl8192fe Wi-Fi driver for ipTIME A604MU (RTL8197G 2.4 GHz +
# RTL8822BE 5 GHz). Built in-tree from files-6.18/drivers/net/wireless/rtl8192fe
# (kernel symbol CONFIG_RTL8192FE_A604MU, see Kconfig.a604mu + 737 patch). The
# module file is rtl8192cd.ko; without this KernelPackage it builds but never
# lands in the rootfs.
define KernelPackage/rtl8192fe
  SUBMENU:=Wireless Drivers
  TITLE:=Realtek rtl8192fe vendor Wi-Fi driver (RTL8197G + RTL8822BE)
  DEPENDS:=@TARGET_rtl819x
  FILES:=$(LINUX_DIR)/drivers/net/wireless/rtl8192fe/rtl8192cd.ko
  # AUTOLOAD on. The original boot-loop (2026-12-22) had three causes, all
  # fixed: RX ISR ring OOB (core_rx clamp/wrap guards), the phantom second
  # adapter (osdep EMBEDDED gate), and OOM at module init — min_free_kbytes
  # is now lowered to 4096 by init.d/a604mu-minfree (S0, before S10boot's
  # kmodloader insmods this module; sysctl's S11 was too late).
  AUTOLOAD:=$(call AutoLoad,60,rtl8192cd)
endef

define KernelPackage/rtl8192fe/description
 Vendor Wi-Fi driver for the ipTIME A604MU: RTL8197F built-in 2.4 GHz radio and
 the RTL8822BE 5 GHz PCIe radio. DL MU-MIMO capable.
endef

$(eval $(call KernelPackage,rtl8192fe))