"""Research-only deterministic R2; fixed Git inputs; no network or production writes.

--diagnose writes the raw official-name scan before any hard decisions.
Default run applies authority, exact-code, cutoff conflict and target protection.
"""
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
WAVE1="c3e6e75887e987e9228bcc4b27f16d12bb84bebf"
R1="36d7ecc230d47851b7fcace8df7161a0015da8c7"
SUBSET="39918b3148e75f93250e9fb94743cbf7d12ee05a"
P1="FUND-EXCLUSION-WAVE1-ASSETCLASS-20261016"
PREFIX="FUND-EXCLUSION-WAVE2-R2-20261016"
DOCS="docs/work-units/"
BRANCH="fund-exclusion-wave2-r2-official-name-evidence-20261016"
ROOT=pathlib.Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
INPUTS={}; CACHE={}; LOCAL={}
MAINLAND="PROVEN_MAINLAND_CHINA_UNDERLYING"
COMMODITY="PROVEN_OTHER_COMMODITY"
REASONS=("NAME_THEME_ONLY","INDEX_NAME_NOT_SPECIFIC_ENOUGH","TARGET_ETF_UNRESOLVED","CUTOFF_CONFLICT",
         "OFFICIAL_NAME_CONFLICT","BENCHMARK_ONLY","STRUCTURED_FIELD_CONFLICT","OTHER_INDEX_DEFERRED_TO_WAVE3",
         "ACTIVE_FUND_DEFERRED","NO_RELEVANT_EVIDENCE")
SENTINELS=("000008","000051","000656","001051","001592","007937","160216","160723","161226")
COMMODITY_CHECKS=("007937","160216","160723","161129","161226","501018","159985")
TARGET_PATTERN=r"(?:标普500|标准普尔500|S&P-?500|纳斯达克100|纳指100|NASDAQ-?100)(?!\d)"
FOREIGN_PATTERN=r"港股|港通|香港|恒生|沪港深|沪深港|海外|境外|全球|美国|中美|中韩|中日|亚太|日经|TOPIX|DAX|CAC|FTSE|MSCI|RUSSELL|DOWJONES|道琼斯|纳斯达克|NASDAQ|标普|标准普尔|S&P|富时|沙特|巴西"
INDUSTRY_PATTERN=r"产业|股票|行业|主题|采掘|勘探|生产|上游|公司|企业|金矿"
NUMERIC_RULES=(
    (r"沪深300(?!\d)","沪深300"),
    (r"中证(?:A500|A50|2000|1000|800|500|300|200|100)(?!\d)",None),
    (r"上证(?:380|180|50)(?!\d)",None),
    (r"(?:上证)?科创(?:板)?50(?:成份)?(?!\d)","科创50"),
    (r"(?:上证)?科创(?:板)?100(?:成份)?(?!\d)","科创100"),
    (r"科创创业50(?!\d)","科创创业50"),
    (r"创业板(?:指(?:数)?|50|200|300|综合)(?!\d)",None),
    (r"深证(?:100|50|300|成指|成份)(?!\d)",None),
    (r"上证(?:综合|综指)","上证综合指数"),
    (r"北证50(?!\d)","北证50"),
    (r"国证(?:2000|1000)(?!\d)",None),
)
FRAME_PATTERN=r"ETF|联接|指数|增强|交易型"
GENERIC_PREFIXES=("中证","上证","深证","科创板","创业板")


