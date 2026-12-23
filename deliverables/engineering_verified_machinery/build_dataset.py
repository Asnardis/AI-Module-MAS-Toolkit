"""Regenerate the original, fully synthetic teaching tables; no real machine data."""
import csv
from pathlib import Path

ROOT=Path(__file__).parent
measurements=[]
components=[]
for i in range(80):
    vibration=round(0.35+(i%11)*0.075+(0.65 if i%17 in (0,1) else 0),3)
    temperature=round(42+(i%13)*1.8+(8 if i%19==0 else 0),1)
    load=round(35+(i*17)%61,1)
    condition=int(vibration>=1.05 or temperature>=60)
    measurements.append({'sample_id':f'M{i:03d}','minute':i*15,'vibration_mm_s':vibration,
                         'temperature_c':temperature,'load_pct':load,'needs_inspection':condition})
    components.append({'sample_id':f'M{i:03d}','machine_zone':['feed','drive','frame','output'][i%4],
                       'component_family':['bearing','motor','housing','coupling'][i%4],
                       'inspection_group':f'G{(i%8)+1:02d}'})
for filename,rows in [('measurements.csv',measurements),('components.csv',components)]:
    with (ROOT/filename).open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
print(f'synthetic_measurements={len(measurements)} synthetic_components={len(components)}')
