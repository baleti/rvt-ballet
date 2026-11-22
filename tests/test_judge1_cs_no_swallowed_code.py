"""tools/rvt_judge1.cs: no '//' line comment may swallow a statement on the same line. 2026-11-22 (c3x-opusjudge): a comment inserted before
outp.AppendLine("RB ...") silently removed every location readback, so every judge FAILed its location/absence checks (1da3bca..fix)."""
import os, re
CS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_judge1.cs')
bad = []
for n, l in enumerate(open(CS), 1):
    code = re.sub(r'"(\\.|[^"\\])*"', '""', l)      # string literals may contain '//' (paths, URLs)
    if '//' in code and re.search(r'\b(outp|log)\.AppendLine\(|\bvar\s+\w+\s*=|;\s*$', code.split('//', 1)[1].strip()): bad.append((n, l.strip()[:100]))
assert not bad, bad
assert 'outp.AppendLine("RB " + s + " loc="' in re.sub(r'//.*', '', open(CS).read()), 'RB readback line missing or commented out'
print('judge1.cs: no swallowed statements, RB readback present')