def h(data):return hashlib.sha256(data).hexdigest()
def packed(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"))
def git(*args):return subprocess.check_output(["git",*args],cwd=ROOT)
def norm(x):return re.sub(r"\s+","",x).upper().replace("（","(").replace("）",")").replace("＆","&").replace("－","-").replace("–","-")


def read(path,revision=MAIN):
    path=path if path.startswith(DOCS) else DOCS+path
    key=revision+":"+path
    if key not in CACHE:
        b=git("show",key)
        INPUTS[key]={"source_sha":revision,"path":path,"sha256":h(b),"bytes":len(b),"git_blob_oid":git("rev-parse",key).decode().strip()}
        text=b.decode("utf-8-sig")
        CACHE[key]=list(csv.DictReader(io.StringIO(text))) if path.endswith(".csv") else json.loads(text)
    return CACHE[key]


def name_analysis(name):
    """A product name is evidence only for a concrete mutually exclusive object."""
    n=norm(name); hits=[]
    target=bool(re.search(TARGET_PATTERN,n))
    index_start=re.search(r"沪深|中证|上证|深证|科创|创业板|北证|国证|标普|标准普尔|S&P|纳斯达克|NASDAQ|恒生|MSCI|富时|FTSE",n)
    scope=n[index_start.start():] if index_start else n
    foreign=bool(re.search(FOREIGN_PATTERN,scope))
    definite_foreign=bool(re.search(r"港股|港通|香港|恒生|沪港深|沪深港|海外|境外|全球|美国|中美|中韩|中日|亚太|日经|TOPIX|DAX|CAC|NASDAQ|纳斯达克|沙特|巴西",scope))
    mixed=bool(re.search(r"A股上限|A.?SHARES.?CAPPED|A[-/+]?H|沪港深|沪深港|中韩|中美|全球",scope))
    # The concrete China A-share index remains mainland even with a foreign provider.
    specific_a_share=bool(re.search(r"(?:标普|S&P)中国A股(?:红利100|大盘红利低波50|红利机会)(?:指数|ETF|交易型)",n))
    foreign=foreign and not specific_a_share
    active=bool(re.search(r"混合|灵活配置|精选股票|优选股票|量化股票|主动",n)) and not re.search(r"ETF|指数|增强|交易型",n)
    # A distinct concrete cutoff identity must not be erased because its short
    # name is outside the positive mainland dictionary. These mentions only veto;
    # they never supply hard-exclusion evidence or assume two indices equivalent.
    unresolved_identities={"UNRESOLVED_INDEX_NAME:"+m.group() for m in re.finditer(r"深创(?:100|龙头)",n)} if re.search(FRAME_PATTERN,n) else set()
    commodity_token=None
    if not re.search(INDUSTRY_PATTERN,n):
        for pattern,reason in ((r"(?:饲料)?豆粕期货|白银期货|(?:铜|有色金属|工业金属|农产品|天然气)期货|商品期货","OFFICIAL_NAME_EXPLICIT_COMMODITY_FUTURES"),
                (r"原油|(?:白银|铜|有色金属|工业金属|农产品|天然气)(?:现货|价格)|大宗商品","OFFICIAL_NAME_EXPLICIT_COMMODITY_PRODUCT"),
                (r"(?<!中证)商品(?:价格)?指数","OFFICIAL_NAME_EXPLICIT_COMMODITY_INDEX")):
            m=re.search(pattern,n)
            if m:
                commodity_token=m.group();hits.append({"class":COMMODITY,"token":m.group(),"object":m.group(),"reason":reason,"signature":"COMMODITY:"+m.group()});break
    # Futures/commodity identity is not inferred to be a mainland securities index.
    if not foreign and not mixed and not active and not commodity_token and not re.search(r"期货|商品价格",n):
        matches=[]
        for pattern,canonical in NUMERIC_RULES:
            m=re.search(pattern,n)
            if m:
                token=canonical or m.group()
                token=token.replace("创业板指数","创业板指").replace("深证成份","深证成指")
                matches.append((m.group(),token))
        if not matches and re.search(FRAME_PATTERN,n):
            # Concrete provider+index body, not the provider word on its own.
            for prefix in GENERIC_PREFIXES:
                m=re.search(re.escape(prefix)+r"(.*?)(?=ETF|联接|指数|增强|交易型|证券投资基金|$)",n)
                if not m:continue
                body=re.sub(r"发起式?$","",m.group(1))
                if len(body)>=2 and body not in ("中国","中华","A股","股票","市场","主题","基金"):
                    matches.append((prefix+body,prefix+body))
        if not matches and re.search(r"创业板(?:ETF|联接|增强)",n):matches.append(("创业板","创业板指"))
        if specific_a_share:
            m=re.search(r"(?:标普|S&P)中国A股(?:红利100|大盘红利低波50|红利机会)",n)
            matches.append((m.group(),m.group()))
        if matches:
            token,canonical=sorted(matches,key=lambda x:(-len(x[0]),x[0]))[0]
            reason="OFFICIAL_NAME_EXPLICIT_OTHER_INDEX_ENHANCED" if "增强" in n else "OFFICIAL_NAME_EXPLICIT_MAINLAND_INDEX"
            hits.append({"class":MAINLAND,"token":token,"object":canonical,"reason":reason,"signature":"INDEX:"+canonical})
    if re.search(r"联接",n):structure="FEEDER"
    elif re.search(r"ETF|交易型开放式",n):structure="ETF"
    elif "增强" in n:structure="ENHANCED"
    elif "指数" in n:structure="INDEX"
    elif active:structure="ACTIVE"
    else:structure="UNSPECIFIED"
    return {"hits":hits,"target":target,"foreign":foreign or mixed,"foreign_definite":definite_foreign or mixed,"active":active,"structure":structure,
            "theme":bool(re.search(r"黄金|能源|石油|资源|煤炭|有色|金属|商品|贵金属",n)),"normalized":n,
            "unresolved_concrete_identities":unresolved_identities}


def validate_reference(code,name,reference,source_bindings):
    path,locator=reference.split("#",1)
    binding=source_bindings.get(path)
    assert binding is not None,reference
    revision=binding["source_sha"]
    d=read(path,revision)
    assert INPUTS[revision+":"+path]["sha256"]==binding["sha256"],reference
    if locator.startswith("row="):
        parts=locator.split("/"); row=d[int(parts[0][4:])-2]; field=parts[1]
        ck=next(k for k in ("primary_code","fixed_primary_code","fundCode","registry_observed_code","fund_code") if k in row)
        assert row[ck]==code,reference
        value=row[field]
        if len(parts)>2:
            values=json.loads(value) if value.startswith("[") else value.split(";")
            value=values[int(parts[2])]
        assert value==name,(code,name,reference)
    else:
        pointer=locator.split("#",1)[0]
        obj=d; owning_code=None
        for token in pointer.strip("/").split("/"):
            if isinstance(obj,dict) and "primary_code" in obj:owning_code=obj["primary_code"]
            obj=obj[int(token)] if isinstance(obj,list) else obj[token.replace("~1","/").replace("~0","~")]
        assert owning_code==code,reference
        field=pointer.rsplit("/",1)[-1]
        if isinstance(obj,str):assert obj==name,(code,name,reference)
        elif field=="text_pages":
            b=pathlib.Path(obj["path"]).read_bytes();assert h(b)==obj["sha256"]
            LOCAL[obj["path"]]={"path":obj["path"],"sha256":h(b),"bytes":len(b)}
            pages=json.loads(b.decode("utf-8-sig")); pages=pages if isinstance(pages,list) else pages["pages"]
            page_no=int(re.search(r"page_index=(\d+)",locator).group(1))
            page=pages[page_no];text=norm(page if isinstance(page,str) else page["text"])
            text=text.split("2.1.1")[0]
            assert "基金主代码"+code in text
            m=re.search(r"基金名称(.+?)基金简称",text);assert m and m.group(1)==name
        else:raise AssertionError(reference)
    priority=0 if "legal_name_at_cutoff" in locator or "legal_identity_at_cutoff" in locator or "own_formal_legal_name_at_cutoff" in locator else 1 if "snapshot_" in locator else 2
    return {"name":name,"name_source":path,"source_field":field,"source_ref":locator,"priority":priority,
            "source_sha":revision,"source_artifact_sha256":binding["sha256"],"git_blob_oid":binding["git_blob_oid"]}


def gather():
    assert git("rev-parse","origin/main").decode().strip()==MAIN,"BLOCKED_BY_MAIN_DRIFT"
    assert git("cat-file","-t",WAVE1).strip()==git("cat-file","-t",R1).strip()==b"commit"
    assert git("rev-parse",WAVE1+"^").decode().strip()==MAIN
    source=read(P1+"-remaining.csv",WAVE1)
    codes=[r["primary_code"] for r in source]
    assert len(codes)==len(set(codes))==9829
    meta=read(P1+".json",WAVE1)
    datasets={}
    for suffix in ("-remaining.csv","-names.csv","-controls.csv","-ambiguous.csv"):
        datasets[suffix]=read(P1+suffix,WAVE1)
        b=next(x for x in meta["artifact_bindings"] if x["path"]==DOCS+P1+suffix)
        assert b["sha256"]==INPUTS[WAVE1+":"+DOCS+P1+suffix]["sha256"]
    bindings={b["path"]:b for b in meta["source_input_bindings"]}
    names={r["primary_code"]:r for r in datasets["-names.csv"]}
    names.update({r["primary_code"]:r for r in datasets["-controls.csv"]})
    leg=read("FUND-TARGET-CLOSURE-20261016-legal-classifications.json")
    cases=read("FUND-CANDIDATE264-20261016-cases.json")
    targets={r["primary_code"]:r["classification"] for r in leg["rows"] if r["classification"].startswith("TARGET_")}
    negatives={r["primary_code"] for r in leg["rows"] if r["classification"]=="NON_TARGET_PROVEN"}|{r["primary_code"] for r in cases["rows"] if r["decision"]=="NON_TARGET_PROVEN"}
    assert collections.Counter(targets.values())=={"TARGET_S&P500":10,"TARGET_NASDAQ100":29} and len(negatives)==159
    needed=set(codes)|set(targets)|negatives
    observations={}
    for code in sorted(needed):
        row=names[code];refs=json.loads(row["name_source_refs"])
        assert sorted(refs)==json.loads(row["all_observed_official_names"])
        observations[code]=[validate_reference(code,name,r,bindings) for name,rs in refs.items() for r in rs]
    coverage=read("FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv")
    for code in set(SENTINELS)|set(COMMODITY_CHECKS):
        if code not in observations:
            i,r=next((i,r) for i,r in enumerate(coverage,2) if r["primary_code"]==code)
            reference=DOCS+"FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv#row="+str(i)+"/snapshot_name"
            observations[code]=[validate_reference(code,r["snapshot_name"],reference,bindings)]
    anchor=meta["official_snapshot_anchor"]
    raw=pathlib.Path(anchor["raw_path"]).read_bytes();assert h(raw)==anchor["raw_sha256"]
    LOCAL[anchor["raw_path"]]={"path":anchor["raw_path"],"sha256":h(raw),"bytes":len(raw),"role":"CSRC_OFFICIAL_CUTOFF_SNAPSHOT"}
    structured=collections.defaultdict(list)
    # Current structured index fields protect targets, detect conflict, or document deferral.
    filename="FUND-BULK-PATH-20261016-sse-index-relations.csv"
    for i,r in enumerate(read(filename),2):
        structured[r["fund_code"]].append({"index_name":r["index_name"],"index_code":r["index_code"],"evidence_level":"B",
            "evidence_ref":DOCS+filename+"#row="+str(i),"current_only":True,"raw_sha256":r["raw_sha256"]})
    filename="FUND-TARGET-CLOSURE-20261016-relation-graph.json"
    graph=read(filename)["graph"]
    for i,e in enumerate(graph["edges"]):
        if e["type"] in ("FUND_TRACKS_INDEX","ETF_TRACKS_INDEX"):
            code=e["from"].removeprefix("FUND_PRIMARY:")
            structured[code].append({"index_name":e["to"].removeprefix("INDEX:"),"evidence_level":"C",
                "evidence_ref":DOCS+filename+"#/graph/edges/"+str(i),"current_only":False,"field":e})
    # Candidate fields are own-fund structured observations; a comparator is never a new negative.
    for i,r in enumerate(cases["rows"]):
        for j,f in enumerate(r["own_legal_fields"]):
            if f["label"] in ("标的指数","投资目标","投资策略","业绩比较基准"):
                structured[r["primary_code"]].append({"text":f["value"],"label":f["label"],"evidence_level":"C",
                    "evidence_ref":DOCS+"FUND-CANDIDATE264-20261016-cases.json#/rows/"+str(i)+"/own_legal_fields/"+str(j),
                    "raw_sha256":r["raw"]["sha256"],"current_only":False})
    old_ambiguous={r["primary_code"] for r in datasets["-ambiguous.csv"]}
    return source,observations,structured,targets,negatives,old_ambiguous


def diagnostics(source,observations):
    rows=[]
    for r in source:
        code=r["primary_code"]
        unique={}
        for o in sorted(observations[code],key=lambda x:(x["priority"],x["name_source"],x["source_ref"])):
            for hit in name_analysis(o["name"])["hits"]:
                unique.setdefault(hit["class"],{"primary_code":code,"official_name":o["name"],"name_source":o["name_source"],
                    "source_field":o["source_field"],"source_ref":o["source_ref"],**hit})
        rows+=list(unique.values())
    counts={c:len({r["primary_code"] for r in rows if r["class"]==c}) for c in (MAINLAND,COMMODITY)}
    d={"stage":"DIAGNOSTIC_ONLY_BEFORE_AUTHORITY_CONFLICT_TARGET_GATES","source_rows":9829,
        "official_name_mainland_strong_hits":counts[MAINLAND],"official_name_commodity_strong_hits":counts[COMMODITY],
        "first100_mainland_examples":[r for r in rows if r["class"]==MAINLAND][:100],
        "first100_commodity_examples":[r for r in rows if r["class"]==COMMODITY][:100],"all_raw_strong_hits":rows}
    (ROOT/DOCS/(PREFIX+"-diagnostic.json")).write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    return d


def classify(code,observations,structured):
    obs=observations[code]
    analysis=[(o,name_analysis(o["name"])) for o in obs]
    protected=any(a["target"] for o,a in analysis) or any(re.search(TARGET_PATTERN,norm(s.get("index_name",s.get("text","")))) or s.get("index_name")=="SP500" for s in structured.get(code,[]))
    name_hits=[{**hit,"observation":o,"evidence_level":"A"} for o,a in analysis for hit in a["hits"]]
    conflicts=[]
    unique_analysis={o["name"]:a for o,a in analysis}
    # Concrete incompatible index identities are a material conflict. A name lacking a
    # concrete identity does not assert a different index merely by being abbreviated.
    identities={hit["signature"] for a in unique_analysis.values() for hit in a["hits"]}
    if name_hits:
        identities.update(identity for a in unique_analysis.values() for identity in a["unresolved_concrete_identities"])
    if len(identities)>1:
        conflicts.append({"type":"EXPLICIT_INDEX_OR_ASSET_IDENTITY_CHANGED","identities":sorted(identities)})
    structures={a["structure"] for a in unique_analysis.values()}-{"UNSPECIFIED"}
    if "ACTIVE" in structures and name_hits:
        conflicts.append({"type":"ACTIVE_VS_INDEX_PRODUCT_NAME","structures":sorted(structures)})
    if "FEEDER" in structures and structures & {"ETF","INDEX","ENHANCED"}:
        conflicts.append({"type":"FEEDER_VS_DIRECT_OR_ENHANCED_NAME","structures":sorted(structures)})
    strong_classes={x["class"] for x in name_hits}
    if name_hits and any(a["foreign_definite"] for a in unique_analysis.values()):
        conflicts.append({"type":"OFFICIAL_NAMES_DISAGREE_ON_UNDERLYING_MARKET"})
    structured_hits=[];structured_conflicts=[]
    for s in structured.get(code,[]):
        if "index_name" not in s:continue
        a=name_analysis(s["index_name"])
        if name_hits and a["foreign_definite"] and not protected:
            structured_conflicts.append({"type":"NAMED_PRODUCT_VS_STRUCTURED_FOREIGN_INDEX","field":s})
        if name_hits and a["hits"] and not protected:
            named_identities={x["signature"] for x in name_hits}
            field_identities={x["signature"] for x in a["hits"]}
            if field_identities-named_identities:
                structured_conflicts.append({"type":"NAMED_PRODUCT_VS_STRUCTURED_EXPLICIT_IDENTITY",
                    "named_identities":sorted(named_identities),"structured_identities":sorted(field_identities),"field":s})
        if not s.get("current_only"):
            for hit in a["hits"]:
                structured_hits.append({**hit,"evidence_level":s["evidence_level"],"structured":s,
                    "reason":"STRUCTURED_EXPLICIT_COMMODITY" if hit["class"]==COMMODITY and s["evidence_level"]=="B" else "LEGAL_EXPLICIT_COMMODITY" if hit["class"]==COMMODITY else "STRUCTURED_EXPLICIT_MAINLAND_INDEX"})
    cutoff_conflict=bool(conflicts or structured_conflicts)
    candidates=name_hits+structured_hits
    chosen=[]
    if not protected and not cutoff_conflict:
        for cls in (COMMODITY,MAINLAND):
            hits=[x for x in candidates if x["class"]==cls]
            if hits:
                chosen.append(sorted(hits,key=lambda x:(0 if x["evidence_level"]=="A" else 1,x.get("observation",{}).get("priority",3),
                    x.get("observation",{}).get("name_source",""),x.get("observation",{}).get("source_ref","")))[0])
    categories=[x["class"] for x in chosen]
    reasons=[]
    if not categories:
        if structured_conflicts:reasons=["STRUCTURED_FIELD_CONFLICT"]
        elif conflicts:
            has_cutoff_assertion=any(o["priority"]<=1 and (a["hits"] or a["active"] or a["unresolved_concrete_identities"]) for o,a in analysis)
            reasons=["CUTOFF_CONFLICT" if has_cutoff_assertion else "OFFICIAL_NAME_CONFLICT"]
        elif protected:reasons=["TARGET_PROTECTED"]
        elif any(a["foreign"] and re.search(FRAME_PATTERN,a["normalized"]) for a in unique_analysis.values()) or any(name_analysis(s.get("index_name",""))["foreign"] for s in structured.get(code,[])):
            reasons=["OTHER_INDEX_DEFERRED_TO_WAVE3"]
        elif any(a["theme"] for a in unique_analysis.values()):reasons=["NAME_THEME_ONLY"]
        elif any(a["active"] for a in unique_analysis.values()):reasons=["ACTIVE_FUND_DEFERRED"]
        elif any(re.search(r"国证|中证|上证|深证|科创|创业板|北证|A股",a["normalized"]) for a in unique_analysis.values()):reasons=["INDEX_NAME_NOT_SPECIFIC_ENOUGH"]
        elif any(s.get("label")=="业绩比较基准" for s in structured.get(code,[])):reasons=["BENCHMARK_ONLY"]
        elif any(re.search(r"ETF|联接|FOF|基金中基金",a["normalized"]) for a in unique_analysis.values()):reasons=["TARGET_ETF_UNRESOLVED"]
        elif any(re.search(r"混合|股票|灵活配置|精选|优选",a["normalized"]) for a in unique_analysis.values()):reasons=["ACTIVE_FUND_DEFERRED"]
        else:reasons=["NO_RELEVANT_EVIDENCE"]
    return {"primary_code":code,"classes":categories,"chosen":chosen,"hard_exclusion":bool(categories),
        "target_protection":protected,"cutoff_conflict":cutoff_conflict,"conflicts":conflicts+structured_conflicts,
        "ambiguity_reasons":reasons,"raw_name_hits":len(name_hits)}


def safeguards():
    assert name_analysis("嘉实中证500ETF联接")["hits"][0]["class"]==MAINLAND
    assert name_analysis("中金中证500")["hits"][0]["class"]==MAINLAND
    assert name_analysis("天弘创业板ETF联接基金")["hits"][0]["class"]==MAINLAND
    assert name_analysis("某中证1000指数增强")["hits"][0]["reason"]=="OFFICIAL_NAME_EXPLICIT_OTHER_INDEX_ENHANCED"
    assert name_analysis("某原油(QDII-LOF-FOF)")["hits"][0]["class"]==COMMODITY
    assert not name_analysis("某黄金产业股票ETF")["hits"]
    assert not name_analysis("某国证石油天然气ETF")["hits"]
    assert not name_analysis("某中证港股通科技ETF")["hits"]
    assert not name_analysis("某中证沪深港黄金产业股票ETF")["hits"]
    assert not name_analysis("某上证ETF")["hits"]
    assert not name_analysis("某中国A股混合")["hits"]
    for name in ("华夏中证AH经济蓝筹股票指数","招商中证银行AH价格优选ETF","华夏上证50AH优选指数(LOF)","某上证50A/H优选ETF","某中证A+H指数"):
        assert not name_analysis(name)["hits"] and name_analysis(name)["foreign_definite"]
    for name in ("富国中证1000优选股票","国泰海通中证1000优选股票发起"):
        assert not name_analysis(name)["hits"] and name_analysis(name)["active"]
    assert name_analysis("兴证全球中证A500指数增强")["hits"][0]["class"]==MAINLAND
    for name in ("某标普500ETF","某标准普尔500ETF","某S&P 500ETF","某纳斯达克100ETF","某NASDAQ-100ETF","某纳指100ETF"):
        assert name_analysis(name)["target"]
    def o(name):return {"name":name,"priority":1,"name_source":"test","source_ref":"test"}
    assert not classify("159999",{"159999":[o("某标普500ETF"),o("某沪深300ETF")]},{})["hard_exclusion"]
    assert not classify("000000",{"000000":[o("某中证500指数增强"),o("某中证A500指数增强")]},{})["hard_exclusion"]
    assert not classify("000000",{"000000":[o("某量化驱动混合"),o("某沪深300指数增强")]},{})["hard_exclusion"]
    for cutoff,current in (("华宝深创100ETF","华宝深证100ETF"),("深创龙头ETF","深证100ETF广赢")):
        decision=classify("000000",{"000000":[o(cutoff),o(current)]},{})
        assert not decision["hard_exclusion"] and decision["ambiguity_reasons"]==["CUTOFF_CONFLICT"]
    assert classify("000000",{"000000":[o("标普红利ETF"),o("华宝标普中国A股红利机会ETF")]},{})["hard_exclusion"]
    decision=classify("000000",{"000000":[o("某中证500指数")]},{"000000":[{
        "index_name":"沪深300","evidence_level":"B","current_only":True,"evidence_ref":"test"}]})
    assert not decision["hard_exclusion"] and decision["ambiguity_reasons"]==["STRUCTURED_FIELD_CONFLICT"]


def write_csv(suffix,rows,columns):
    with (ROOT/DOCS/(PREFIX+suffix)).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,columns,lineterminator="\n");w.writeheader()
        for r in rows:w.writerow({k:packed(v) if isinstance(v,(dict,list)) else "TRUE" if v is True else "FALSE" if v is False else v for k,v in r.items()})


