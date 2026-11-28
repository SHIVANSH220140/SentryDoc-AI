"""List unfilled [PLACEHOLDER] markers in public pages. Run before launch; exit 1 if any remain."""
import re, sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent / "content"
n = 0
for f in sorted(root.glob("*.html")):
    for m in re.finditer(r'<span class="ph">(.*?)</span>', f.read_text(), re.S):
        print(f"{f.name}: {m.group(1)}"); n += 1
print(f"{n} placeholder(s) remaining"); sys.exit(1 if n else 0)
