"""Read the main text piece table from retained, unencrypted Word97 CFB files.

No macros, fields, links or application code are executed. Raw bodies stay intact.
Only the main-document character range is used; extraction provenance is explicit.
"""
import hashlib, json, struct
from pathlib import Path
D=Path(__file__).resolve().parent
P='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017'

def extract(data):
    assert data[:8] == bytes.fromhex('d0cf11e0a1b11ae1')
    u16=lambda b,o:struct.unpack_from('<H',b,o)[0]
    u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
    sector_size=1<<u16(data,30)
    assert sector_size==512 and u32(data,44)<=109
    def sector(n):return data[(n+1)*sector_size:(n+2)*sector_size]
    fat=[]
    for n in struct.unpack_from('<109I',data,76)[:u32(data,44)]:
        fat.extend(struct.unpack('<128I',sector(n)))
    def chain(n):
        seen=set();out=bytearray()
        while n<0xfffffffa:
            assert n not in seen and n<len(fat);seen.add(n)
            out.extend(sector(n));n=fat[n]
        return bytes(out)
    directory=chain(u32(data,48));streams={}
    for i in range(0,len(directory),128):
        ent=directory[i:i+128];ln=u16(ent,64)
        if ln and ent[66]==2:
            name=ent[:ln-2].decode('utf-16le');size=struct.unpack_from('<Q',ent,120)[0]
            # All streams consumed below must use the ordinary FAT (not mini FAT).
            streams[name]=(u32(ent,116),size)
    def stream(name):
        start,size=streams[name];assert size>=4096,(name,size)
        return chain(start)[:size]
    word=stream('WordDocument');assert u16(word,0)==0xa5ec
    flags=u16(word,10);assert not flags&0x100,'encrypted Word file'
    table=stream('1Table' if flags&0x200 else '0Table')
    pos=32;csw=u16(word,pos);pos+=2+csw*2
    cslw=u16(word,pos);pos+=2
    ccp_text=u32(word,pos+12);pos+=cslw*4
    count=u16(word,pos);pos+=2;assert count>33
    fc_clx,lcb_clx=struct.unpack_from('<II',word,pos+33*8)
    clx=table[fc_clx:fc_clx+lcb_clx];p=0
    while clx[p]==1:p+=3+u16(clx,p+1)
    assert clx[p]==2;p+=1
    size=u32(clx,p);p+=4;plc=clx[p:p+size]
    assert (size-4)%12==0
    n=(size-4)//12;cps=struct.unpack_from('<'+'I'*(n+1),plc)
    text=[]
    for i in range(n):
        if cps[i]>=ccp_text:break
        chars=min(cps[i+1],ccp_text)-cps[i]
        fc=u32(plc,4*(n+1)+8*i+2)
        compressed=bool(fc&0x40000000);offset=fc&0x3fffffff
        if compressed:offset//=2
        raw=word[offset:offset+chars*(1 if compressed else 2)]
        text.append(raw.decode('cp1252' if compressed else 'utf-16le',errors='strict'))
    result=''.join(text)
    assert len(result)==ccp_text
    return result.replace('\r','\n').replace('\x07','\t'),dict(ccp_text=ccp_text,pieces=n,streams={k:v[1] for k,v in streams.items()},method='CFB FAT + Word97 FIB fcClx main-document PlcPcd; no execution')

def main():
    log={x['request_id']:x for x in map(json.loads,(D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines())}
    specs=[(rid,log[rid]['raw_path']) for rid in ['C0055','C0056']]
    import importlib.util
    sp=importlib.util.spec_from_file_location('old',D/'FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-common.py');c=importlib.util.module_from_spec(sp);sp.loader.exec_module(c)
    specs.append(('A0038',c.records()['A0038']['raw_path']))
    provenance={}
    for rid,raw_path in specs:
        raw=(D/raw_path).read_bytes();txt,meta=extract(raw)
        name='evidence/'+P+'/'+hashlib.sha256(raw).hexdigest()+'.word-main.txt'
        (D/name).write_bytes(txt.encode('utf-8'))
        provenance[rid]=dict(raw_path=raw_path,body_sha256=hashlib.sha256(raw).hexdigest(),text_path=name,text_sha256=hashlib.sha256((D/name).read_bytes()).hexdigest(),**meta)
        print(rid,meta['ccp_text'],txt[:120].replace('\n',' '))
    (D/(P+'-doc-extraction.json')).write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()
