"""Offline Wave3 research only. Fixed accepted R2 input; no network."""
import argparse
import collections
import csv
import hashlib
import io
import json
import pathlib
import re
import subprocess
import sys

MAIN="a949d88ca81d8994a033aa795a80c85876ac7181"
PARENT="2791666ca2c0c268bd3d6a656e92f9f4b6e37b47"
P2="FUND-EXCLUSION-WAVE2-R2-20261016"
PREFIX="FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016"
BOUNDARY="FUND-EXCLUSION-WAVE3-20261016-SP-NASDAQ-BOUNDARY.csv"
DOCS="docs/work-units/"
BRANCH="fund-exclusion-wave3-other-index-20261016"
ROOT=pathlib.Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
FAMILIES=("HANG_SENG_FAMILY","NIKKEI_TOPIX","EUROPE_INDEX","MSCI_FTSE_GLOBAL","DOW_RUSSELL_US_OTHER","SP_FAMILY_NON500","NASDAQ_FAMILY_NON100","OTHER_EXPLICIT_INDEX")
REASONS=("OTHER_INDEX_NAME_NOT_SPECIFIC","TARGET_INDEX_IDENTITY_AMBIGUOUS","BENCHMARK_ONLY","CUTOFF_CONFLICT","OFFICIAL_NAME_CONFLICT","ACTIVE_FUND_DEFERRED","NO_INDEX_EVIDENCE","OTHER")
FAMILY_REASONS=dict(zip(FAMILIES,("OFFICIAL_NAME_EXPLICIT_HANG_SENG_INDEX","OFFICIAL_NAME_EXPLICIT_JAPAN_INDEX","OFFICIAL_NAME_EXPLICIT_EUROPE_INDEX","OFFICIAL_NAME_EXPLICIT_GLOBAL_INDEX","OFFICIAL_NAME_EXPLICIT_US_OTHER_INDEX","OFFICIAL_NAME_EXPLICIT_SP_NON500_INDEX","OFFICIAL_NAME_EXPLICIT_NASDAQ_NON100_INDEX","OFFICIAL_NAME_EXPLICIT_OTHER_INDEX")))
FRAME=r"ETF|联接|指数|增强|交易型|INDEX"
FAMILY_TOKEN=r"S&P|SP500|标普|标准普尔|NASDAQ|纳斯达克|纳指"
ISSUERS=sorted("华泰柏瑞 景顺长城 国投瑞银 国联安 国寿安保 民生加银 前海开源 中信保诚 申万菱信 西部利得 华安 富国 华夏 广发 易方达 南方 北信瑞丰 嘉实 招商 中银 中金 银华 国泰海通 国泰君安 国泰 摩根 大成 博时 建信 工银瑞信 工银 汇添富 天弘 东财 西藏东财 西藏东财基金 鹏华 长城 华宝 宝盈 长安 交银 国海富兰克林 中邮 太平 汇丰晋信 华润元大 兴证全球 兴银 浙商 国联 鹏扬 万家 永赢 诺安 诺德 泰康 平安 恒生前海 中航 方正富邦 中融 宏利 安信 中欧 国金 长盛 华富 华商 华泰紫金 国新国证 山西证券 山证资管 光大保德信 长信 中信建投 中加 中庚 国投 UBS 国联民生 鹏安 人保 东方 红土创新 中信 中信证券".split(),key=len,reverse=True)
ISSUERS=sorted(ISSUERS+"南华 融通 鑫元 合煦智远 银河 上银 路博迈 兴业 浦银安盛 弘毅远方".split(),key=len,reverse=True)

