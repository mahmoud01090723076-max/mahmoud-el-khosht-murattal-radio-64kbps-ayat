import sys
p = '/home/sandbox/work/khosht/README.md'
s = open(p, encoding='utf-8').read()
print('fffd before', s.count('\ufffd'))
s = s.replace('إطلا\ufffdقًا', 'إطلاقًا')
s = s.replace('\ufffd', '')
i = s.find('## ما لم يتحقق')
print(repr(s[i:i+300]))
open(p, 'w', encoding='utf-8').write(s)
print('fffd after', s.count('\ufffd'))
