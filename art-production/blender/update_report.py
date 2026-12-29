"""Refresh the results table in the building production report from production_table.py."""
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
PAGE = os.path.join(REPO, "website/content/asset-production/production-report.mdx")
table = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "production_table.py")],
                       capture_output=True, text=True, check=True).stdout.strip()
s = open(PAGE).read()
s = re.sub(r"(\{/\* production-table:start \*/\}\n).*?(\{/\* production-table:end \*/\})",
           lambda m: m.group(1) + table + "\n" + m.group(2), s, flags=re.S)
open(PAGE, "w").write(s)
print("updated", PAGE)
