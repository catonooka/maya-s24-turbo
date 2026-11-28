#!/usr/bin/env python3
"""Read AMD SMN registers through the index/data pair at PCI 00:00.0 +0x60/+0x64 (the same door the
kernel's amd_smn_read() and zenpower use).  Only the index register is written (a pointer); every
other access is a read.  usage: sudo python3 smnread.py 0x50200 0x150200 ...
  family 19h (Zen 3) UMC channel regs: 0x050000 + ch << 20 + off   (0x100 UMC config, 0x80 DIMM cfg,
  0x200 MEMCLK ratio x3 in bits [6:0] (ZenStates Ddr4Timings.ReadRatio), 0x144 ?, 0x140 ?)"""
import subprocess, sys

def smn(addr):
    subprocess.run(['setpci', '-s', '00:00.0', '60.l=0x%08x' % addr], check=True, capture_output=True)
    r = subprocess.run(['setpci', '-s', '00:00.0', '64.l'], check=True, capture_output=True, text=True)
    return int(r.stdout.strip(), 16)

if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == 'umc':
        # per channel: ratio (0x200), umc config (0x100), dimm cfg (0x80), 0x144, 0x148, 0x14c
        for ch in range(8):
            base = 0x050000 + (ch << 20)
            v = {off: smn(base + off) for off in (0x200, 0x100, 0x080, 0x140, 0x144, 0x148, 0x14c, 0xdf0)}
            ratio = (v[0x200] & 0x7f) / 3.0
            print('ch%d ratio_reg=0x%08x -> MEMCLK %.2f x BCLK(100) = %.0f MHz (%.0f MT/s) | umc_cfg=0x%08x dimm_cfg=0x%08x 140=%08x 144=%08x 148=%08x 14c=%08x df0=%08x' % (
                ch, v[0x200], ratio, ratio * 100, ratio * 200, v[0x100], v[0x080], v[0x140], v[0x144], v[0x148], v[0x14c], v[0xdf0]))
    else:
        for a in sys.argv[1:]:
            print('0x%08x = 0x%08x' % (int(a, 16), smn(int(a, 16))))
