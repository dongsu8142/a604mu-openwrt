"""Prepare an A604MU kernel source copy without writing to the vendor tree."""
from pathlib import Path
import shutil
import sys


def prepare(port, target):
    vendor = port / "rtl8192fe"
    board = port / "files/rtl8192fe"
    shutil.copytree(vendor, target, symlinks=True)
    for source in board.iterdir():
        if source.name == "8822B":
            continue
        dest = target / source.name
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Board file conflicts with vendor source: {dest}")
        if source.is_dir():
            shutil.copytree(source, dest)
        else:
            shutil.copy2(source, dest)

    # HAL translation units include these arrays directly. Create all of them
    # before parallel kbuild starts, using the vendor bin2c.pl byte layout.
    for chip in ("8197F", "8197G", "8822B"):
        inputs = target / "WlanHAL/Data" / chip
        for source in inputs.iterdir():
            if source.suffix.lower() not in (".bin", ".txt"):
                continue
            override = board / chip / source.name
            if override.is_file():
                shutil.copyfile(override, source)
            name = "data_" + source.stem
            data = source.read_bytes()
            rows = [", ".join(f"0x{b:02x}" for b in data[i:i+13])
                    for i in range(0, len(data), 13)]
            (target / (name + ".c")).write_text(
                "unsigned char " + name + "[] = {\n  " + ",\n  ".join(rows) + "};\n")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
