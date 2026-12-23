"""Convert packaged Markdown demo material to DOCX (python-docx optional)."""
from pathlib import Path
from docx import Document
from .core import ROOT

def export(folder):
 src=ROOT/'deliverables'/folder/'material.md';dst=src.with_suffix('.docx');doc=Document()
 for line in src.read_text(encoding='utf-8').splitlines():
  if line.startswith('# '):doc.add_heading(line[2:],0)
  elif line.startswith('## '):doc.add_heading(line[3:],1)
  elif line.startswith('### '):doc.add_heading(line[4:],2)
  elif line.startswith('- '):doc.add_paragraph(line[2:],style='List Bullet')
  elif line.startswith('> '):doc.add_paragraph(line[2:],style='Quote')
  elif line.strip():doc.add_paragraph(line.replace('**','').replace('`',''))
 doc.save(dst);return dst
if __name__=='__main__':
 import sys
 for x in sys.argv[1:]:print(export(x))
