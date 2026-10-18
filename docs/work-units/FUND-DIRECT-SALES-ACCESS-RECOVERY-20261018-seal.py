"""Seal final research outputs; exclude only this generated hash manifest itself."""
import hashlib,json,pathlib
D=pathlib.Path(__file__).resolve().parent;P='FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018'
def seal():
    files=list(D.glob(P+'*'))+list((D/'evidence'/P).glob('*'))+[D/'.gitattributes']
    files+=[D/'FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv',D/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-ACCESS-RECOVERY.csv',D/'FUND-NAV-SOURCE-NEXT-INPUT-20261018-ACCESS-RECOVERY.csv']
    files+=list(D.glob('FUND-OFFICIAL-SOURCE-CHANNEL-*-20261018-ACCESS-RECOVERY.*'))
    hashes={f.relative_to(D).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(set(files)) if f.is_file() and f.name!=P+'-sha256.json'}
    output=dict(algorithm='SHA256',scope='all work-unit outputs, executable research sources, review, validation, and captured raw/text/PNG evidence',self_hash_excluded=True,files=hashes)
    dest=D/(P+'-sha256.json');dest.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for n,h in hashes.items():assert hashlib.sha256((D/n).read_bytes()).hexdigest()==h,n
    print(json.dumps(dict(files=len(hashes),manifest=dest.name,manifest_sha256=hashlib.sha256(dest.read_bytes()).hexdigest()),indent=2))
if __name__=='__main__':seal()
