p = '/home/sandbox/work/khosht/README.md'
s = open(p, encoding='utf-8').read()
import re
bad = {}
for ch in s:
    o = ord(ch)
    if o in (0x200c, 0x200d, 0x200e, 0x200f, 0xfeff, 0xfffd, 0x061c):
        bad[hex(o)] = bad.get(hex(o), 0) + 1
print('invisible chars:', bad)
for line in s.split('\n'):
    if 'مطابقة' in line or 'بانتظار' in line or 'تماما' in line:
        print(repr(line))
