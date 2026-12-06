"""Print a quick profile of master_environmental_dataset.csv.

Usage: python scripts/profile_dataset.py master_environmental_dataset.csv
"""
import sys,pandas as pd,numpy as np
sys.stdout.reconfigure(encoding='utf-8')
pd.set_option('display.width',250); pd.set_option('display.max_columns',40); pd.set_option('display.max_rows',300)
df=pd.read_csv(sys.argv[1],low_memory=False)
df['d']=pd.to_datetime(df.SnapshotDate,format='%m/%d/%Y')
print("== host constants"); print(df.groupby('Host')[['Hardware','PUE','WUE (Site)','WUE (Source)','CIF']].agg(lambda s: sorted(s.dropna().unique().tolist())).to_string())
print("== companies"); print(df.groupby('Company').agg(models=('Model','nunique'),rows=('Model','size')).to_string())
print("== dtype object numeric-ish"); print([c for c in df.columns if df[c].dtype==object and c not in ['SnapshotDate','Model','API ID','Company','Size','Hardware','Host','length','ContextWindow']])
print("== tokens/s sample"); print(df['MedianTokens/s'].dropna().astype(str).sample(8,random_state=0).tolist())
print("== models per snapshot"); c=df[df.length=='Medium'].groupby('d').Model.nunique(); print(c.describe().to_string()); print(c.iloc[[0,-1]].to_string())
print("== length ratio energy (combined)"); p=df.pivot_table(index=['d','Model'],columns='length',values='Mean Combined Energy (Wh)'); print((p.div(p['Short'],axis=0)).median().to_string())
print("== does a model's energy change over time? median CV across dates (Medium)")
g=df[df.length=='Medium'].groupby('Model')['Mean Combined Energy (Wh)']; cv=(g.std()/g.mean()).dropna(); print(cv.describe().to_string())
last=df[(df.d==df.d.max())&(df.length=='Medium')]
cols=['Model','Company','Size','Host','Artificial Analysis Intelligence Index','MedianTokens/s','First AnswerToken (s)','Mean Combined Energy (Wh)','Mean Combined Carbon (gCO2e)','Mean Combined Water (Site & Source, mL)']
print("== latest snapshot, Medium, n=",len(last)); print(last[cols].sort_values('Mean Combined Energy (Wh)').round(3).to_string(index=False))
print("== energy range latest", last['Mean Combined Energy (Wh)'].min(), last['Mean Combined Energy (Wh)'].max())
print("== corr AAII vs energy latest", last[['Artificial Analysis Intelligence Index','Mean Combined Energy (Wh)']].corr().iloc[0,1])
print("== missing"); print((df.isna().mean()*100).round(1).sort_values(ascending=False).head(24).to_string())
