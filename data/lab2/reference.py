"""Reproducible classroom example. Runs only on bundled synthetic CSV files."""
import csv
from pathlib import Path
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.dummy import DummyClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import precision_recall_fscore_support

root=Path(__file__).parent
with (root/'events.csv').open(encoding='utf-8',newline='') as f: events={r['event_id']:r for r in csv.DictReader(f)}
with (root/'asset_context.csv').open(encoding='utf-8',newline='') as f: assets={r['event_id']:r for r in csv.DictReader(f)}
rows=[]
for key,e in events.items():
 a=assets.get(key)
 if a: rows.append({'failed_logins':float(e['failed_logins']),'bytes_out':float(e['bytes_out']),'criticality':float(a['criticality']),'vibration_rms':float(a['vibration_rms']),'asset_group':a['asset_group'],'target':int(e['target'])})
X=pd.DataFrame([{k:v for k,v in r.items() if k!='target'} for r in rows]);y=[r['target'] for r in rows]
numeric=['failed_logins','bytes_out','criticality','vibration_rms'];categorical=['asset_group']
prep=ColumnTransformer([('n',make_pipeline(SimpleImputer(),StandardScaler()),numeric),('c',OneHotEncoder(handle_unknown='ignore'),categorical)])
Xt,Xv,yt,yv=train_test_split(X,y,test_size=.25,random_state=42,stratify=y)
def metrics(model):
 model.fit(Xt,yt);pred=model.predict(Xv);return precision_recall_fscore_support(yv,pred,average='binary',zero_division=0)
for name,model in [('majority',DummyClassifier(strategy='most_frequent')),('logistic',make_pipeline(prep,LogisticRegression(max_iter=1000,random_state=42)))]:
 p,r,f,_=metrics(model);print(f'{name}: precision={p:.3f} recall={r:.3f} f1={f:.3f}')
print(f'joined_rows={len(rows)} unmatched_event={len(set(events)-set(assets))} unmatched_asset={len(set(assets)-set(events))} positives={sum(y)}')
