import fcntl, subprocess, re, sys
out = subprocess.check_output(["lsusb"]).decode()
m = re.search(r"Bus (\d+) Device (\d+): \S+ 0451:e018", out)
if not m:
    print("TI device not found in lsusb"); sys.exit(1)
path = f"/dev/bus/usb/{m.group(1)}/{m.group(2)}"
USBDEVFS_RESET = ord('U') << 8 | 20
with open(path, "wb") as f:
    fcntl.ioctl(f, USBDEVFS_RESET, 0)
print(f"USB reset OK ({path})")
