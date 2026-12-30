"""Prepare an A604MU kernel source copy without writing to the vendor tree."""
from pathlib import Path
import re
import shutil
import sys


def prepare(port, target):
    vendor = port / "rtl8192cd"
    board = port / "files/rtl8192cd"
    shutil.copytree(vendor, target, symlinks=True)
    for source in board.iterdir():
        dest = target / source.name
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Board file conflicts with vendor source: {dest}")
        if source.is_dir():
            shutil.copytree(source, dest)
        else:
            shutil.copy2(source, dest)

    # HAL translation units include these arrays directly. Create all of them
    # before parallel kbuild starts, using the vendor bin2c.pl byte layout.
    for chip in ("8197F", "8822B"):
        inputs = target / "WlanHAL/Data" / chip
        for source in inputs.iterdir():
            if source.suffix.lower() not in (".bin", ".txt"):
                continue
            name = "data_" + source.stem
            data = source.read_bytes()
            rows = [", ".join(f"0x{b:02x}" for b in data[i:i+13])
                    for i in range(0, len(data), 13)]
            (target / (name + ".c")).write_text(
                "unsigned char " + name + "[] = {\n  " + ",\n  ".join(rows) + "};\n")


def mib_names(port):
    script = port / "files/target/linux/rtl819x/base-files/lib/netifd/wireless/rtl8192cd.sh"
    lines = script.read_text().replace("\\\n", " ").splitlines()
    return {key for line in lines if line.lstrip().startswith("rtl_apply_mib ")
            for key in re.findall(r'"(\w+)=', line)}


def verify_module(port, module):
    data = module.read_bytes()
    names = mib_names(port)
    if not names:
        raise ValueError("No netifd MIB settings found")
    # struct iwpriv_arg in 8192cd_ioctl.c stores each name in char name[32].
    missing = sorted(key for key in names if key.encode().ljust(32, b"\0") not in data)
    if missing:
        raise ValueError("Missing netifd MIB settings: " + ", ".join(missing))
    for chip in ("8197F", "8822B"):
        fw = port / "rtl8192cd/WlanHAL/Data" / chip / f"rtl{chip}fw.bin"
        if not fw.stat().st_size or fw.read_bytes() not in data:
            raise ValueError(f"Missing or modified RTL{chip} firmware")
    print(f"rtl8192cd: verified {len(names)} netifd MIB names and both radio firmwares")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--verify-module":
        verify_module(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 3:
        prepare(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        sys.exit("Usage: prepare_rtl8192cd.py [--verify-module] PORT TARGET")