def git(*args):return subprocess.check_output(["git",*args],cwd=ROOT)
def digest(b):return hashlib.sha256(b).hexdigest()
def packed(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"))
def norm(x):return re.sub(r"\s+","",x).upper().replace("（","(").replace("）",")").replace("－","-").replace("–","-").replace("＆","&")
def strip_issuer(n):
    for issuer in ISSUERS:
        if n.startswith(issuer):return n[len(issuer):].lstrip("-")
    return n
def index_body(n):
    n=strip_issuer(n)
    n=re.split(r"ETF|联接|指数|增强|交易型|INDEX|证券投资基金",n,maxsplit=1)[0]
    return re.sub(r"(?:基金|发起式|发起|量化|策略|型)$","",n).strip("-()")
def identity(x):
    x=norm(x).replace("标准普尔","标普").replace("S&P","标普").replace("纳斯达克","NASDAQ").replace("纳指","NASDAQ")
    # Normalize English compound spelling without erasing numeric duration ranges.
    x=re.sub(r"(?<=[A-Z])-(?=[A-Z])","",x)
    x=x.replace("恒指港股通","恒生指数港股通").replace("EQUALWEIGHTED","等权重").replace("EQUALWEIGHT","等权重")
    return x.replace("指数","").replace("INDEX","")

def hit(text,obj,family,target=False):
    return {"matched_text":text,"identity":obj if target else identity(obj),"family":family,"target":target}

def resolve_index(text,structured=False):
    n=norm(text);s=strip_issuer(n)
    framed=structured or bool(re.search(FRAME,s))
    # Active product words are not converted into index mandates by a provider token.
    if re.search(r"混合|灵活配置|精选股票|优选股票|量化股票|收益增强",s) and not re.search(r"ETF|指数|交易型",s):return []
    if n=="SP500":return [hit(n,"SP500","TARGET_SP500",True)]
    # Resolve full targets before general family rules, while recognizing derivatives.
    for pattern,target,family in ((r"(?:标普|标准普尔|S&P)-?500(?!\d)","SP500","SP_FAMILY_NON500"),(r"(?:NASDAQ|纳斯达克|纳指)-?100(?!\d)","NASDAQ100","NASDAQ_FAMILY_NON100")):
        m=re.search(pattern,s)
        if m:
            tail=re.split(r"ETF|联接|交易型|证券投资基金|基金|LOF",s[m.end():],maxsplit=1)[0]
            prefix=s[max(0,m.start()-20):m.start()]
            derivative_scope=re.sub(r"(?<=[A-Z])-(?=[A-Z])","",tail+prefix)
            derivative=re.search(r"等权|EQUALWEIGHT|ESG|低波|LOWVOL|红利|DIVIDEND|成长|GROWTH|价值|VALUE|行业|SECTOR|医疗|HEALTH|生物|BIOTECH|科技|TECH(?:NOLOGY)?|信息技术|能源|ENERGY|消费|CONSUMER|金融|FINANCIAL|UTILIT|COMMUNICATION|MATERIALS|REALESTATE|INDUSTRIALS|QUALITY|MOMENTUM|FACTOR|SUSTAIN|可持续|TOP\d+|精选|优选",derivative_scope)
            if derivative:
                return [hit(m.group()+tail,target+":"+identity(tail or prefix),family)] if framed else []
            # Unknown qualifiers do not establish either the full target or a
            # concrete derived index. Only known fund/currency/return suffixes
            # may accompany the exact full-index identity.
            benign=re.sub(r"(?:A/C|A|C|E|I|Y)$","",tail)
            benign=re.sub(r"NETTOTALRETURN|TOTALRETURN|PRICERETURN|CURRENCYHEDGED|HEDGED|INDEX|QDII|FOF|USD|CNY|RMB|HKD|EUR|JPY|NTR|TR|净总收益|净收益|总收益|全收益|价格|人民币|美元|港币|欧元|日元|现汇|现钞|汇率对冲|货币对冲|对冲|指数|发起式|发起|量化增强|增强|型|份额","",benign)
            benign=re.sub(r"[().\-]","",benign)
            if not re.fullmatch(r"(?:A/C|[ACEIY])?",benign):return []
            return [hit(m.group(),target,"TARGET_"+target,True)]
    # Family alone is not an identity. Require an identified non-target component.
    if re.search(r"S&P|标普|标准普尔",s):
        m=re.search(r"(?:S&P|标普|标准普尔)(.+)",s)
        body=index_body(m.group(1)) if m else ""
        if framed and re.search(r"中国|香港|港股|全球|生物|医疗|医药|能源|消费|科技|信息|红利|低波|REIT|400|600|MIDCAP|SMALLCAP|HEALTH|ENERGY|TECH|DIVIDEND|CHINA|GLOBAL|\d{2,}",body):
            return [hit(m.group(),"标普"+body,"SP_FAMILY_NON500")]
        return []
    if re.search(r"NASDAQ|纳斯达克|纳指",s):
        m=re.search(r"(?:NASDAQ|纳斯达克|纳指)(.+)",s);body=index_body(m.group(1)) if m else ""
        if framed and re.search(r"生物|BIOTECH|综合|COMPOSITE|NEXTGENERATION|下一代|新一代|科技|医疗|行业|\d{2,}",body):
            return [hit(m.group(),"NASDAQ"+body,"NASDAQ_FAMILY_NON100")]
        return []
    if not framed:return []
    if "上证指数" in s:return [hit("上证指数","上证综合指数","OTHER_EXPLICIT_INDEX")]
    for pat,obj in ((r"(?:日经|NIKKEI)-?225","日经225"),(r"TOPIX|东证(?:股价)?指数","TOPIX")):
        m=re.search(pat,s)
        if m:return [hit(m.group(),obj,"NIKKEI_TOPIX")]
    for pat in (r"DAX(?:\d+)?",r"CAC-?40",r"EUROSTOXX\d*|STOXXEUROPE\d*",r"(?:富时|FTSE)(?:英国)?100"):
        m=re.search(pat,s)
        if m:return [hit(m.group(),m.group(),"EUROPE_INDEX")]
    if "恒生" in s or "恒指" in s:
        m=re.search(r"恒生(?!前海).*|恒指港股通.*",s)
        if m:
            body=index_body(m.group())
            if body=="恒生":body="恒生指数"
            return [hit(m.group(),body,"HANG_SENG_FAMILY")]
    m=re.search(r"MSCI(.+)",s)
    if m:
        body=index_body(m.group(1))
        if len(body)>=2 and body not in ("基金","股票","市场","ESG","质量","QUALITY","价值","VALUE","成长","GROWTH"):
            return [hit(m.group(),"MSCI"+body,"MSCI_FTSE_GLOBAL")]
        return []
    m=re.search(r"(?:FTSE|富时)(.+)",s)
    if m:
        body=index_body(m.group(1))
        if re.search(r"A50|中国国企开放共赢|中国A股自由现金流|ALLWORLD|ALL-WORLD|EMERGING|EUROPE|欧洲|新兴|全球",body):
            return [hit(m.group(),"FTSE"+body,"MSCI_FTSE_GLOBAL")]
        return []
    m=re.search(r"(?:道琼斯|DOWJONES)(?:工业平均|工业|INDUSTRIALAVERAGE|INDUSTRIAL)|(?:RUSSELL|罗素)(?:1000|2000|3000)",s)
    if m:return [hit(m.group(),m.group(),"DOW_RUSSELL_US_OTHER")]
    m=re.search(r"美国(?:科技|消费|医疗|能源|互联网)(?:\d*)",s)
    if m:return [hit(m.group(),m.group(),"DOW_RUSSELL_US_OTHER")]
    # Explicit provider/index name and thematic ETFs are different evidence classes.
    m=re.search(r"(?:中证|上证|深证|国证|华证|中债|沪深|北证|科创|创业板|沪港深|沪深港|港股通|香港|央视|CES|中概互联|道琼斯)(.+)",s)
    if m:
        body=index_body(m.group())
        provider=re.match(r"中证|上证|深证|国证|华证|中债|沪深|北证|科创|创业板|沪港深|沪深港|港股通|香港|央视|CES|中概互联|道琼斯",body).group()
        specific=body[len(provider):]
        if len(specific)>=2 and specific not in ("中国","中华","A股","股票","市场","主题","基金","ETF"):
            return [hit(m.group(),body,"OTHER_EXPLICIT_INDEX")]
    if "指数" in s:
        body=index_body(s)
        generic=bool(re.fullmatch(r"\d+|(?:中国)?A股|(?:中证|上证|深证|国证|华证|中债|沪深|北证|科创|创业板)(?:中国|中华|A股|股票|市场|主题|基金)?",body))
        if len(body)>=2 and not generic and body not in ("股票","市场","基金","中国","中华","量化","增强","投资级信用","同业存单"):
            return [hit(body+"指数",body,"OTHER_EXPLICIT_INDEX")]
    # These named composite/strategy indices remain concrete without the provider.
    m=re.search(r"(?:湾创100|创精选88|双创龙头|大数据(?:100|300)|财经50|红利低波100|深创(?:100|龙头)|科创综指)",s)
    return [hit(m.group(),m.group(),"OTHER_EXPLICIT_INDEX")] if m else []

def safeguards():
    for n,target in (("某标普500ETF","SP500"),("某S&P 500ETF","SP500"),("某NASDAQ-100ETF","NASDAQ100"),("某纳指100ETF联接","NASDAQ100")):
        assert resolve_index(n)[0]["identity"]==target,n
    for n in ("某标普500等权重ETF","某S&P 500 ESG指数","某纳斯达克100等权重ETF","某NASDAQ-100 ESG ETF","某纳斯达克生物科技ETF","某Nasdaq Next Generation 100指数"):
        assert resolve_index(n) and all(not x["target"] for x in resolve_index(n)),n
    for n in ("某恒生科技ETF联接","某日经225ETF","某德国DAXETF","某MSCI World指数","某富时中国A50指数","某中证AH经济蓝筹股票指数","某国证石油天然气ETF","某云计算指数增强"):
        assert resolve_index(n) and all(not x["target"] for x in resolve_index(n)),n
    for n in ("某香港精选股票","某美国科技股票","某恒生前海消费混合","某MSCIETF联接","某富时ETF","某LOF","某能源ETF","某收益增强混合","某中证1000优选股票"):
        assert not resolve_index(n),n
    for n in ("宏利500指数增强(LOF)","国金300指数增强","万家180指数","建信中证A股指数增强","华安中国A股增强指数","路博迈中证A股指数增强"):
        assert not resolve_index(n),n
    assert resolve_index("华泰紫金同存AAA指数7天持有发起")[0]["identity"]=="同存AAA"
    for n in ("某STOXXETF","某MSCIESGETF","某MSCI质量ETF"):
        assert not resolve_index(n),n
    assert identity("中债1-5年国开债")!=identity("中债15年国开债")
    for n in ("S&P 500 Consumer Staples ETF","S&P 500 Financials ETF","S&P 500 Utilities ETF","S&P 500 Communication Services ETF","S&P 500 Equal-Weight ETF","NASDAQ-100 Equal-Weighted ETF","S&P 500 Materials Index","S&P 500 Quality Index","NASDAQ-100 Low-Volatility Index"):
        assert resolve_index(n) and all(not x["target"] for x in resolve_index(n)),n
    for n in ("S&P 500 Custom Variant Index","NASDAQ-100 Unknown Variant ETF"):
        assert not resolve_index(n),n
    assert resolve_index("建信纳斯达克100指数（QDII）A人民币")[0]["identity"]=="NASDAQ100"
    print("RESOLVER_SAFEGUARDS=PASS")


def load_inputs():
    assert git("rev-parse","origin/main").decode().strip()==MAIN,"BLOCKED_BY_MAIN_DRIFT"
    helper_path=DOCS+P2+"-classifier.py";helper_bytes=git("show",PARENT+":"+helper_path)
    helper={"__name__":"fixed_r2_provenance_helper"}
    exec(compile(helper_bytes,helper_path,"exec"),helper)
    # This inherited routine validates official-name provenance, not the Wave3 cohort.
    _,observations,structured,targets,negatives,_=helper["gather"]()
    source=helper["read"](P2+"-remaining.csv",PARENT)
    meta=helper["read"](P2+".json",PARENT)
    review=helper["read"](P2+"-accuracy-review.json",PARENT)
    prior_rows=helper["read"](P2+"-evidence.csv",PARENT)
    assert meta["result"]=="FUND_EXCLUSION_WAVE2_R2_COMPLETE" and meta["independent_accuracy_review"]==review["status"]=="PASS"
    assert meta["stable_artifact_bindings"]==review["reviewed_stable_artifact_bindings"]
    for b in meta["stable_artifact_bindings"]:
        raw=git("show",PARENT+":"+b["path"])
        assert digest(raw)==b["sha256"] and len(raw)==b["bytes"]
    I={r["primary_code"] for r in source}
    assert len(source)==len(I)==7452 and all(re.fullmatch(r"\d{6}",c) for c in I)
    assert sum(r["wave2_r2_ambiguity_reason"]=="OTHER_INDEX_DEFERRED_TO_WAVE3" for r in source)==395
    assert not I & (set(targets)|negatives)
    prior={r["primary_code"]:r for r in prior_rows if r["row_role"]=="WAVE1_INPUT" and r["primary_code"] in I}
    assert set(prior)==I and all(prior[c]["hard_exclusion"]=="FALSE" for c in I)
    observations={c:observations[c] for c in sorted(I|set(targets)|negatives)}
    helper_binding={"source_sha":PARENT,"path":helper_path,"sha256":digest(helper_bytes),"bytes":len(helper_bytes),"git_blob_oid":git("rev-parse",PARENT+":"+helper_path).decode().strip()}
    return source,observations,structured,targets,negatives,prior,helper,helper_binding


def name_hits(code,observations):
    out=[]
    for o in observations[code]:
        for x in resolve_index(o["name"]):out.append(dict(x,evidence_level="A",observation=o,reason=FAMILY_REASONS.get(x["family"],"TARGET_PROTECTED")))
    return out


def structured_hits(code,structured):
    out=[]
    for s in structured.get(code,[]):
        # A comparator, even one naming an index, is never a product mandate.
        if s.get("label")=="业绩比较基准":continue
        if "index_name" in s:text=s["index_name"]
        elif s.get("label")=="标的指数":text=s["text"]
        else:continue
        for x in resolve_index(text,True):
            out.append(dict(x,evidence_level=s["evidence_level"],structured=s,
                reason="TARGET_PROTECTED" if x["target"] else "STRUCTURED_EXPLICIT_OTHER_INDEX" if s["evidence_level"]=="B" else "LEGAL_EXPLICIT_OTHER_INDEX"))
    return out


def classify(code,observations,structured,prior):
    nh=name_hits(code,observations);sh=structured_hits(code,structured);hits=nh+sh
    target_hits=[x for x in hits if x["target"]];other_hits=[x for x in hits if not x["target"]]
    names=sorted({o["name"] for o in observations[code]})
    structures=set();active=False
    for name in names:
        n=norm(name)
        a=bool(re.search(r"混合|灵活配置|股票",n)) and not re.search(r"ETF|指数|交易型",n)
        active|=a
        if "联接" in n:structures.add("FEEDER")
        elif re.search(r"ETF|交易型开放式",n):structures.add("ETF")
        elif "指数" in n:structures.add("INDEX")
        elif a:structures.add("ACTIVE")
    conflicts=[]
    p=prior.get(code,{})
    if p.get("cutoff_conflict")=="TRUE":
        conflicts.append({"type":"INHERITED_R2_MATERIAL_CONFLICT","detail":json.loads(p["conflict_detail"])})
    distinct={x["identity"] for x in nh}
    if len(distinct)>1:conflicts.append({"type":"OFFICIAL_NAMES_ASSERT_DIFFERENT_CONCRETE_INDICES","identities":sorted(distinct)})
    if other_hits and active:conflicts.append({"type":"ACTIVE_VS_INDEX_PRODUCT_NAME"})
    if "FEEDER" in structures and structures & {"ETF","INDEX"}:conflicts.append({"type":"FEEDER_VS_DIRECT_INDEX_NAME","structures":sorted(structures)})
    for x in sh:
        if distinct and x["identity"] not in distinct:
            conflicts.append({"type":"NAME_VS_OWN_STRUCTURED_INDEX_IDENTITY","name_identities":sorted(distinct),"structured_identity":x["identity"],"field":x["structured"]})
    unresolved_family=any(re.search(FAMILY_TOKEN,norm(n)) and not resolve_index(n) for n in names)
    target_numeric_ambiguous=any(index_body(norm(n)) in ("100","500") and re.search(FRAME,norm(n)) for n in names)
    protected=bool(target_hits)
    chosen=None
    if other_hits and not protected and not conflicts and not unresolved_family:
        chosen=min(other_hits,key=lambda x:(0 if x["evidence_level"]=="A" else 1,x.get("observation",{}).get("priority",3),
            x.get("observation",{}).get("name_source",x.get("structured",{}).get("evidence_ref","")),x.get("observation",{}).get("source_ref","")))
    reason="";keep_reason=""
    if chosen is None:
        if conflicts:
            cutoff=p.get("ambiguity_reason")=="CUTOFF_CONFLICT" or any(o["priority"]<=1 and resolve_index(o["name"]) for o in observations[code])
            reason="CUTOFF_CONFLICT" if cutoff else "OFFICIAL_NAME_CONFLICT"
            keep_reason="CUTOFF_OR_INDEX_IDENTITY_CONFLICT"
        elif protected:reason="OTHER";keep_reason="KEEP_TARGET_PROTECTED"
        elif unresolved_family or target_numeric_ambiguous:reason="TARGET_INDEX_IDENTITY_AMBIGUOUS";keep_reason=reason
        elif active:reason="ACTIVE_FUND_DEFERRED";keep_reason=reason
        elif any(s.get("label")=="业绩比较基准" for s in structured.get(code,[])):reason="BENCHMARK_ONLY";keep_reason=reason
        elif any(re.search(r"指数|ETF|联接|MSCI|富时|恒生|NASDAQ|标普|日经|TOPIX",norm(n)) for n in names):reason="OTHER_INDEX_NAME_NOT_SPECIFIC";keep_reason=reason
        else:reason="NO_INDEX_EVIDENCE";keep_reason=reason
    return {"primary_code":code,"hard_exclusion":chosen is not None,"chosen":chosen,"target_protection":protected,
        "resolved_index_identities":sorted({x["identity"] for x in hits}),"conflicts":conflicts,"cutoff_conflict":bool(conflicts),
        "ambiguity_reason":reason,"keep_reason":keep_reason,"raw_name_hits":nh,"structured_hits":sh}


def gate_safeguards():
    def obs(n):return {"name":n,"priority":1,"name_source":"test","source_field":"official_name","source_ref":"test"}
    def check(names,st=None):return classify("000000",{"000000":[obs(n) for n in names]},{"000000":st or []},{})
    assert check(["某恒生科技ETF联接"])["hard_exclusion"]
    assert check(["某标普500等权重ETF"])["hard_exclusion"]
    assert not check(["某纳斯达克100ETF"])["hard_exclusion"]
    assert not check(["某标普500ETF","某标普500ESGETF"])["hard_exclusion"]
    assert check(["某恒生科技ETF","某恒生医疗ETF"])["keep_reason"]=="CUTOFF_OR_INDEX_IDENTITY_CONFLICT"
    assert not check(["某香港成长混合"],[{"label":"业绩比较基准","text":"恒生科技指数","evidence_level":"C","evidence_ref":"test"}])["hard_exclusion"]
    assert check(["某ETF"],[{"index_name":"恒生科技指数","evidence_level":"B","evidence_ref":"test"}])["hard_exclusion"]
    assert not check(["某恒生科技ETF"],[{"index_name":"SP500","evidence_level":"B","evidence_ref":"test"}])["hard_exclusion"]
    assert not check(["某恒生科技ETF"],[{"index_name":"恒生医疗指数","evidence_level":"B","evidence_ref":"test"}])["hard_exclusion"]
    print("GATE_SAFEGUARDS=PASS")


def diagnostic(source,observations):
    raw=[]
    for r in source:
        code=r["primary_code"];seen=set()
        for x in sorted(name_hits(code,observations),key=lambda x:(x["observation"]["priority"],x["observation"]["name_source"],x["observation"]["source_ref"])):
            if x["target"] or x["family"] in seen:continue
            seen.add(x["family"]);o=x["observation"]
            raw.append({"primary_code":code,"official_name":o["name"],"name_source":o["name_source"],"source_field":o["source_field"],"source_ref":o["source_ref"],
                "family":x["family"],"identity":x["identity"],"matched_text":x["matched_text"],"previous_reason":r["wave2_r2_ambiguity_reason"]})
    sets={f:{r["primary_code"] for r in raw if r["family"]==f} for f in FAMILIES}
    previous={r["primary_code"] for r in source if r["wave2_r2_ambiguity_reason"]=="OTHER_INDEX_DEFERRED_TO_WAVE3"}
    new={r["primary_code"] for r in raw}-previous
    data={"stage":"RAW_OFFICIAL_NAME_DIAGNOSTIC_BEFORE_CONFLICT_AND_TARGET_GATES","input_rows":7452,
        "counts":{f:len(sets[f]) for f in FAMILIES},"previously_deferred_other_index":len(previous),
        "newly_discovered_other_index_candidates":len(new),"newly_discovered_codes":sorted(new),
        "raw_candidate_unique_codes":len({r["primary_code"] for r in raw}),
        "first100_by_family":{f:[r for r in raw if r["family"]==f][:100] for f in FAMILIES},"all_raw_name_hits":raw}
    write_json(PREFIX+"-diagnostic.json",data)
    return data


def write_json(name,data):
    (ROOT/DOCS/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
def write_csv(name,rows,columns):
    with (ROOT/DOCS/name).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,columns,lineterminator="\n");w.writeheader()
        for r in rows:w.writerow({k:packed(v) if isinstance(v,(dict,list)) else "TRUE" if v is True else "FALSE" if v is False else v for k,v in r.items()})
def saved(name):
    with (ROOT/DOCS/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def save(source,observations,structured,targets,negatives,prior,helper,helper_binding,dg,decisions):
    I={r["primary_code"] for r in source};E={c for c in I if decisions[c]["hard_exclusion"]};R=I-E
    def record(c):
        d=decisions[c];x=d["chosen"];o=x.get("observation") if x else None
        default=min(observations[c],key=lambda o:(o["priority"],o["name_source"],o["source_ref"]))
        o=o or default;s=x.get("structured") if x else None
        return {"primary_code":c,"official_name_at_decision":o["name"],"all_official_names":sorted({a["name"] for a in observations[c]}),
            "name_source":o["name_source"],"source_field":o["source_field"],"source_ref":o["name_source"]+"#"+o["source_ref"],
            "wave":"WAVE3_OTHER_INDEX","hard_exclusion":d["hard_exclusion"],"decision":"EXCLUDE_OTHER_INDEX" if x else "KEEP",
            "exclusion_class":"PROVEN_OTHER_INDEX" if x else "","exclusion_reason":x["reason"] if x else "",
            "index_family":x["family"] if x else "","explicit_non_target_token":x["matched_text"] if x else "",
            "resolved_index_identity":x["identity"] if x else "","all_resolved_index_identities":d["resolved_index_identities"],
            "evidence_level":x["evidence_level"] if x else "","evidence_type":"OFFICIAL_EXACT_CODE_INDEX_NAME" if x and not s else "OFFICIAL_OWN_STRUCTURED_INDEX" if x else "",
            "evidence_ref":s["evidence_ref"] if s else o["name_source"]+"#"+o["source_ref"] if x else "",
            "evidence_sha256_if_available":s.get("raw_sha256",{}) if s else {k:o[k] for k in ("source_sha","source_artifact_sha256","git_blob_oid")} if x else {},
            "target_protection":d["target_protection"],"cutoff_conflict":d["cutoff_conflict"],"conflict_detail":d["conflicts"],
            "ambiguity_reason":d["ambiguity_reason"],"keep_reason":d["keep_reason"],
            "previous_r2_reason":prior.get(c,{}).get("ambiguity_reason","CONTROL_OUTSIDE_INPUT"),"structured_observations":structured.get(c,[]),
            "raw_official_name_index_evidence":d["raw_name_hits"],"raw_own_structured_index_evidence":d["structured_hits"]}
    records=[record(r["primary_code"]) for r in source];columns=list(records[0])
    write_csv(PREFIX+"-excluded.csv",[r for r in records if r["hard_exclusion"]],columns)
    write_csv(PREFIX+"-ambiguous.csv",[r for r in records if not r["hard_exclusion"]],columns)
    remain=[dict(r,wave3_research_class="KEEP",wave3_hard_exclusion=False,wave3_ambiguity_reason=decisions[r["primary_code"]]["ambiguity_reason"]) for r in source if r["primary_code"] in R]
    write_csv(PREFIX+"-remaining.csv",remain,list(source[0])+["wave3_research_class","wave3_hard_exclusion","wave3_ambiguity_reason"])
    controls=[dict(record(c),row_role=targets.get(c,"NON_TARGET_PROVEN_CONTROL")) for c in sorted(set(targets)|negatives)]
    write_csv(PREFIX+"-evidence.csv",[dict(r,row_role="WAVE3_INPUT") for r in records]+controls,columns+["row_role"])
    boundary=[]
    for r in source:
        c=r["primary_code"];d=decisions[c];texts=[]
        for o in observations[c]:
            if re.search(FAMILY_TOKEN,norm(o["name"])):texts.append({"text":o["name"],"role":"OFFICIAL_NAME","ref":o["name_source"]+"#"+o["source_ref"]})
        for s in structured.get(c,[]):
            text=s.get("index_name",s.get("text",""))
            if re.search(FAMILY_TOKEN,norm(text)):texts.append({"text":text,"role":s.get("label","OWN_INDEX_FIELD"),"ref":s["evidence_ref"]})
        if not texts:continue
        kind="EXCLUDE_OTHER_INDEX" if d["hard_exclusion"] else "KEEP_TARGET_PROTECTED" if d["target_protection"] and not d["conflicts"] else "AMBIGUOUS_KEEP"
        boundary.append({"primary_code":c,"official_name":sorted({o["name"] for o in observations[c]}),"matched_text":texts,
            "resolved_index_identity":d["resolved_index_identities"],"target_family":sorted({"SP_FAMILY" if re.search(r"S&P|SP500|标普|标准普尔",norm(t["text"])) else "NASDAQ_FAMILY" for t in texts}),
            "decision":kind,"reason":d["chosen"]["reason"] if d["chosen"] else d["keep_reason"],
            "target_protection":d["target_protection"],"cutoff_conflict":d["cutoff_conflict"]})
    boundary_columns=("primary_code","official_name","matched_text","resolved_index_identity","target_family","decision","reason","target_protection","cutoff_conflict")
    write_csv(BOUNDARY,boundary,boundary_columns)
    # Verify what was actually written, including original strings and source order.
    er=saved(PREFIX+"-excluded.csv");rr=saved(PREFIX+"-remaining.csv");ar=saved(PREFIX+"-ambiguous.csv");br=saved(BOUNDARY)
    ES={r["primary_code"] for r in er};RS={r["primary_code"] for r in rr}
    assert len(er)==len(ES)==len(E) and len(rr)==len(RS)==len(R) and ES==E and RS==R and not ES&RS and ES|RS==I
    assert len(er)+len(rr)==7452 and len(ar)==len(R) and {r["primary_code"] for r in ar}==R
    original={r["primary_code"]:r for r in source}
    assert all(all(r[k]==original[r["primary_code"]][k] for k in source[0]) for r in rr)
    assert [r["primary_code"] for r in rr]==[r["primary_code"] for r in source if r["primary_code"] not in E]
    assert all(r["hard_exclusion"]=="TRUE" and r["cutoff_conflict"]==r["target_protection"]=="FALSE" and r["evidence_level"] in ("A","B","C") for r in er)
    reason_counts=collections.Counter(r["ambiguity_reason"] for r in ar);bc=collections.Counter(r["decision"] for r in br)
    assert sum(reason_counts.values())==len(R) and not set(reason_counts)-set(REASONS)
    stable_names=[PREFIX+s for s in ("-classifier.py","-diagnostic.json","-excluded.csv","-remaining.csv","-ambiguous.csv","-evidence.csv")]+[BOUNDARY]
    bindings=[{"path":DOCS+n,"sha256":digest((ROOT/DOCS/n).read_bytes()),"bytes":(ROOT/DOCS/n).stat().st_size} for n in stable_names]
    review_path=ROOT/DOCS/(PREFIX+"-accuracy-review.json");review=None
    if review_path.exists():
        review=json.loads(review_path.read_text(encoding="utf-8-sig"))
        assert review["status"]=="PASS" and review["reviewed_stable_artifact_bindings"]==bindings,"Stale independent accuracy review"
    summary={"result":"FUND_EXCLUSION_WAVE3_OTHER_INDEX_COMPLETE" if review else "AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW",
        "source_main_sha":MAIN,"wave2_r2_sha":PARENT,"input_rows":len(source),"input_unique_codes":len(I),"fixed_cutoff":"2026-06-30",
        "input_authority":"Fixed R2 remaining.csv Git blob only; inherited Wave1 reads validate name provenance, never rebuild cohort",
        "diagnostic_counts":dg["counts"],"previously_deferred_other_index":395,"newly_discovered_other_index_candidates":dg["newly_discovered_other_index_candidates"],
        "new_candidate_definition":"Unique raw official-name other-index hits outside the 395 prior OTHER_INDEX_DEFERRED_TO_WAVE3 codes, before exclusion gates",
        "proven_other_index":len(E),"wave3_excluded":len(E),"wave3_remaining":len(R),"ambiguous_wave3":len(ar),
        "ambiguity_reason_counts":{k:reason_counts[k] for k in REASONS},
        "excluded_family_counts":dict(collections.Counter(r["index_family"] for r in er)),"excluded_evidence_level_counts":dict(collections.Counter(r["evidence_level"] for r in er)),
        "sp_nasdaq_boundary":{"rows":len(br),"target_protected":bc["KEEP_TARGET_PROTECTED"],"other_family_excluded":bc["EXCLUDE_OTHER_INDEX"],"ambiguous_keep":bc["AMBIGUOUS_KEEP"]},
        "known39_false_positives":sum(decisions[c]["hard_exclusion"] for c in targets),"known39_regression":"PASS",
        "known_target_counts":dict(collections.Counter(targets.values())),"known39_codes":sorted(targets),
        "known_non_target_other_index_control_matches":sum(decisions[c]["hard_exclusion"] for c in negatives),
        "known_non_target_other_index_control_codes":sorted(c for c in negatives if decisions[c]["hard_exclusion"]),"known_non_target_control_count":159,
        "control_policy":"198 evidence rows explicitly outside fixed input, with no leakage into excluded/remaining/ambiguous/boundary",
        "new_external_requests":0,"authorized_git_fetch_origin_performed":True,"classification_history_changed":False,
        "conservation":{"excluded_plus_remaining":len(er)+len(rr),"intersection":len(ES&RS),"missing":len(I-(ES|RS)),"extra":len((ES|RS)-I),
            "duplicates":len(er)-len(ES)+len(rr)-len(RS),"ambiguous_subset_of_remaining":True,"inherited_fields_preserved":len(source[0]),"ordered_input_minus_excluded":True},
        "evidence_policy":{"A":"Existing official own-primary-code name explicitly identifies a different index; full target ETF legal recursion is unnecessary",
            "B":"Existing own-code official structured index name/code/relationship; benchmark is not a mandate",
            "C":"Existing own-fund legal index field; benchmark-only text never supplies exclusion",
            "target_identity":"Full SP500/Nasdaq100 protected; equal-weight/ESG/sector/style/next-generation variants are different index identities",
            "cutoff_priority":"legal_name_at_cutoff > cutoff official snapshot > unconflicted current official exact-code name",
            "conflicts":"Inherit R2 material conflicts; retain distinct explicit name identities, feeder/direct changes, active/index conflicts, name vs own structured identity disagreement",
            "specificity":"Concrete provider+index body or explicitly named index product; provider-only, bare ETF/LOF and active/thematic names remain KEEP",
            "ambiguity":"Every retained input has one exclusive routing bucket; target protection is recorded separately; routing does not rewrite legal history"},
        "validated_name_reference_count":sum(len(observations[c]) for c in observations),
        "source_input_bindings":list(helper["INPUTS"].values())+[helper_binding],"retained_local_official_evidence_bindings":list(helper["LOCAL"].values()),
        "stable_artifact_bindings":bindings,"independent_accuracy_review":"PASS" if review else "PENDING",
        "accuracy_review_receipt":DOCS+review_path.name if review else None,"reviewed_author_candidate_commit":review.get("reviewed_author_candidate_commit") if review else None,
        "branch":BRANCH,"branch_base":PARENT,"push":"NOT_PERFORMED","merge":"NOT_PERFORMED","next_action":"RETURN_TO_OWNER_FOR_WAVE4"}
    assert summary["known39_false_positives"]==0,"CLASSIFIER_INVALID"
    write_json(PREFIX+".json",summary)
    report=f"""# Fund Exclusion Wave3 — Explicit Other Index（2026-10-16）

STATUS = {summary['result']}
INDEPENDENT_ACCURACY_REVIEW = {summary['independent_accuracy_review']}

固定父输入 `{PARENT}` 的 R2 remaining.csv，7452行/7452唯一primary_code。本轮逐码扫描全部输入；原395仅为路由参照，不是筛选条件。raw官方名称候选分类计数 `{packed(dg['counts'])}`，此前395之外新候选{dg['newly_discovered_other_index_candidates']}码；候选诊断先保存，未把原始命中直接作为排除。

最终有证排除{len(E)}码，剩余{len(R)}码；排除family `{packed(summary['excluded_family_counts'])}`，证据等级 `{packed(summary['excluded_evidence_level_counts'])}`。所有剩余码在ambiguous.csv得到一个互斥路由原因：`{packed(summary['ambiguity_reason_counts'])}`。这些路由不更改任何既有法律classification。

## 官方证据与身份

沿用已接受R2的不可变名称来源与逐引用exact-code校验；复用其固定Git脚本仅为来源验证，Wave3 cohort唯一读取R2 remaining，不从Wave1、R1或更大集合重建。共核验{summary['validated_name_reference_count']}个输入/控制名称引用，固定Git字段与原始CSRC cutoff快照hash、本地主体法律页绑定均校验。每条排除保存全部正式名称、来源字段/定位、明确指数对象、A/B/C证据及SHA绑定；evidence.csv同时保留原始名称命中和自有结构化观察。

A级为官方exact-code正式名称直接给出具体其他指数；B级为已保存官方自有结构化index_name/index_code；C级为已有自有法律标的字段。benchmark-only不能排除。明确指数ETF/联接/指数增强无需完整ETF法律递归；普通主题ETF、主动股票/混合、仅有指数提供商词或没有具体指数的ETF/LOF均保留。

## 截止日与S&P/Nasdaq边界

固定截止日2026-06-30；优先法律截止名，再截止日快照，再无实质冲突的当前名称。R2已经识别的实质冲突继续保留；新出现的明确不同指数身份、联接与直接产品差异、主动/指数、名称与自有结构指数差异也保留，keep_reason=CUTOFF_OR_INDEX_IDENTITY_CONFLICT。无法证明等价的具体别名保守处理，不借新官网资料补齐。

完整SP500/Nasdaq100作为具体identity保护；等权、ESG、低波、风格、行业子指数和Nasdaq下一代100等不因包含目标字符串而保护。独立boundary CSV覆盖全部输入名称或已有字段中出现S&P/标普/标准普尔/Nasdaq/纳斯达克/纳指的代码，也包括benchmark-only出现项，但不把benchmark升级为标的。边界表{len(br)}码：保护{bc['KEEP_TARGET_PROTECTED']}，其他家族排除{bc['EXCLUDE_OTHER_INDEX']}，模糊保留{bc['AMBIGUOUS_KEEP']}。无输入命中不代表跳过控制：完整/派生边界另有独立回归，Known39同一规则误排0。

## 控制、守恒与权限

权威Known39重建S&P500=10、Nasdaq100=29，误排0；159个既有NON_TARGET其他指数正控制命中{summary['known_non_target_other_index_control_matches']}，代码 `{packed(summary['known_non_target_other_index_control_codes'])}`。控制198行在evidence.csv以row_role区分，未加入输入集合。

写出后逐CSV重读：{len(E)}+{len(R)}=7452，交集0、丢码0、新增0、重复0；ambiguous代码集合等于remaining。remaining继承{len(source[0])}个字段逐字符串保持、顺序严格为输入减排除。所有排除均无cutoff_conflict、无target_protection，并有A/B/C正证。

已授权git fetch仅核对lineage，origin/main=`{MAIN}`，无drift。独立分支基于指定R2；生产、历史、Wave1/R1/R2均未修改。新增基金数据网络请求0，无官网补证，无push/merge，无渠道分类，无最终目标识别，无自动Wave4。

## 复跑与独立审查

`python {DOCS}{PREFIX}-classifier.py --self-test` 仅运行身份与门槛控制；默认执行固定数据复跑，`--diagnose`仅生成raw诊断。

独立审查须检查输入/来源、cutoff、S&P/Nasdaq边界、Known39、正控制、守恒、主题/主动边界。作者自证不替代独立PASS；回执绑定作者commit及7个稳定产物hash/bytes（classifier、diagnostic、四数据CSV和boundary）。sealed复跑只更新报告/汇总/manifest，稳定绑定变化即拒绝复用旧审查。manifest覆盖其余全部Wave3产物，自身hash在返回包单列。

NEXT_ACTION = RETURN_TO_OWNER_FOR_WAVE4
"""
    (ROOT/DOCS/(PREFIX+".md")).write_text(report,encoding="utf-8",newline="\n")
    manifest=ROOT/DOCS/(PREFIX+".sha256")
    names=stable_names+[PREFIX+".json",PREFIX+".md"]+([review_path.name] if review else [])
    manifest.write_text("\n".join(digest((ROOT/DOCS/n).read_bytes())+"  "+n for n in sorted(names))+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({k:summary[k] for k in ("result","diagnostic_counts","newly_discovered_other_index_candidates","proven_other_index","wave3_remaining","ambiguity_reason_counts","sp_nasdaq_boundary","known39_false_positives","known_non_target_other_index_control_matches","independent_accuracy_review")},ensure_ascii=False,indent=2))
    print("SAVED_CONSERVATION_SOURCE_FIELD_ORDER_AND_EVIDENCE=PASS")


def run():
    ap=argparse.ArgumentParser();ap.add_argument("--self-test",action="store_true");ap.add_argument("--diagnose",action="store_true");args=ap.parse_args()
    safeguards();gate_safeguards()
    if args.self_test:return
    source,observations,structured,targets,negatives,prior,helper,hb=load_inputs()
    dg=diagnostic(source,observations)
    if args.diagnose:
        print(json.dumps({k:v for k,v in dg.items() if k not in ("all_raw_name_hits","first100_by_family","newly_discovered_codes")},ensure_ascii=False,indent=2));return
    decisions={c:classify(c,observations,structured,prior) for c in observations}
    assert not any(decisions[c]["hard_exclusion"] for c in targets),"CLASSIFIER_INVALID"
    save(source,observations,structured,targets,negatives,prior,helper,hb,dg,decisions)

if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