def save(source,observations,structured,targets,negatives,old_ambiguous,diagnostic,decisions):
    source_codes={r["primary_code"] for r in source}
    excluded={c for c in source_codes if decisions[c]["hard_exclusion"]}
    remaining=source_codes-excluded
    def record(code):
        d=decisions[code];obs=observations[code]
        chosen=d["chosen"]
        name_proofs=[x["observation"] for x in chosen if "observation" in x]
        default=min(obs,key=lambda x:(x["priority"],x["name_source"],x["source_ref"]))
        primary=name_proofs[0] if name_proofs else default
        return {"primary_code":code,"official_name_at_decision":primary["name"],
            "all_official_names":sorted({o["name"] for o in obs}),
            "name_source":[o["name_source"] for o in name_proofs] or [default["name_source"]],
            "source_field":[o["source_field"] for o in name_proofs] or [default["source_field"]],
            "source_ref":[o["name_source"]+"#"+o["source_ref"] for o in name_proofs] or [default["name_source"]+"#"+default["source_ref"]],
            "cutoff_conflict":d["cutoff_conflict"],
            "cutoff_conflict_reason":"CUTOFF_NAME_OR_PRODUCT_CONFLICT" if d["cutoff_conflict"] else "",
            "target_protection":d["target_protection"],"wave":"WAVE2_R2",
            "exclusion_class":d["classes"],"exclusion_reason":[x["reason"] for x in chosen],
            "explicit_non_target_token":[x["token"] for x in chosen],"explicit_non_target_object":[x["object"] for x in chosen],
            "evidence_level":[x["evidence_level"] for x in chosen],
            "evidence_type":["OFFICIAL_EXACT_CODE_PRODUCT_NAME" if x["evidence_level"]=="A" else "EXISTING_OFFICIAL_UNDERLYING_FIELD" for x in chosen],
            "evidence_ref":[x["observation"]["name_source"]+"#"+x["observation"]["source_ref"] if "observation" in x else x["structured"]["evidence_ref"] for x in chosen],
            "evidence_sha256_if_available":[{k:o[k] for k in ("source_sha","source_artifact_sha256","git_blob_oid")} for o in name_proofs],
            "hard_exclusion":d["hard_exclusion"],
            "r2_decision":"HARD_EXCLUDE" if d["hard_exclusion"] else "KEEP",
            "ambiguity_reason":d["ambiguity_reasons"][0] if d["ambiguity_reasons"] else "",
            "conflict_detail":d["conflicts"],"all_name_refs_binding":DOCS+P1+("-controls.csv" if code in targets or code in negatives else "-names.csv")+"#primary_code="+code,
            "structured_observations":structured.get(code,[])}
    rows=[record(r["primary_code"]) for r in source];columns=list(rows[0])
    write_csv("-excluded.csv",[r for r in rows if r["hard_exclusion"]],columns)
    # All remaining codes receive exactly one exclusive, actionable reason bucket.
    write_csv("-ambiguous.csv",[r for r in rows if not r["hard_exclusion"]],columns)
    out_remaining=[dict(r,wave2_r2_research_class="KEEP",wave2_r2_hard_exclusion=False,
        wave2_r2_ambiguity_reason=decisions[r["primary_code"]]["ambiguity_reasons"][0]) for r in source if r["primary_code"] in remaining]
    write_csv("-remaining.csv",out_remaining,list(source[0])+["wave2_r2_research_class","wave2_r2_hard_exclusion","wave2_r2_ambiguity_reason"])
    controls=[dict(record(c),row_role=targets.get(c,"NON_TARGET_PROVEN_CONTROL")) for c in sorted(set(targets)|negatives)]
    evidence=[dict(r,row_role="WAVE1_INPUT") for r in rows]+controls
    write_csv("-evidence.csv",evidence,columns+["row_role"])
    sentinels=[]
    for c in SENTINELS:
        present=c in source_codes;d=decisions[c]
        sentinels.append({"primary_code":c,"in_wave1_remaining":present,
            "official_name_observed":bool(observations[c]),"official_names":sorted({o["name"] for o in observations[c]}),
            "cutoff_conflict":d["cutoff_conflict"],"target_protection":d["target_protection"],
            "r2_decision":"HARD_EXCLUDE" if present and d["hard_exclusion"] else "KEEP" if present else "NOT_IN_WAVE1_REMAINING",
            "r2_reason":[x["reason"] for x in d["chosen"]] if present else ["OUTSIDE_FIXED_INPUT_NOT_ADDED"],
            "name_source":[o["name_source"] for o in observations[c]],"source_ref":[o["source_ref"] for o in observations[c]]})
    write_csv("-sentinels.csv",sentinels,list(sentinels[0]))
    def saved(suffix):
        with (ROOT/DOCS/(PREFIX+suffix)).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
    e=saved("-excluded.csv");r=saved("-remaining.csv");a=saved("-ambiguous.csv")
    E={x["primary_code"] for x in e};R={x["primary_code"] for x in r}
    assert len(e)==len(E) and len(r)==len(R) and not E&R and E|R==source_codes and E==excluded and R==remaining
    assert {x["primary_code"] for x in a}<=R and len(a)==len(R)
    assert all(x["hard_exclusion"]=="TRUE" and x["cutoff_conflict"]==x["target_protection"]=="FALSE" for x in e)
    original={x["primary_code"]:x for x in source}
    assert all(all(x[k]==original[x["primary_code"]][k] for k in source[0]) for x in r)
    assert [x["primary_code"] for x in r]==[x["primary_code"] for x in source if x["primary_code"] not in E]
    assert len(e)+len(r)==9829
    reasons=collections.Counter(x["ambiguity_reason"] for x in a)
    counts={c:sum(c in decisions[x]["classes"] for x in source_codes) for c in (COMMODITY,MAINLAND)}
    overlap=sorted(c for c in E if len(decisions[c]["classes"])>1)
    stable_suffixes=("-classifier.py","-diagnostic.json","-excluded.csv","-remaining.csv","-ambiguous.csv","-evidence.csv","-sentinels.csv")
    stable_bindings=[]
    for suffix in stable_suffixes:
        path=ROOT/DOCS/(PREFIX+suffix);data=path.read_bytes()
        stable_bindings.append({"path":DOCS+path.name,"sha256":h(data),"bytes":len(data)})
    review_path=ROOT/DOCS/(PREFIX+"-accuracy-review.json")
    review=None
    if review_path.exists():
        review=json.loads(review_path.read_text(encoding="utf-8-sig"))
        assert review["status"]=="PASS"
        assert review["reviewed_stable_artifact_bindings"]==stable_bindings,"Independent review is stale"
    summary={"result":"FUND_EXCLUSION_WAVE2_R2_COMPLETE" if review else "AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW",
        "source_main_sha":MAIN,"wave1_sha":WAVE1,"rejected_wave2_r1_sha":R1,"r1_role":"REJECTED_DIAGNOSTIC_ONLY_NOT_AUTHORITY_OR_INPUT",
        "input_rows":9829,"input_unique_codes":len(source_codes),"cutoff":"2026-06-30",
        "official_name_mainland_strong_hits":diagnostic["official_name_mainland_strong_hits"],
        "official_name_commodity_strong_hits":diagnostic["official_name_commodity_strong_hits"],
        "diagnostic_artifact":DOCS+PREFIX+"-diagnostic.json",
        "proven_other_commodity":counts[COMMODITY],"proven_mainland_china_underlying":counts[MAINLAND],
        "raw_category_sum":sum(counts.values()),"overlap_code_count":len(overlap),
        "overlap_codes_and_classes":[{"primary_code":c,"classes":decisions[c]["classes"]} for c in overlap],
        "unique_r2_exclusion":len(E),"ambiguous_r2":len(a),"ambiguous_reason_counts":{k:reasons[k] for k in REASONS},
        "additional_ambiguity_reason_counts":{k:v for k,v in reasons.items() if k not in REASONS},
        "ambiguity_policy":"Every retained code is in ambiguous.csv with one exclusive primary routing reason; routing does not rewrite legal classification",
        "r2_excluded":len(E),"r2_remaining":len(R),"sentinels":sentinels,
        "commodity_control_presence":[{"primary_code":c,"in_wave1_remaining":c in source_codes,"official_names":sorted({o["name"] for o in observations[c]})} for c in COMMODITY_CHECKS],
        "r2_classifier_invalid":False,"known39_false_positives":sum(decisions[c]["hard_exclusion"] for c in targets),
        "known39_regression":"PASS","known_target_counts":dict(collections.Counter(targets.values())),
        "known39_codes":sorted(targets),"known159_control_count":159,
        "known_non_target_r2_control_matches":sum(decisions[c]["hard_exclusion"] for c in negatives),
        "known_non_target_r2_control_match_codes":sorted(c for c in negatives if decisions[c]["hard_exclusion"]),
        "controls_evidence_role":"198 control rows in evidence.csv are explicitly outside the fixed 9829 input; no control is inserted into excluded/remaining",
        "target_protected_input_codes":sorted(c for c in source_codes if decisions[c]["target_protection"]),
        "wave1_ambiguous_count":len(old_ambiguous),"wave1_ambiguous_independently_excluded_r2":len(old_ambiguous&E),
        "classification_history_changed":False,"mainland_listing_used_as_exclusion":False,"new_external_requests":0,
        "network_accounting":{"authorized_git_fetch_origin_performed":True,"new_external_fund_data_http_requests":0},
        "conservation":{"excluded_plus_remaining":len(e)+len(r),"intersection":len(E&R),"missing_input_codes":len(source_codes-(E|R)),
            "extra_codes":len((E|R)-source_codes),"duplicates":len(e)-len(E)+len(r)-len(R),"ambiguous_subset_of_remaining":True,
            "all_inherited_remaining_fields_unchanged":True,"exact_ordered_input_minus_union":True},
        "evidence_policy":{
            "A":"Verified official exact-code product name explicitly encoding an incompatible concrete mainland index or commodity/futures product is positive evidence; full legal recursion not required",
            "B":"Existing official structured underlying/product fields; current fields are not silently used to overwrite a conflicted cutoff name",
            "C":"Existing official legal mandate/target relationships; own benchmark alone is insufficient",
            "D":"Ordinary thematic words, generic provider/country labels and missing target identities are routing only",
            "priority":"legal_name_at_cutoff > cutoff official snapshot name > unconflicted exact-code official name",
            "cutoff_conflict":"Concrete index identity change (including unresolved deep-innovation cutoff identities), active/index product mismatch, feeder/direct product change or definite geographic contradiction is retained; CUTOFF_NAME_OR_PRODUCT_CONFLICT",
            "mixed_market_scope":"AH/A-H/A/H/A+H and other explicit mixed-market indices are retained for Wave3",
            "active_scope":"Concrete numeric index words do not turn an explicitly active stock-selection product into an index product",
            "target_protection":"Any official name or own structured field explicitly naming SP500/Nasdaq100 forces KEEP; no existing legal classification is rewritten",
            "provider_vs_geography":"Issuer brand such as 兴证全球 and provider brand such as 标普 are not geographic conflicts by themselves",
            "name_provenance":"Every official name/ref used in this run revalidated against fixed Git field, own code and exact name; inherited own-identity text extracts rechecked against bound local pages",
            "dictionary":{"numeric_rules":NUMERIC_RULES,"generic_prefixes":GENERIC_PREFIXES,"frame_pattern":FRAME_PATTERN,"commodity_product_rules":"Explicit futures, crude-oil, named commodity-price or broad-commodity products; industry stock words veto commodity class","target_pattern":TARGET_PATTERN},
        },
        "validated_name_reference_count":sum(len(observations[c]) for c in source_codes|set(targets)|negatives),
        "source_input_bindings":list(INPUTS.values()),"retained_local_official_evidence_bindings":list(LOCAL.values()),
        "stable_artifact_bindings":stable_bindings,"independent_accuracy_review":"PASS" if review else "PENDING",
        "accuracy_review_receipt":DOCS+review_path.name if review else None,
        "reviewed_author_candidate_commit":review.get("reviewed_author_candidate_commit") if review else None,
        "branch":BRANCH,"branch_base":WAVE1,"push":"NOT_REQUESTED_NOT_PERFORMED","merge":"NOT_PERFORMED",
        "next_action":"RETURN_TO_OWNER_FOR_WAVE3_DECISION"}
    (ROOT/DOCS/(PREFIX+".json")).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    report=f"""# 基金全集排除 Wave 2 Revision 2（2026-10-16）

STATUS = {summary['result']}
INDEPENDENT_ACCURACY_REVIEW = {summary['independent_accuracy_review']}

Wave1固定输入9,829码，本轮有证排除{len(E):,}码，剩余{len(R):,}码。商品{counts[COMMODITY]}、大陆具体指数{counts[MAINLAND]}，类别和{sum(counts.values())}，重叠{len(overlap)}（`{packed(summary['overlap_codes_and_classes'])}`），唯一并集{len(E)}。R1 `{R1}` 仅保留为用户拒绝的诊断，不作为输入或业务权威，不覆盖、不改其历史。

## 来源与修订依据

已按授权fetch origin，main=`{MAIN}`，无drift。独立分支`{BRANCH}`从Wave1 `{WAVE1}`建立。唯一研究输入是Wave1 remaining.csv的固定Git blob，SHA256 `{INPUTS[WAVE1+':'+DOCS+P1+'-remaining.csv']['sha256']}`；9829行/唯一代码，重复0。没有从R1 remaining、13822或14170重建输入。

证据等级A为官方exact-code正式产品名称直接编码的互斥具体指数、商品或期货产品；B为已有官方结构化标的字段；C为已有官方法律材料；D仅为普通关键词hint。A/B/C可排除，**本修订不再要求完整目标ETF法律递归作为唯一门槛**。中证500/沪深300/上证50/创业板ETF联接以及具体指数增强可直接按已验证正式名称排除。

全部名称来自已保存的官方字段：snapshot_name、snapshot_official_name、metadata_names、observed_catalog_short_names、normalized EID fundShortName、legal_name_at_cutoff等。每个使用的名称引用均回查不可变Git源行/JSON字段，校验主体primary_code和名称精确相等；既有法律身份表名称回查已绑定原文页。已核验{summary['validated_name_reference_count']}个名称引用；原始CSRC cutoff快照hash亦核验。没有第三方名称、fundId替代、同名或相邻份额推断。

## 先诊断，再应用门槛

独立`-diagnostic.json`在硬排除前输出：大陆强名称命中{diagnostic['official_name_mainland_strong_hits']}码，商品强名称命中{diagnostic['official_name_commodity_strong_hits']}码，含两类前100条示例及全部原始命中。诊断命中不直接等于最终排除；随后逐码应用源权威、exact-code、截止日冲突与目标保护。

优先截止日法律名，其次2026-06-30官方快照，再次无实质冲突的官方exact-code名称。具体指数身份变动、主动/指数类型不一致、ETF联接与直接指数产品不一致、明确地域冲突一律保留，记录CUTOFF_NAME_OR_PRODUCT_CONFLICT并路由相应冲突桶。`001074`出现量化驱动混合与沪深300增强名称，`023668`出现中证500与中证A500名称，均未排除。`159716`的深创100/深证100、`159721`的深创龙头/深证100名称无现有等价证明，保留；深创名称仅作冲突提示，不新增硬排除规则。简称差异、发行人品牌和指数供应商品牌本身不等于地域冲突；仍无法证明等价的具体指数别名保守保留。

TARGET_PROTECTION先于排除：任何正式名称或自有结构化字段出现标普500/标准普尔500/S&P500、纳斯达克100/纳指100/NASDAQ100等目标表达即KEEP。本轮输入目标保护命中{len(summary['target_protected_input_codes'])}码。未用代码前缀、SSE/SZSE上市地点推底层。

商品集合只按原油、明确商品/价格、豆粕/白银/有色金属等期货产品，不把黄金产业股票、石油产业股票、资源主题或国证石油天然气ETF机械当商品。明确中证/上证/深证等具体指数产品可以依大陆指数规则排除；泛称中国/中华/A股/国证/中证本身不触发。港股/境外/沪深港、AH/A-H/A/H/A+H、A股上限等混合地域不判纯大陆；其他境外指数和普通主动基金不在本轮排除。`017038`、`019505`的中证1000优选股票名称缺少指数/ETF/增强语义，按主动产品保留；明确指数增强仍可排除。

## Sentinel与控制

`-sentinels.csv`逐码记录9个指定sentinel的输入存在性、官方名称、冲突、决定与理由。000008/000051/000656/001051/001592/007937/161226在输入且正式名称明确，均按新规则排除。160216、160723不在固定输入，记录为NOT_IN_WAVE1_REMAINING；未为了命中控制而加入集合。其他商品测试代码的存在性见JSON `commodity_control_presence`。

同一分类器运行10只S&P500和29只Nasdaq100，误排0、回归PASS；159个既有NON_TARGET命中{summary['known_non_target_r2_control_matches']}码，代码`{packed(summary['known_non_target_r2_control_match_codes'])}`。控制共198行在evidence.csv以row_role单独标明，不进入本轮输入/排除/剩余集合。既有法律classification、channel_class、index_class、生产数据和目标总数均未改。

## 剩余与守恒

全部{len(a)}个剩余代码在ambiguous.csv获得一个互斥的主原因桶，而非继续使用R1的4077大桶。原因计数：`{packed(summary['ambiguous_reason_counts'])}`；其他原因`{packed(summary['additional_ambiguity_reason_counts'])}`。ACTIVE_FUND_DEFERRED、OTHER_INDEX_DEFERRED_TO_WAVE3是研究路由，不是新的法律分类。旧Wave1的254个模糊项只有满足本轮独立强证的{summary['wave1_ambiguous_independently_excluded_r2']}码被排，其余保留。

写出后重新读取验证：排除+剩余=9829，交集0、无丢码/新增码/重复；ambiguous是remaining子集（本包为逐码路由，二者代码集合相同）。remaining全部27个继承字段逐字符串保持且顺序严格为输入减去有证并集。excluded每行具备正式名称、所有官方名、源字段/定位/hash、冲突和保护标志、具体互斥token/对象及A/B/C证据等级。

## 独立审查与持久化

独立accuracy review状态为`{summary['independent_accuracy_review']}`，须由独立reviewer核验exact-code、官方来源、截止日冲突、正式名称强证、主题边界、Known39、sentinels与集合守恒。Worker自证不代替审查。若已通过，`-accuracy-review.json`保存独立回执和所审作者commit；分类器重跑会核对其7个稳定产物hash，变化即拒绝复用旧审查。

产物为excluded/remaining/ambiguous/evidence/sentinels五CSV、diagnostic JSON、汇总JSON、本报告、离线classifier、SHA256 manifest以及通过后的独立review回执。manifest覆盖其余全部产物，自身最终hash在返回包单列以避免循环。CSV为UTF-8 BOM/LF，代码六位文本。

重跑：`python {DOCS}{PREFIX}-classifier.py`；先诊断加`--diagnose`。仅Python标准库，固定Git对象及已绑定既有本地材料，无外部基金数据HTTP请求；明确授权的Git fetch仅作lineage检查，单列记账。没有官网查询、生产修改、R1覆盖、push、merge或Wave3自动执行。下一步`RETURN_TO_OWNER_FOR_WAVE3_DECISION`。
"""
    (ROOT/DOCS/(PREFIX+".md")).write_text(report,encoding="utf-8",newline="\n")
    manifest=ROOT/DOCS/(PREFIX+".sha256")
    hashes=[h(p.read_bytes())+"  "+p.name for p in sorted((ROOT/DOCS).glob(PREFIX+"*")) if p!=manifest]
    manifest.write_text("\n".join(hashes)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({k:summary[k] for k in ("result","official_name_mainland_strong_hits","official_name_commodity_strong_hits","proven_other_commodity","proven_mainland_china_underlying","unique_r2_exclusion","ambiguous_r2","ambiguous_reason_counts","r2_remaining","known39_false_positives","known_non_target_r2_control_matches","independent_accuracy_review")},ensure_ascii=False,indent=2))
    print("SAVED_EXACT_CODE_CONSERVATION_AND_FIELD_PRESERVATION=PASS")


def run():
    ap=argparse.ArgumentParser();ap.add_argument("--diagnose",action="store_true");args=ap.parse_args()
    safeguards()
    source,observations,structured,targets,negatives,old_ambiguous=gather()
    d=diagnostics(source,observations)
    if args.diagnose:
        print(json.dumps({k:v for k,v in d.items() if k!="all_raw_strong_hits"},ensure_ascii=False,indent=2));return
    decisions={c:classify(c,observations,structured) for c in observations}
    assert not any(decisions[c]["hard_exclusion"] for c in targets),"CLASSIFIER_INVALID"
    source_codes={r["primary_code"] for r in source}
    for c in SENTINELS:
        if c in source_codes and not decisions[c]["cutoff_conflict"]:
            assert decisions[c]["hard_exclusion"],"R2_CLASSIFIER_INVALID: sentinel "+c
    save(source,observations,structured,targets,negatives,old_ambiguous,d,decisions)


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
