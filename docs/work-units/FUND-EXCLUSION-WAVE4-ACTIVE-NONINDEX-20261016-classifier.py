"""Offline research-only active exclusion. Positive evidence plus passive veto."""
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
PARENT="0b18c77f5b9bdba0c12883cccb2d0d089dda08ae"
P3="FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016"
PREFIX="FUND-EXCLUSION-WAVE4-ACTIVE-NONINDEX-20261016"
DOCS="docs/work-units/"
BRANCH="fund-exclusion-wave4-active-nonindex-20261016"
ROOT=pathlib.Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
CLASSES=("PROVEN_ACTIVE_MIXED","PROVEN_ACTIVE_STOCK","PROVEN_ACTIVE_QDII","PROVEN_ACTIVE_FOF","PROVEN_ACTIVE_STRATEGY")
REASONS=("PASSIVE_OR_INDEX_PROTECTED","SP_NASDAQ_SIGNAL_PROTECTED","ACTIVE_AND_INDEX_CONFLICT","STOCK_TYPE_NOT_SUFFICIENTLY_ACTIVE_PROVEN","FOF_TARGET_RELATION_UNRESOLVED","INDEX_CONTEXT_AMBIGUOUS","THEME_ONLY_NOT_SUFFICIENT","CUTOFF_ACTIVE_STATUS_CONFLICT","OFFICIAL_NAME_CONFLICT","NO_POSITIVE_ACTIVE_EVIDENCE","OTHER")
MIXED,STOCK,QDII,FOF,STRATEGY=CLASSES
def norm(s):return re.sub(r"\s+","",s).upper().replace("（","(").replace("）",")").replace("－","-").replace("＆","&")
def git(*a):return subprocess.check_output(["git",*a],cwd=ROOT)
def h(b):return hashlib.sha256(b).hexdigest()
def packed(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"))
MANAGERS=["华富","恒生前海","华泰柏瑞","华泰紫金","国新国证"]
ACTIVE_STOCK=r"精选|优选|成长|价值|优势|策略|主动|选股"
ACTIVE_AUX=r"精选|优选|成长|价值|优势|策略|机会|核心|领先|趋势|创新|回报|竞争力|品质|配置|轮动|均衡|绝对收益|主动|选股"
SP_PATTERN=r"S&P|SP500|标普|标准普尔|NASDAQ|纳斯达克|纳指"
INDEX_PATTERN=r"指数|ETF|联接|INDEX|PASSIVE|TRACKING|REPLICAT|被动|(?:跟踪|追踪)(?:误差|偏离|指数|标的)|(?:完全|抽样)复制|复制(?:指数|标的)|(?:沪深300|中证(?:A500|A50|2000|1000|800|500|300|200|100)|上证(?:50|180|380)|深证(?:100|50|成指)|北证50|科创(?:50|100)|创业板(?:指|50|200)|国证(?:1000|2000))(?!\d)"
FOF_ACTIVE=r"养老(?:目标)?(?:日期)?(?:20\d{2})|养老目标|(?:稳健|平衡|积极).*养老|养老.*(?:稳健|平衡|积极)|目标日期20\d{2}|目标风险|生命周期|多资产配置|资产配置|稳健配置|平衡配置|主动基金精选|主动.*基金选择"
C_ACTIVE=r"主动管理|主动投资|主动权益|自下而上|精选个股|精选股票|股票精选|行业配置|资产配置|基本面研究|价值投资|成长投资|择时|主动量化选股|基金精选|精选基金"

def strip_manager(s,managers=()):
    for x in sorted(set(MANAGERS)|set(managers),key=len,reverse=True):
        if x and s.startswith(x):return s[len(x):].lstrip("-")
    return s

def name_facts(name):
    n=norm(name);scope=strip_manager(n)
    mixed=bool(re.search(r"混合|灵活配置",n)) and "债券" not in n
    stock="股票" in n
    fof=bool(re.search(r"FOF|基金中基金",n))
    base="BOND" if "债券" in n else "MIXED" if mixed else "STOCK" if stock else "MONEY" if "货币型" in n else None
    index=bool(re.search(INDEX_PATTERN,scope));sp=bool(re.search(SP_PATTERN,scope))
    context=bool(re.search(r"MSCI|FTSE|富时|恒生(?!前海)|日经|TOPIX|DAX|CAC|道琼斯|中证|国证|上证|深证",scope)) and not index and not sp
    return {"mixed":mixed,"stock":stock,"fof":fof,"qdii":"QDII" in n,"base_type":base,"index":index,"sp":sp,
        "target_etf":bool(re.search(r"ETF.*联接|联接",scope)),"index_context_ambiguous":context,
        "strong":bool(re.search(ACTIVE_AUX,scope)),"stock_active":stock and bool(re.search(ACTIVE_STOCK,scope)) and not index and not sp and not context,
        "fof_active":bool(re.search(FOF_ACTIVE,scope)),"theme":bool(re.search(r"主题|行业|科技|医药|消费|能源|半导体|人工智能|新能源",scope)),
        "high_risk":sorted(set(re.findall(r"指数|ETF|联接|增强|FOF|QDII|S&P|标普|标准普尔|NASDAQ|纳斯达克|纳指",n))),"normalized":n}

def name_core(name,managers=()):
    n=strip_manager(norm(name),managers)
    n=re.sub(r"(?:A/C|[ACEIY])$","",n)
    n=re.sub(r"证券投资基金|基金中基金|灵活配置|混合|股票|型|基金|发起式|发起|FOF|QDII|目标日期|目标风险|目标", "",n)
    n=n.replace("持有期","持有").replace("持有","")
    for cn,num in (("十二","12"),("十一","11"),("十","10"),("九","9"),("八","8"),("七","7"),("六","6"),("五","5"),("四","4"),("三","3"),("二","2"),("一","1")):
        n=re.sub(cn+r"(?=个?月|年|天|日)",num,n)
    n=re.sub(r"[()\-]","",n)
    return re.sub(r"(?:A/C|[ACEIY])$","",n)

def evidence(cls,reason,level,text,observation=None,field=None):
    return {"active_class":cls,"reason":reason,"level":level,"text":text,"observation":observation,"field":field}

def classify(code,observations,fields,prior,organs=()):
    obs=observations[code];analyses=[(o,name_facts(o["name"])) for o in obs]
    positive=[];protect=[];benchmark=[];cproof=[];legal_types=set();legal_qdii=False;field_context=False
    for o,a in analyses:
        if a["index"] or a["sp"] or a["target_etf"]:
            protect.append({"kind":"SP_NASDAQ" if a["sp"] else "TARGET_ETF" if a["target_etf"] else "INDEX_OR_PASSIVE_NAME",
                "text":o["name"],"source":o["name_source"],"ref":o["source_ref"]})
    for s in fields.get(code,[]):
        label=s.get("label","");text=s.get("index_name",s.get("text",""));n=norm(text)
        if label in ("业绩比较基准","performance benchmark","PERFORMANCE_BENCHMARK"):
            benchmark.append(s);continue
        if s.get("role")=="QDII_LEGAL_MEMBERSHIP":legal_qdii=True;continue
        if s.get("relation_type") or s.get("target_etf_relation"):
            protect.append({"kind":"TARGET_ETF_RELATION","field":s})
        if s.get("index_name") or s.get("index_code"):
            protect.append({"kind":"OWN_INDEX_RELATION","field":s})
        if re.search(SP_PATTERN,n):protect.append({"kind":"SP_NASDAQ","field":s})
        elif re.search(INDEX_PATTERN,n):protect.append({"kind":"OWN_PASSIVE_TEXT","field":s})
        elif re.search(r"MSCI|FTSE|富时|恒生|日经|TOPIX|DAX|CAC|RUSSELL|道琼斯|中证|国证|上证|深证",n):field_context=True
        # Own risk/type text must actually say 'this fund', not compare other types.
        for pat,t in ((r"本基金(?:为|属于)(?:一只)?(?:灵活配置)?混合型", "MIXED"),(r"本基金(?:为|属于)(?:一只)?股票型","STOCK")):
            if re.search(pat,n):legal_types.add(t)
        if label in ("投资目标","投资策略") and re.search(C_ACTIVE,n):
            # Generic asset-allocation headings also occur in passive mandates.
            # They supply positive active evidence only with no explicit passive
            # mandate; independent explicit active-selection clauses remain raw
            # positive evidence and are still subject to the global veto.
            specific=re.search(r"主动管理|主动投资|主动权益|自下而上|精选个股|精选股票|股票精选|基本面研究|价值投资|成长投资|择时|主动量化选股|基金精选|精选基金",n)
            if specific or not protect:cproof.append(s)
    wrapper=any(a["fof"] for o,a in analyses)
    fof_positive=any(a["fof_active"] for o,a in analyses) or wrapper and bool(cproof)
    for o,a in analyses:
        if a["mixed"] and (not wrapper or fof_positive):positive.append(evidence(MIXED,"OFFICIAL_LEGAL_TYPE_ACTIVE_MIXED","A",o["name"],o))
        if a["stock_active"] and (not wrapper or fof_positive):positive.append(evidence(STOCK,"OFFICIAL_NAME_AND_TYPE_ACTIVE_STOCK","A",o["name"],o))
        if wrapper and a["fof_active"]:positive.append(evidence(FOF,"OFFICIAL_ACTIVE_FOF","A",o["name"],o))
    for s in cproof:
        if not wrapper or fof_positive:positive.append(evidence(STRATEGY,"LEGAL_ACTIVE_INVESTMENT_STRATEGY","C",s["text"],field=s))
    if "MIXED" in legal_types and (not wrapper or fof_positive):
        s=next(s for s in fields.get(code,[]) if re.search(r"本基金(?:为|属于)(?:一只)?(?:灵活配置)?混合型",norm(s.get("text",""))))
        positive.append(evidence(MIXED,"OFFICIAL_LEGAL_TYPE_ACTIVE_MIXED","C",s["text"],field=s))
    if "STOCK" in legal_types and (cproof or any(a["strong"] and not a["index"] and not a["sp"] for o,a in analyses)) and (not wrapper or fof_positive):
        for s in cproof:positive.append(evidence(STOCK,"OFFICIAL_NAME_AND_TYPE_ACTIVE_STOCK","C",s["text"],field=s))
    if wrapper and cproof and fof_positive:
        for s in cproof:positive.append(evidence(FOF,"OFFICIAL_ACTIVE_FOF","C",s["text"],field=s))
    qdii=legal_qdii or any(a["qdii"] for o,a in analyses)
    if qdii:
        for x in list(positive):positive.append(dict(x,active_class=QDII,reason="OFFICIAL_ACTIVE_QDII"))
    # A declared passive/target relation always wins; metadata report codes are not types.
    passive=bool(protect);sp=any(p["kind"]=="SP_NASDAQ" for p in protect)
    index=any(p["kind"] not in ("SP_NASDAQ",) for p in protect)
    target_etf=any(p["kind"] in ("TARGET_ETF","TARGET_ETF_RELATION") for p in protect)
    context=field_context or any(a["index_context_ambiguous"] for o,a in analyses)
    conflicts=[];p=prior.get(code,{})
    if p.get("cutoff_conflict")=="TRUE":conflicts.append({"type":"INHERITED_MATERIAL_CONFLICT","detail":json.loads(p["conflict_detail"])})
    types={a["base_type"] for o,a in analyses if a["base_type"]}|legal_types
    if len(types)>1:conflicts.append({"type":"OWN_LEGAL_OR_PRODUCT_TYPE_DISAGREEMENT","types":sorted(types)})
    cores=sorted({name_core(o["name"],organs) for o,a in analyses if len(name_core(o["name"],organs))>=2})
    incompatible=[(a,b) for i,a in enumerate(cores) for b in cores[i+1:] if a not in b and b not in a]
    if incompatible:conflicts.append({"type":"OFFICIAL_PRODUCT_NAMES_NOT_ESTABLISHED_EQUIVALENT","name_cores":cores})
    raw_classes=sorted({x["active_class"] for x in positive},key=CLASSES.index)
    chosen=[]
    if positive and not passive and not context and not conflicts:
        for cls in CLASSES:
            xs=[x for x in positive if x["active_class"]==cls]
            if xs:chosen.append(min(xs,key=lambda x:(0 if x["level"]=="A" else 1,x.get("observation",{}).get("priority",3) if x.get("observation") else 3,x.get("observation",{}).get("source_ref","") if x.get("observation") else x["field"]["evidence_ref"])))
    hard=bool(chosen);reason=""
    if not hard:
        if passive and positive:reason="ACTIVE_AND_INDEX_CONFLICT"
        elif sp:reason="SP_NASDAQ_SIGNAL_PROTECTED"
        elif passive:reason="PASSIVE_OR_INDEX_PROTECTED"
        elif context:reason="INDEX_CONTEXT_AMBIGUOUS"
        elif conflicts:
            cutoff=any(o["priority"]<=1 for o in obs)
            reason="CUTOFF_ACTIVE_STATUS_CONFLICT" if cutoff else "OFFICIAL_NAME_CONFLICT"
        elif wrapper:reason="FOF_TARGET_RELATION_UNRESOLVED"
        elif any(a["stock"] for o,a in analyses) or "STOCK" in legal_types:reason="STOCK_TYPE_NOT_SUFFICIENTLY_ACTIVE_PROVEN"
        elif any(a["theme"] for o,a in analyses):reason="THEME_ONLY_NOT_SUFFICIENT"
        else:reason="NO_POSITIVE_ACTIVE_EVIDENCE"
    return {"primary_code":code,"classes":[x["active_class"] for x in chosen],"raw_active_classes":raw_classes,"positive_evidence":positive,"chosen":chosen,
        "active_signal":bool(positive),"hard_exclusion":hard,"passive_protection":passive,"index_signal":index,"target_etf_signal":target_etf,"sp_nasdaq_signal":sp,
        "protection_evidence":protect,"benchmark_only_fields":benchmark,"index_context_ambiguous":context,"conflicts":conflicts,"cutoff_conflict":bool(conflicts),
        "ambiguity_reason":reason,"fof":wrapper,"qdii":qdii,"official_mixed_type":any(a["mixed"] for o,a in analyses) or "MIXED" in legal_types,
        "official_stock_type":any(a["stock"] for o,a in analyses) or "STOCK" in legal_types,"active_name_strong":any(a["strong"] for o,a in analyses),
        "high_risk_name_tokens":sorted({t for o,a in analyses for t in a["high_risk"]})}

def safeguards():
    def o(n):return {"name":n,"priority":1,"name_source":"test","source_field":"official_name","source_ref":"row=2","source_sha":"test","source_artifact_sha256":"test","git_blob_oid":"test"}
    def check(names,fs=()):return classify("000000",{"000000":[o(n) for n in names]},{"000000":list(fs)},{})
    assert check(["某成长优选混合"])["hard_exclusion"]
    assert not check(["某股票型证券投资基金"])["hard_exclusion"]
    assert check(["某成长股票型证券投资基金"])["hard_exclusion"]
    assert not check(["某价值"])["hard_exclusion"]
    assert not check(["某QDII"])["hard_exclusion"]
    assert QDII in check(["某全球成长股票(QDII)"])["classes"]
    assert not check(["某混合(FOF)"])["hard_exclusion"]
    assert FOF in check(["某养老目标2035混合(FOF)"])["classes"]
    assert not check(["某量化股票"])["hard_exclusion"]
    assert check(["某量化增强混合"])["hard_exclusion"]
    for n in ("某指数增强混合","某增强指数混合","某ETF联接混合","某标普500成长股票","某纳斯达克100精选股票"):
        assert not check([n])["hard_exclusion"],n
    assert not check(["某灵活配置混合","某沪深300指数增强"])["hard_exclusion"]
    assert not check(["某价值股票","某价值混合"])["hard_exclusion"]
    assert check(["某价值精选混合"],[{"label":"业绩比较基准","text":"S&P500指数收益率","evidence_level":"C","evidence_ref":"test"}])["hard_exclusion"]
    assert not check(["某价值精选混合"],[{"label":"投资策略","text":"跟踪指数并实现完全复制","evidence_level":"C","evidence_ref":"test"}])["hard_exclusion"]
    assert not check(["某混合(FOF)"],[{"relation_type":"FUND_TARGETS_ETF","target":"ETF:test","evidence_ref":"test"}])["hard_exclusion"]
    assert check(["某价值精选混合"],[{"index_name":"S&P500","evidence_ref":"test"}])["sp_nasdaq_signal"]
    assert not check(["某价值精选混合"],[{"label":"投资目标","text":"紧密跟踪业绩比较基准，追求跟踪偏离度最小化","evidence_ref":"test"}])["hard_exclusion"]
    assert check(["某价值精选混合"],[{"label":"未明类型","text":"MSCI World","evidence_ref":"test"}])["ambiguity_reason"]=="INDEX_CONTEXT_AMBIGUOUS"
    print("ACTIVE_POSITIVE_AND_GLOBAL_PROTECTION_SAFEGUARDS=PASS")


def load_inputs():
    assert git("rev-parse","origin/main").decode().strip()==MAIN,"BLOCKED_BY_MAIN_DRIFT"
    hp=DOCS+P3+"-classifier.py";hb=git("show",PARENT+":"+hp);w3={"__name__":"fixed_wave3_source_validator"}
    exec(compile(hb,hp,"exec"),w3)
    _,observations,fields,targets,negatives,_,helper,r2binding=w3["load_inputs"]()
    source=helper["read"](P3+"-remaining.csv",PARENT)
    previous=helper["read"](P3+"-evidence.csv",PARENT)
    ambiguous=helper["read"](P3+"-ambiguous.csv",PARENT)
    meta=helper["read"](P3+".json",PARENT);receipt=helper["read"](P3+"-accuracy-review.json",PARENT)
    assert meta["result"]=="FUND_EXCLUSION_WAVE3_OTHER_INDEX_COMPLETE" and receipt["status"]==meta["independent_accuracy_review"]=="PASS"
    assert receipt["reviewed_stable_artifact_bindings"]==meta["stable_artifact_bindings"]
    for b in meta["stable_artifact_bindings"]:
        data=git("show",PARENT+":"+b["path"]);assert h(data)==b["sha256"] and len(data)==b["bytes"]
    I={r["primary_code"] for r in source};assert len(source)==len(I)==6919 and len(source[0])==33
    assert {r["primary_code"] for r in ambiguous}==I and len(ambiguous)==6919
    assert not I&(set(targets)|negatives)
    prior={r["primary_code"]:r for r in previous if r["row_role"]=="WAVE3_INPUT" and r["primary_code"] in I}
    assert set(prior)==I and all(r["hard_exclusion"]=="FALSE" for r in prior.values())
    needed=I|set(targets)|negatives|{"160140"}
    # Official metadata classificationCode is blank; reportTypeCode/fundSign are
    # disclosure categories, not active legal-product types and never positive B.
    metadata=helper["read"]("FUND-EID-METADATA-20261016-normalized-metadata.csv")
    identity=helper["read"]("FUND-EID-METADATA-20261016-fixed-code-identity.csv")
    coverage=helper["read"]("FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv")
    cases=helper["read"]("FUND-CANDIDATE264-20261016-cases.json")
    helper["read"]("FUND-CANDIDATE264-20261016-cases.csv")
    history=helper["read"]("FUND-CANDIDATE264-20261016-legal-history-supplement.json")
    appendix=helper["read"]("FUND-CANDIDATE264-20261016-legal-qdii-positive-appendix.json")
    organs={norm(r["organName"]) for r in metadata if r["fundCode"] in needed and r["organName"]}
    organs|={re.sub(r"基金(?:管理.*)?$","",x) for x in organs}
    global MANAGERS
    MANAGERS=sorted(set(MANAGERS)|set(w3["ISSUERS"])|organs,key=len,reverse=True)
    def binding(name):return helper["INPUTS"][MAIN+":"+DOCS+name]
    def add_name(code,name,filename,locator):
        b=binding(filename)
        observations.setdefault(code,[]).append(helper["validate_reference"](code,name,DOCS+filename+"#"+locator,{DOCS+filename:b}))
    # Sentinel is control-only when outside the immutable parent remainder.
    if "160140" not in observations:
        for i,r in enumerate(coverage,2):
            if r["primary_code"]=="160140":
                add_name("160140",r["snapshot_name"],"FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv","row="+str(i)+"/snapshot_name")
                for j,name in enumerate(json.loads(r["metadata_names"])):add_name("160140",name,"FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv","row="+str(i)+"/metadata_names/"+str(j))
    def local(b,role):
        raw=pathlib.Path(b["path"]).read_bytes();assert h(raw)==b["sha256"] and len(raw)==b["bytes"]
        helper["LOCAL"][b["path"]]={**b,"role":role}
    def add_field(c,s):
        if all(x.get("evidence_ref")!=s.get("evidence_ref") for x in fields.get(c,[])):fields.setdefault(c,[]).append(s)
    for i,r in enumerate(cases["rows"]):
        c=r["primary_code"]
        if c not in needed:continue
        assert any(e["role"]=="OWN_PRIMARY_IDENTITY" and e["value"]==c for e in r["own_identity_evidence"])
        local(r["raw"],"OWN_INTERIM_LEGAL_FIELDS")
        if c=="160140":add_name(c,r["legal_name_at_cutoff"],"FUND-CANDIDATE264-20261016-cases.json","/rows/"+str(i)+"/legal_name_at_cutoff")
        for j,f in enumerate(r["own_legal_fields"]):
            add_field(c,{"text":f["value"],"label":f["label"],"evidence_level":"C",
                "evidence_ref":DOCS+"FUND-CANDIDATE264-20261016-cases.json#/rows/"+str(i)+"/own_legal_fields/"+str(j),
                "raw_sha256":r["raw"]["sha256"],"raw_path":r["raw"]["path"],"locator":f["locator"],"current_only":False})
    # Accepted own legal QDII membership supplies only a QDII flag, never activity.
    for i,r in enumerate(appendix["rows"]):
        c=r["primary_code"]
        if c not in needed or not r["accepted"]:continue
        assert r["own_main_code_verified"] and r["own_identity_table"]["fund_main_code"]==c
        local(r["raw"],"OWN_LEGAL_QDII_MEMBERSHIP")
        add_field(c,{"role":"QDII_LEGAL_MEMBERSHIP","evidence_level":"C","text":r["basis_kind"],"evidence_ref":DOCS+"FUND-CANDIDATE264-20261016-legal-qdii-positive-appendix.json#/rows/"+str(i),"raw_sha256":r["raw"]["sha256"]})
    graph=helper["read"]("FUND-TARGET-CLOSURE-20261016-relation-graph.json")["graph"]
    for i,e in enumerate(graph["edges"]):
        c=e["from"].removeprefix("FUND_PRIMARY:")
        if c not in needed or "ETF" not in e["type"] or "BENCHMARK" in e["type"]:continue
        if e["from"].startswith("FUND_PRIMARY:"):
            add_field(c,{"relation_type":e["type"],"target":e["to"],"scope":e.get("scope"),"evidence_level":"C","evidence_ref":DOCS+"FUND-TARGET-CLOSURE-20261016-relation-graph.json#/graph/edges/"+str(i),"original_edge":e})
    observations={c:observations[c] for c in sorted(needed)}
    extras=[r2binding,{"source_sha":PARENT,"path":hp,"sha256":h(hb),"bytes":len(hb),"git_blob_oid":git("rev-parse",PARENT+":"+hp).decode().strip()}]
    return source,observations,fields,targets,negatives,prior,helper,extras,organs,{"metadata_input_rows":sum(r["fundCode"] in I for r in metadata),
        "nonempty_classificationCode_input_rows":sum(r["fundCode"] in I and bool(r["classificationCode"]) for r in metadata),
        "legal_case_input_matches":sum(r["primary_code"] in I for r in cases["rows"]),"legal_history_input_matches":sum(r["primary_code"] in I for r in history["cases"]),
        "own_legal_qdii_membership_input_matches":sum(r["primary_code"] in I and r["accepted"] for r in appendix["rows"])}


def write_json(name,data):
    (ROOT/DOCS/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
def write_csv(name,rows,columns):
    with (ROOT/DOCS/name).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,columns,lineterminator="\n");w.writeheader()
        for r in rows:w.writerow({k:packed(v) if isinstance(v,(dict,list)) else "TRUE" if v is True else "FALSE" if v is False else v for k,v in r.items()})
def saved(name):
    with (ROOT/DOCS/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def diagnostic(source,decisions):
    rows=[]
    for r in source:
        d=decisions[r["primary_code"]]
        rows.append({"primary_code":r["primary_code"],**{k:d[k] for k in ("official_mixed_type","official_stock_type","active_name_strong","active_signal","raw_active_classes","passive_protection","sp_nasdaq_signal","cutoff_conflict","high_risk_name_tokens")}})
    counts={"OFFICIAL_MIXED_TYPE":sum(r["official_mixed_type"] for r in rows),"OFFICIAL_STOCK_TYPE":sum(r["official_stock_type"] for r in rows),
        "ACTIVE_NAME_STRONG":sum(r["active_name_strong"] for r in rows),"ACTIVE_QDII":sum(QDII in r["raw_active_classes"] for r in rows),
        "ACTIVE_FOF":sum(FOF in r["raw_active_classes"] for r in rows),"PASSIVE_OR_INDEX_PROTECTED":sum(r["passive_protection"] for r in rows),
        "SP_NASDAQ_SIGNAL_PROTECTED":sum(r["sp_nasdaq_signal"] for r in rows),"TYPE_OR_NAME_CONFLICT":sum(r["cutoff_conflict"] for r in rows)}
    data={"stage":"FULL_6919_DIAGNOSTIC_BEFORE_HARD_EXCLUSION_SELECTION","previous_active_deferred":5821,
        "active_candidates_rediscovered_in_6919":sum(r["active_signal"] for r in rows),"counts":counts,
        "definition":"Raw own-name/legal positive active candidates are counted before passive/context/cutoff veto; active words without positive product/type evidence never become candidates",
        "high_risk_name_code_count":sum(bool(r["high_risk_name_tokens"]) for r in rows),"all_code_diagnostics":rows,
        "first100_active_candidates":[r for r in rows if r["active_signal"]][:100],"first100_protected":[r for r in rows if r["passive_protection"]][:100]}
    write_json(PREFIX+"-diagnostic.json",data)
    return data

def save(source,observations,fields,targets,negatives,prior,helper,extras,organs,availability,dg,decisions):
    I={r["primary_code"] for r in source};E={c for c in I if decisions[c]["hard_exclusion"]};R=I-E
    def record(c):
        d=decisions[c];chosen=d["chosen"]
        default=min(observations[c],key=lambda o:(o["priority"],o["name_source"],o["source_ref"]))
        o=next((x["observation"] for x in chosen if x["observation"]),default)
        refs=[x["observation"]["name_source"]+"#"+x["observation"]["source_ref"] if x["observation"] else x["field"]["evidence_ref"] for x in chosen]
        sources=[x["observation"]["name_source"] if x["observation"] else x["field"]["evidence_ref"].split("#",1)[0] for x in chosen]
        proofs=[{k:x["observation"][k] for k in ("source_sha","source_artifact_sha256","git_blob_oid")} if x["observation"] else {"raw_sha256":x["field"].get("raw_sha256")} for x in chosen]
        return {"primary_code":c,"official_name_at_decision":o["name"],"all_official_names":sorted({a["name"] for a in observations[c]}),
            "active_class":d["classes"],"exclusion_reason":"MULTIPLE_ACTIVE_NONINDEX_EVIDENCE" if len(chosen)>1 else chosen[0]["reason"] if chosen else "",
            "active_evidence_reasons":[x["reason"] for x in chosen],"active_evidence_level":[x["level"] for x in chosen],
            "active_evidence_type":["OFFICIAL_EXACT_CODE_PRODUCT_LEGAL_STRUCTURE" if x["level"]=="A" else "OWN_LEGAL_ACTIVE_TYPE_OR_STRATEGY" for x in chosen],
            "active_evidence_source":sources,"active_evidence_ref":refs,"active_evidence_text_or_field":[x["text"] for x in chosen],"active_evidence_sha256":proofs,
            "passive_protection":d["passive_protection"],"index_signal":d["index_signal"],"target_etf_signal":d["target_etf_signal"],"sp_nasdaq_signal":d["sp_nasdaq_signal"],
            "cutoff_conflict":d["cutoff_conflict"],"hard_exclusion":d["hard_exclusion"],"wave":"WAVE4_ACTIVE_NONINDEX","decision":"HARD_EXCLUDE" if d["hard_exclusion"] else "KEEP",
            "ambiguity_reason":d["ambiguity_reason"],"active_signal":d["active_signal"],"raw_active_classes":d["raw_active_classes"],"raw_positive_active_evidence":d["positive_evidence"],
            "passive_protection_evidence":d["protection_evidence"],"benchmark_only_fields":d["benchmark_only_fields"],"index_context_ambiguous":d["index_context_ambiguous"],
            "conflict_detail":d["conflicts"],"high_risk_name_tokens":d["high_risk_name_tokens"],"high_risk_protection_logic_applied":bool(d["high_risk_name_tokens"]),
            "all_own_structured_fields":fields.get(c,[]),"notes":"POSITIVE_ACTIVE_EVIDENCE_PLUS_ALL_PROTECTION_CONTEXT_CONFLICT_GATES" if d["hard_exclusion"] else "RETAINED_NO_ABSENCE_OF_INDEX_INFERENCE"}
    records=[record(r["primary_code"]) for r in source];columns=list(records[0])
    write_csv(PREFIX+"-excluded.csv",[r for r in records if r["hard_exclusion"]],columns)
    write_csv(PREFIX+"-ambiguous.csv",[r for r in records if not r["hard_exclusion"]],columns)
    write_csv(PREFIX+"-evidence.csv",records,columns)
    remain=[dict(r,wave4_research_class="KEEP",wave4_hard_exclusion=False,wave4_ambiguity_reason=decisions[r["primary_code"]]["ambiguity_reason"]) for r in source if r["primary_code"] in R]
    write_csv(PREFIX+"-remaining.csv",remain,list(source[0])+["wave4_research_class","wave4_hard_exclusion","wave4_ambiguity_reason"])
    control_codes=set(targets)|negatives|{"160140"}
    controls=[dict(record(c),control_role=targets.get(c,"NON_TARGET_PROVEN_CONTROL" if c in negatives else "SENTINEL_160140"),in_wave4_input=c in I) for c in sorted(control_codes)]
    write_csv(PREFIX+"-controls.csv",controls,columns+["control_role","in_wave4_input"])
    er=saved(PREFIX+"-excluded.csv");rr=saved(PREFIX+"-remaining.csv");ar=saved(PREFIX+"-ambiguous.csv");vr=saved(PREFIX+"-evidence.csv");cr=saved(PREFIX+"-controls.csv")
    ES={r["primary_code"] for r in er};RS={r["primary_code"] for r in rr}
    assert len(er)==len(ES)==len(E) and len(rr)==len(RS)==len(R) and ES==E and RS==R and not ES&RS and ES|RS==I
    assert len(ar)==len(R) and {r["primary_code"] for r in ar}==R and len(vr)==6919 and {r["primary_code"] for r in vr}==I
    assert len(cr)==len(control_codes) and len(er)+len(rr)==6919
    original={r["primary_code"]:r for r in source}
    assert all(all(r[k]==original[r["primary_code"]][k] for k in source[0]) for r in rr)
    assert [r["primary_code"] for r in rr]==[r["primary_code"] for r in source if r["primary_code"] not in E]
    assert all(r["hard_exclusion"]=="TRUE" and r["passive_protection"]==r["index_signal"]==r["target_etf_signal"]==r["sp_nasdaq_signal"]==r["cutoff_conflict"]==r["index_context_ambiguous"]=="FALSE" and json.loads(r["active_evidence_level"]) for r in er)
    reasons=collections.Counter(r["ambiguity_reason"] for r in ar);assert not set(reasons)-set(REASONS)
    class_counts={cls:sum(cls in decisions[c]["classes"] for c in I) for cls in CLASSES};overlap=sorted(c for c in E if len(decisions[c]["classes"])>1)
    sentinel=decisions["160140"];assert not sentinel["hard_exclusion"] and sentinel["passive_protection"]
    known_fp=sum(decisions[c]["hard_exclusion"] for c in targets);known_protect=sum(decisions[c]["passive_protection"] for c in targets)
    assert known_fp==0 and known_protect==39,"CLASSIFIER_INVALID"
    stable_names=[PREFIX+s for s in ("-classifier.py","-diagnostic.json","-excluded.csv","-remaining.csv","-ambiguous.csv","-evidence.csv","-controls.csv")]
    stable=[{"path":DOCS+n,"sha256":h((ROOT/DOCS/n).read_bytes()),"bytes":(ROOT/DOCS/n).stat().st_size} for n in stable_names]
    review_path=ROOT/DOCS/(PREFIX+"-accuracy-review.json");review=None
    if review_path.exists():
        review=json.loads(review_path.read_text(encoding="utf-8-sig"));assert review["status"]=="PASS" and review["reviewed_stable_artifact_bindings"]==stable,"Independent review is stale"
    summary={"result":"FUND_EXCLUSION_WAVE4_ACTIVE_NONINDEX_COMPLETE" if review else "AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW",
        "source_main_sha":MAIN,"wave3_sha":PARENT,"input_rows":6919,"input_unique_codes":len(I),"fixed_cutoff":"2026-06-30",
        "previous_active_deferred":5821,"active_candidates_rediscovered_in_6919":dg["active_candidates_rediscovered_in_6919"],"diagnostic_counts":dg["counts"],
        "proven_active_class_counts":class_counts,"raw_category_sum":sum(class_counts.values()),"overlap_code_count":len(overlap),
        "overlap_codes_and_classes":[{"primary_code":c,"classes":decisions[c]["classes"]} for c in overlap],
        "unique_wave4_exclusion":len(E),"wave4_excluded":len(E),"wave4_remaining":len(R),"ambiguous_wave4":len(ar),
        "ambiguous_reason_counts":{k:reasons[k] for k in REASONS},"evidence_level_counts":dict(collections.Counter(level for r in er for level in json.loads(r["active_evidence_level"]))),
        "sentinel_160140":{"in_input":"160140" in I,"passive_protection":sentinel["passive_protection"],"active_signal":sentinel["active_signal"],"decision":"KEEP","reason":sentinel["ambiguity_reason"],"scope":"CONTROL_ONLY_OUTSIDE_INPUT" if "160140" not in I else "INPUT","official_names":sorted({o["name"] for o in observations["160140"]})},
        "known39_false_positives":known_fp,"known39_regression":"PASS","known39_passive_protected":known_protect,"known_target_counts":dict(collections.Counter(targets.values())),
        "known39_codes":sorted(targets),"known_non_target_active_control_matches":sum(decisions[c]["hard_exclusion"] for c in negatives),
        "known_non_target_active_control_codes":sorted(c for c in negatives if decisions[c]["hard_exclusion"]),"known_non_target_control_count":159,
        "controls_policy":"controls.csv is separate; all198 known controls plus sentinel160140 are not inserted into the fixed input outputs",
        "high_risk_name_code_count":dg["high_risk_name_code_count"],"high_risk_excluded_codes":sorted(c for c in E if decisions[c]["high_risk_name_tokens"]),
        "availability_audit":availability,"validated_name_reference_count":sum(len(v) for v in observations.values()),
        "new_external_requests":0,"authorized_git_fetch_origin_performed":True,"classification_history_changed":False,"absence_of_index_used_as_positive_evidence":False,
        "evidence_policy":{"A":"Official exact-code product/legal name affirmatively encodes mixed/flexible structure, stock type with explicit active semantics, or explicit active/pension FOF allocation; name missing index is never positive evidence",
            "B":"Only explicit official active product-type fields qualify; blank classificationCode and reportTypeCode/fundSign never do",
            "C":"Existing own legal active objective/strategy/type, validated own primary_code and bound raw; clear benchmark fields never become tracking mandates",
            "global_passive":"Any own official index/ETF/feeder/target relation/tracking/passive/SP/Nasdaq signal vetoes active exclusion; unresolved index context also retained",
            "stock":"Stock legal type alone is insufficient; affirmative active stock-name semantics or own active strategy required",
            "wrappers":"FOF or QDII alone is insufficient; generic mixed FOF retained without affirmative active allocation/strategy; QDII only decorates proven activity",
            "cutoff":"legal cutoff > cutoff snapshot > unconflicted official name > current metadata; retain inherited material and new own-type/name-core conflicts",
            "name_aliases":"Exact code is the only join; issuer/structure/share suffix normalization is used only for conservative conflict detection; unsupported distinct cores retained",
            "ambiguity":"Each retained input has one exclusive reason; active-class counts may overlap, union deduplicated by primary_code"},
        "conservation":{"excluded_plus_remaining":len(er)+len(rr),"intersection":len(ES&RS),"missing":len(I-(ES|RS)),"extra":len((ES|RS)-I),"duplicates":len(er)-len(ES)+len(rr)-len(RS),"ambiguous_subset_of_remaining":True,"inherited_fields_preserved":len(source[0]),"ordered_input_minus_excluded":True},
        "source_input_bindings":list(helper["INPUTS"].values())+extras,"retained_local_official_evidence_bindings":list(helper["LOCAL"].values()),
        "stable_artifact_bindings":stable,"independent_accuracy_review":"PASS" if review else "PENDING","accuracy_review_receipt":DOCS+review_path.name if review else None,
        "reviewed_author_candidate_commit":review.get("reviewed_author_candidate_commit") if review else None,
        "branch":BRANCH,"branch_base":PARENT,"push":"NOT_PERFORMED","merge":"NOT_PERFORMED","next_action":"RETURN_TO_OWNER_FOR_WAVE5_DECISION"}
    write_json(PREFIX+".json",summary)
    report=f"""# Fund Exclusion Wave4 — Proven Active / Non-Index（2026-10-16）

STATUS = {summary['result']}
INDEPENDENT_ACCURACY_REVIEW = {summary['independent_accuracy_review']}

唯一输入为Wave3 `{PARENT}` 的remaining.csv固定Git blob，6919行/唯一primary_code。本轮重扫全部6919；历史5821只作参照，不参与减法或筛选。诊断正面主动候选{dg['active_candidates_rediscovered_in_6919']}码；诊断 `{packed(dg['counts'])}`。其中高风险名称{dg['high_risk_name_code_count']}码均经过同一保护/冲突逻辑。

最终各类 `{packed(class_counts)}`，类别和{sum(class_counts.values())}、重叠码{len(overlap)}、去重并集{len(E)}；排除{len(E)}，剩余{len(R)}。剩余逐码互斥原因 `{packed(summary['ambiguous_reason_counts'])}`。这些研究路由不重写既有法律classification。

## 正面证据与保护优先

A为官方exact-code正式法律/产品名称编码的混合/灵活配置类别、股票类别加明确主动选择语义、或养老目标/日期/风险/主动资产配置FOF。来自已接受官方snapshot、EID exact-code名称和既有法律名称；每个引用回查固定Git主体代码与字段。简称中的明确产品类别可作证据，未用普通主题词、名称缺少指数词作主动依据。

股票类别本身不排；量化、价值/成长主题单词、FOF、QDII均不能独立触发。普通混合FOF也不借“混合”绕过wrapper规则，须有明确养老/主动配置或法律策略正证。QDII只是已证主动性的附加类别。C为自有法律目标/策略/类型的正面证据。可用性审计 `{packed(availability)}`；EID classificationCode空值和报告类型/fundSign未被冒充B级主动基金类型。

任何官方名称、自有非benchmark字段、index_name/index_code或目标ETF关系的指数、ETF、联接、指数增强、跟踪/复制/误差、被动、S&P/Nasdaq信号优先保护；不明指数语境也KEEP。明确label=业绩比较基准的法律字段独立保存，不当作tracking mandate。增强/量化字样只有经过保护逻辑后，仍须依赖独立正面法律/产品类别证据。保留先前物质冲突和新出现的法律/产品类型冲突及不能证明等价的名称核心；不以当前名称覆盖2026-06-30。

## 来源、控制与守恒

复用先前固定Git脚本仅作来源验证，本轮cohort仅取Wave3固定6919；额外读取Wave3 ambiguous/evidence、官方coverage/EID元数据、case264法律字段、历史补充、QDII正证附录与relation graph。实际使用名称引用{summary['validated_name_reference_count']}个；自有法律原文按SHA256/bytes复核。没有fundId替代、模糊名称join、相邻份额推断、第三方名称或新官网资料。

Known39重建10个S&P500+29个Nasdaq100，误排0、被动保护39。既有159非目标主动正控制命中{summary['known_non_target_active_control_matches']}。160140在输入={summary['sentinel_160140']['in_input']}，控制决定KEEP，被动保护={sentinel['passive_protection']}，主动信号={sentinel['active_signal']}，原因={sentinel['ambiguity_reason']}；保存的正式名和投资策略明确指数化跟踪/完全复制，不因风险类型或精选词误排。198个已知控制和该sentinel单列controls.csv，未加入输入。

五CSV写出后重读：{len(E)}+{len(R)}=6919，交集0、丢码0、额外0、重复0，ambiguous代码集合等于remaining；全部33个继承字段逐字符串保持，顺序为输入减排除并集。每条排除均有正面A/B/C证据，passive/index/target ETF/SP-Nasdaq、未明指数语境及cutoff conflict均为FALSE。重叠类别明细见JSON，唯一并集按primary_code去重。

## 独立审查与复跑

`python {DOCS}{PREFIX}-classifier.py --self-test` 运行正证与保护边界；默认固定数据复跑，`--diagnose`仅写逐码诊断。独立accuracy review必须检查固定输入、exact-code、正证/absence偷换、被动优先、Known39、160140、QDII/FOF、cutoff与守恒，作者自证不代替独立PASS。回执绑定作者commit和7个稳定产物（classifier、diagnostic及五CSV），变化即拒绝复用。

已授权git fetch仅核lineage，origin/main=`{MAIN}`；独立分支从指定Wave3建立。新增基金数据请求0，无官网补证、生产/历史变更、渠道处理、最终目标识别、push、merge或自动Wave5。SHA256清单覆盖其他全部本轮产物，清单自身hash单列返回。

NEXT_ACTION = RETURN_TO_OWNER_FOR_WAVE5_DECISION
"""
    (ROOT/DOCS/(PREFIX+".md")).write_text(report,encoding="utf-8",newline="\n")
    names=stable_names+[PREFIX+".json",PREFIX+".md"]+([review_path.name] if review else [])
    (ROOT/DOCS/(PREFIX+".sha256")).write_text("\n".join(h((ROOT/DOCS/n).read_bytes())+"  "+n for n in sorted(names))+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({k:summary[k] for k in ("result","active_candidates_rediscovered_in_6919","diagnostic_counts","proven_active_class_counts","raw_category_sum","overlap_code_count","unique_wave4_exclusion","wave4_remaining","ambiguous_reason_counts","sentinel_160140","known39_false_positives","known39_passive_protected","known_non_target_active_control_matches","independent_accuracy_review")},ensure_ascii=False,indent=2))
    print("SAVED_POSITIVE_EVIDENCE_PROTECTION_AND_CONSERVATION=PASS")

def run():
    ap=argparse.ArgumentParser();ap.add_argument("--self-test",action="store_true");ap.add_argument("--diagnose",action="store_true");args=ap.parse_args()
    safeguards()
    if args.self_test:return
    data=load_inputs();source,observations,fields,targets,negatives,prior,helper,extras,organs,availability=data
    decisions={c:classify(c,observations,fields,prior,organs) for c in observations}
    assert not any(decisions[c]["hard_exclusion"] for c in targets),"CLASSIFIER_INVALID"
    assert sum(decisions[c]["passive_protection"] for c in targets)==39,"CLASSIFIER_INVALID"
    dg=diagnostic(source,decisions)
    if args.diagnose:
        print(json.dumps({k:v for k,v in dg.items() if k not in ("all_code_diagnostics","first100_active_candidates","first100_protected")},ensure_ascii=False,indent=2));return
    save(*data,dg,decisions)

if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
