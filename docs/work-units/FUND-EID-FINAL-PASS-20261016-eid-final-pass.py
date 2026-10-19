"""Deterministic, offline EID research adjudication; never sends network requests."""
from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime
from functools import lru_cache
from urllib.parse import urlsplit, parse_qs
import argparse, collections, csv, hashlib, importlib.util, io, json, re, subprocess

ROOT=Path(__file__).resolve().parents[2]
DOCS=ROOT/'docs/work-units'
EVIDENCE=Path(r'D:\Asset Manage\fund-eid-final-pass-evidence-20261016')
PREFIX='FUND-EID-FINAL-PASS-20261016'
MAIN='a949d88ca81d8994a033aa795a80c85876ac7181'
PARENT='d03bedef805655e271788a38545c2941b22cac3f'
INPUT='docs/work-units/FUND-FINAL-IDENTIFICATION-INPUT-20261016.csv'
INPUT_HASH='eeaff04aecc955cd2e255246c6e9cbe079df4635679937cfdc05c9b48b33e8e1'
CUTOFF='2026-06-30'
SP,ND,NON,CHANNEL,INSUFF,NOINFO,TECH=(
    'EID_TARGET_SP500','EID_TARGET_NASDAQ100','EID_NON_TARGET_PROVEN',
    'EID_TARGET_INDEX_CHANNEL_UNRESOLVED','EID_INFORMATION_INSUFFICIENT',
    'EID_NO_INFORMATION','EID_QUERY_TECHNICAL_FAILURE')
STATES=(SP,ND,NON,CHANNEL,INSUFF,NOINFO,TECH)
UNRESOLVED=(CHANNEL,INSUFF,NOINFO,TECH)

def digest(b): return hashlib.sha256(b).hexdigest()
def norm(s): return re.sub(r'\s+','',s).upper().replace('（','(').replace('）',')').replace('－','-').replace('–','-').replace('＆','&')
def packed(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def jsonlines(p): return [json.loads(s) for s in p.read_text('utf-8-sig').splitlines() if s.strip()] if p.exists() else []
def git_bytes(path): return subprocess.check_output(['git','show',PARENT+':'+path],cwd=ROOT)
def fixed_json(name): return json.loads(git_bytes('docs/work-units/'+name))
def fixed_csv(name): return list(csv.DictReader(io.StringIO(git_bytes('docs/work-units/'+name).decode('utf-8-sig'))))

@lru_cache(maxsize=1)
def inputs():
    raw=git_bytes(INPUT);assert digest(raw)==INPUT_HASH
    rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    assert len(rows)==len({r['primary_code'] for r in rows})==1715
    return rows

class Tables(HTMLParser):
    """Leaf rows retain cells and anchor occurrence, plus labelled detail IDs."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.rows=[];self.texts=[];self.ids={};self.id_stack=[]
        self.anchor=None;self.occ=-1;self.counts=collections.Counter();self.skip=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style'):self.skip+=1
        if tag=='a' and a.get('name'):
            self.anchor=a['name'];self.occ=self.counts[self.anchor];self.counts[self.anchor]+=1
        if a.get('id') in ('sp_fundName','sp_fundCode'):self.id_stack.append((tag,a['id'],[]))
        if tag=='table':
            for r in self.stack:
                if r['current'] is not None:r['nested']=True
        if tag=='tr':self.stack.append(dict(cells=[],current=None,nested=False,anchor=self.anchor,occ=self.occ))
        if tag in ('td','th') and self.stack:self.stack[-1]['current']=[]
    def handle_data(self,s):
        if self.skip:return
        self.texts.append(s)
        for _,_,values in self.id_stack:values.append(s)
        for r in self.stack:
            if r['current'] is not None:r['current'].append(s)
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
        if self.id_stack and self.id_stack[-1][0]==tag:
            _,key,values=self.id_stack.pop();self.ids[key]=re.sub(r'\s+',' ',' '.join(values)).strip()
        if tag in ('td','th') and self.stack:
            r=self.stack[-1]
            if r['current'] is not None:r['cells'].append(re.sub(r'\s+',' ',' '.join(r['current'])).strip());r['current']=None
        if tag=='tr' and self.stack:
            r=self.stack.pop()
            if not r['nested'] and r['cells']:
                self.rows.append(dict(anchor=r['anchor'],occurrence_0=r['occ'],ordinal_0=len(self.rows),cells=r['cells'],label=r['cells'][0],value=' '.join(r['cells'][1:])))

def asset_identity(name):
    n=norm(name)
    if re.search(r'大宗商品配置(?:证券投资基金|基金|[（(]|$)',n):return 'COMMODITY'
    for pattern,identity in ((r'货币市场|货币型|货币基金|货币$','MONEY_MARKET'),(r'债券型|债券指数|债券证券|纯债|同业存单|债券(?:ETF|基金|[（(]|$)','BOND'),(r'基础设施证券投资基金|REIT','REIT'),(r'原油|商品期货|商品指数|能源化工期货|有色金属期货|豆粕期货|农产品期货|上海金(?:交易型|ETF|基金|联接|现货|合约|指数|[（(]|$)','COMMODITY')):
        if re.search(pattern,n):return identity
    if re.search(r'黄金|白银',n) and not re.search(r'股|产业|矿业|行业',n):return 'COMMODITY'
    return ''

@lru_cache(maxsize=1)
def index_module():
    name='FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016-classifier.py'
    namespace={'__name__':'offline_frozen_index_rules','__file__':str(DOCS/name)}
    exec(compile(git_bytes('docs/work-units/'+name),name,'exec'),namespace)
    return namespace

def index_identity(text,structured=False):
    n=norm(text)
    if structured or re.search(r'指数|ETF|交易型|联接',n):
        if re.search(r'创业板(?:指数|指(?=ETF|交易型|型|$))',n):
            return {'identity':'创业板指数','family':'MAINLAND_CHINA_OTHER_INDEX','target':False}
        clearing=re.search(r'上海清算所[^。；;]{2,70}?指数',n)
        if clearing:return {'identity':clearing.group(),'family':'BOND_OTHER_INDEX','target':False}
    if (structured or re.search(r'指数|ETF|交易型|联接',n)) and re.search(r'中证A股(?:指数|ETF|交易型|增强)|战略新兴成(?:份)?指(?:数)?',n):
        return {'identity':'中证A股指数' if '中证A股' in n else '战略新兴成指','family':'MAINLAND_CHINA_OTHER_INDEX','target':False}
    if structured and re.fullmatch(r'(?:目标|标的|相关|该|上述|本|参考|市场)?(?:股票)?(?:指数|INDEX)',n):return None
    provider=bool(re.search(r'标普|标准普尔|S&P|SP500|NASDAQ|纳斯达克|纳指|沪深|沪港深|沪深港|港股通|香港|中华交易服务|新华|上海清算所|中证|上证|深证|国证|北证|科创|创业板|恒生(?!前海)|恒指|日经|NIKKEI|TOPIX|东证|DAX|CAC|STOXX|MSCI|FTSE|富时|RUSSELL|罗素|道琼斯|DOWJONES|中债|华证|央视|CES|中概互联|湾创100|创精选88',n))
    if structured and not provider:return None
    # Explicit composite/next-generation/equal-weight variants, including names
    # that do not contain the number 100, must not become full Nasdaq100.
    if re.search(r'NASDAQ|纳斯达克|纳指',n) and re.search(r'NEXTGENERATION|下一代|新一代|COMPOSITE|综合|EQUALWEIGHT|等权|BIOTECH|生物|ESG',n):
        if structured or re.search(r'指数|ETF|INDEX|交易型|联接',n):return {'identity':text,'family':'NASDAQ_FAMILY_NON100','target':False}
    matches=index_module()['resolve_index'](text,structured=structured)
    if matches and not provider and matches[0]['family']=='OTHER_EXPLICIT_INDEX' and not re.search(r'\d{2,}',matches[0]['identity']):return None
    return matches[0] if len(matches)==1 else None

def active_name(name):
    n=norm(name)
    if re.search(r'联接|指数|INDEX',n):return ''
    if re.search(r'FOF|基金中基金',n):
        if re.search(r'主动.*配置|主动.*基金精选|主动.*精选基金',n):return 'ACTIVE_FOF_ALLOCATION'
        return ''
    if re.search(r'ETF|交易型开放式',n):return ''
    if '证券投资基金' not in n:return ''
    if re.search(r'混合型|灵活配置',n) and re.search(r'精选|优选|成长|价值|策略|配置|优势|回报|主动|轮动|均衡|绝对收益',n):return 'ACTIVE_MIXED_LEGAL_NAME'
    if '股票型' in n and re.search(r'精选|优选|成长|价值|优势|策略|主动|选股',n):return 'ACTIVE_STOCK_LEGAL_NAME'
    return ''

def cutoff_name_conflict(current,interim):
    """Material category/structure/index disagreement, not a fuzzy name join."""
    c,n=norm(current),norm(interim)
    oldasset,newasset=asset_identity(interim),asset_identity(current)
    if oldasset and oldasset!=newasset:return True
    if newasset and re.search(r'股票|混合|灵活配置',n) and not oldasset:return True
    for pattern in (r'联接',r'FOF|基金中基金'):
        if bool(re.search(pattern,n))!=bool(re.search(pattern,c)) and re.search(pattern,n):return True
    oldindex,newindex=index_identity(interim),index_identity(current)
    if oldindex and newindex:
        a,b=oldindex['identity'],newindex['identity']
        if a!=b and a not in b and b not in a:return True
    if oldindex and not newindex and active_name(current):return True
    return False

def own_passive(fields,name):
    if re.search(r'联接|指数|INDEX',norm(name)):return True
    if re.search(r'ETF|交易型开放式',norm(name)) and not re.search(r'FOF|基金中基金',norm(name)):return True
    text=' '.join(f['value'] for f in fields if f['label'] in ('投资目标','投资策略'))
    if re.search(r'(?:不|并不|不是)(?:进行|采用|实施|以)?(?:主动管理|主动投资|主动(?:的)?投资管理|主动(?:的)?资产配置|主动配置)|非主动(?:管理|投资|资产配置|配置)',norm(text)):return True
    if re.search(r'FOF|基金中基金',norm(name)):
        return bool(re.search(r'目标ETF|目标基金(?:为|是)|本基金(?:的)?标的指数|本基金[^。；;，,]{0,40}(?:紧密|被动)(?:跟踪|复制)[^。；;，,]{0,35}(?:指数|INDEX|目标ETF)',norm(text)))
    return bool(re.search(r'标的指数|目标ETF|目标基金(?:为|是)|(?:紧密|被动|有效|持续)?(?:跟踪|追踪)(?:目标指数|指数|标的指数|目标ETF)|本基金[^。；;，,]{0,40}(?:紧密|被动|有效|持续)(?:跟踪|追踪|复制)[^。；;，,]{0,35}(?:指数|INDEX)|(?:完全|抽样)复制(?:法|策略|指数)|本基金(?:以|采用|采取|运用|主要采用|主要采取|是(?:一只|一个)?|为(?:一只|一个)?)?被动(?:式)?(?:跟踪|追踪|复制|投资|管理)',norm(text)))

@lru_cache(maxsize=2000)
def parse_report(path,expected_hash,code):
    raw=Path(path).read_bytes();assert digest(raw)==expected_hash
    p=Tables();p.feed(raw.decode('utf-8-sig'))
    intro=[];names=0;target_rows=[]
    for r in p.rows:
        if r['anchor']!='tabItem1_fundIntro' or r['occurrence_0']!=0:continue
        if norm(r['label'])=='基金名称':names+=1
        if names<=1:intro.append(r)
        else:target_rows.append(r)
    def field(rows,label):return next((r['value'] for r in rows if norm(r['label'])==label),'')
    name=field(intro,'基金名称');owncode=norm(field(intro,'基金主代码'))
    text=norm(' '.join(p.texts))
    application_error=not owncode and bool(re.search(r'系统异常|系统错误|访问受限|访问频繁|验证码|CAPTCHA|ACW_SC__V2|ACCESSDENIED',norm(raw.decode('utf-8-sig'))))
    period=bool(re.search(r'(?:2026|二[〇零0]二六)年?(?:中期|半年度)报告',text) and re.search(r'2026(?:年|-)0?6(?:月|-)30日?',text))
    fields=[]
    for label in ('投资目标','投资策略','业绩比较基准','风险收益特征'):
        r=next((r for r in p.rows if r['anchor']=='tabItem1_explain' and r['occurrence_0']==0 and norm(r['label'])==label),None)
        if r:fields.append(r)
    history=[];history_clauses=[]
    for match in re.finditer(r'[^。；;]{0,100}(?:本基金|基金名称)[^。；;]{0,100}(?:更名|转型|标的指数.{0,10}变更|目标ETF.{0,10}变更|投资策略.{0,10}变更)[^。；;]{0,180}',text):
        s=match.group()
        dates=[f'{int(y):04d}-{int(m):02d}-{int(d):02d}' for y,m,d in re.findall(r'(20\d{2})(?:年|-|/)(\d{1,2})(?:月|-|/)(\d{1,2})日?',s)]
        history_clauses.append(dict(text=s,dates=dates))
        if re.search(r'2026(?:年|-|/)(?:0?[7-9]|1[0-2])(?:月|-|/)',s):history.append(s)
    target_code=field(target_rows,'基金主代码');target_name=field(target_rows,'基金名称')
    operation=field(intro,'基金运作方式');exchange=field(intro,'基金份额上市的证券交易所')
    channel='PROVEN_EXCHANGE_ONLY' if '交易型开放式' in norm(operation) else 'PROVEN_DUAL_CHANNEL' if '开放式' in operation and exchange else 'PROVEN_OTC_ACCESSIBLE' if '开放式' in operation and '交易型' not in operation else 'CHANNEL_STILL_UNKNOWN'
    aliases=[name]+[value for r in intro if re.search(r'基金简称|场内简称|下属.*简称',r['label']) for value in r['cells'][1:]]
    return dict(primary_code=owncode,name=name,identity_valid=owncode==code,application_error=application_error,period_valid=period,fields=fields,intro=intro,own_aliases=aliases,own_history_clauses=history_clauses,
        operation=operation,exchange=exchange,channel=channel,target_etf_code=target_code,target_etf_name=target_name,
        post_cutoff_history=history,raw_path=path,sha256=expected_hash,contract_date=field(intro,'基金合同生效日'))

def inherited_conflict_resolved(legal,source):
    if not legal['identity_valid'] or not legal['period_valid'] or legal['post_cutoff_history']:return False
    aliases={norm(x) for x in legal.get('own_aliases',[]) if x}
    names=json.loads(source.get('all_official_names','[]'))
    if not names:return False
    for name in names:
        n=norm(name)
        if n in aliases:continue
        established=False
        for clause in legal.get('own_history_clauses',[]):
            if not clause['dates'] or max(clause['dates'])>CUTOFF:continue
            if len(n)>=8 and n in clause['text'] and norm(legal['name']) in clause['text'] and re.search(r'更名为|变更为|转型为',clause['text']):
                established=True;break
        if not established:return False
    return True

@lru_cache(maxsize=2000)
def parse_detail(path,expected_hash,code):
    raw=Path(path).read_bytes();assert digest(raw)==expected_hash
    p=Tables();p.feed(raw.decode('utf-8-sig'))
    pairs={}
    for r in p.rows:
        for i in range(0,len(r['cells'])-1,2):pairs[norm(r['cells'][i])]=r['cells'][i+1]
    owncode=p.ids.get('sp_fundCode','');name=p.ids.get('sp_fundName','')
    return dict(primary_code=owncode,name=name,identity_valid=owncode==code,operation=pairs.get('基金运作方式',''),
        category=pairs.get('基金类别',''),contract_date=pairs.get('基金合同生效日期',''),rows=p.rows,raw_path=path,sha256=expected_hash)

def classify_legal(name,fields=(),channel='CHANNEL_STILL_UNKNOWN',formal=True):
    asset=asset_identity(name)
    if asset:return dict(status=NON,reason='POSITIVE_EID_ASSET_IDENTITY',identity=asset,family='MUTUALLY_EXCLUSIVE_ASSET_CLASS',channel=channel)
    identity=index_identity(name)
    if not identity:
        for f in fields:
            if f['label'] not in ('投资目标','投资策略'):continue
            n=norm(f['value'])
            # Resolve an explicitly labelled index and the reverse wording
            # "select X index as the tracking target" within the fund's own
            # affirmative mandate, never a comparator or optional holding.
            for sentence in re.split(r'[。；;]',n):
                if re.search(r'不以|不跟踪|不追踪|不复制|并非|不是.{0,20}标的|如果|假如|若|(?:可以|可|允许).{0,8}(?:投资|选择|采用|将)',sentence):continue
                if not re.search(r'本基金|^标的指数(?:为|是|采用|[-—:：])',sentence):continue
                if re.search(r'FOF|基金中基金',norm(name)) and not re.search(r'本基金(?:的)?标的指数|本基金(?:紧密|被动)(?:跟踪|复制)',sentence):continue
                for role,pattern in enumerate((r'标的指数(?:为|是|采用|[-—:：])+([^。；;]{2,150}?(?:指数|INDEX))',r'(?:选择|以|将)([^。；;]{2,100}?(?:指数|INDEX))(?:作为|为)(?:本基金(?:的)?)?(?:标的|跟踪目标|目标)指数')):
                    if role==0 and not re.search(r'本基金(?:的)?标的指数|^标的指数|本基金[^。；;]{0,40}(?:紧密|被动|持续|有效)?(?:跟踪|追踪|复制)标的指数',sentence):continue
                    for match in re.finditer(pattern,sentence):
                        if role==1 and re.search(r'目标基金|目标ETF|所投资基金|该ETF|该基金|投资于',sentence[:match.start()]):continue
                        candidate=index_identity(match.group(1),structured=True)
                        if candidate:identity=candidate;break
                    if identity:break
                if identity:break
            if identity:break
            # The selected phrase must positively state the fund's own target
            # or tracking mandate. A comparator/reference sentence is excluded.
            for m in re.finditer(r'(?:标的指数(?:为|是|采用)?|(?:紧密|被动|有效|持续)?(?:跟踪|追踪)|复制)([^。；;]{2,150}?(?:指数|INDEX))',n):
                sentence=n[max(n.rfind('。',0,m.start()),n.rfind('；',0,m.start()),n.rfind(';',0,m.start()))+1:]
                sentence=re.split(r'[。；;]',sentence,maxsplit=1)[0]
                if re.search(r'不以|不跟踪|不追踪|不复制|并非|非跟踪|非被动|不是.{0,20}标的',sentence):continue
                if re.search(r'(?:可以|可投资|投资于|选择|持有)[^。；;]{0,60}(?:跟踪|追踪|复制)',sentence):continue
                own_scope=bool(re.search(r'本基金(?:的)?标的指数|本基金[^。；;]{0,55}(?:紧密|被动)?(?:跟踪|追踪|复制)|^(?:本基金)?(?:以)?(?:紧密|被动)(?:跟踪|追踪|复制)|^标的指数',sentence))
                if not own_scope:continue
                if re.search(r'FOF|基金中基金',norm(name)) and not re.search(r'本基金(?:的)?标的指数|本基金(?:紧密|被动)(?:跟踪|复制)',sentence):continue
                phrase=m.group(1)
                if re.search(r'比较|参考|参照|基准|不以|不跟踪|并非',m.group()):continue
                candidate=index_identity(phrase,structured=True)
                if candidate:identity=candidate;break
            if identity:break
    if identity:
        if not identity['target']:return dict(status=NON,reason='POSITIVE_EID_OTHER_INDEX_IDENTITY',identity=identity['identity'],family=identity['family'],channel=channel)
        status=SP if identity['identity']=='SP500' else ND
        if channel not in ('PROVEN_OTC_ACCESSIBLE','PROVEN_DUAL_CHANNEL'):status=CHANNEL
        return dict(status=status,reason='OWN_FULL_TARGET_INDEX_CONFIRMED',identity=identity['identity'],family=identity['family'],channel=channel)
    passive=own_passive(fields,name)
    active=active_name(name) if formal else ''
    if not passive:
        for f in fields:
            if f['label'] not in ('投资目标','投资策略'):continue
            n=norm(f['value'])
            clauses=re.split(r'[。；;]',n)
            n='。'.join(c for c in clauses if not re.search(r'(?:不|并不|不得|禁止|非|未)(?:进行|采用|使用|做|实施|依赖|依靠)?(?:主动)?(?:挖掘|甄选|确定|调整|选股|个股选择|基金优选|精选|优选|筛选|选取|选择|股票筛选|股票选择|股票精选|动态调整|判断市场时机|择时)|(?:不|并不|不得)对[^。；;]{0,40}(?:股票|个股|证券)[^。；;]{0,15}(?:选择|筛选|精选)|(?:可以|可)投资于|所投资基金(?:采用|进行)',c))
            positive=re.search(r'主动管理|主动投资|积极主动.{0,5}投资管理|积极(?:的)?股票投资|自下而上|精选个股|精选股票|股票精选|个股选择|个股精选|股票选择|基本面研究|价值投资|成长投资|行业轮动|定量选股|主动量化选股|基金精选|精选基金|优选基金|动态.{0,15}资产配置|资产动态调整|资产配置.{0,20}(?:调整|优化)',n)
            positive=positive or re.search(r'资产在[^。；;]{0,70}投资比例[^。；;]{0,12}动态调整',n)
            positive=positive or re.search(r'主动(?:的)?投资管理|主动判断市场时机|主动择时|主动(?:的)?资产配置|主动配置|动态调整策略[^。；;]{0,100}(?:增加|提高)[^。；;]{0,12}权益类资产配置比例[^。；;]{0,100}(?:降低|减少)[^。；;]{0,12}权益类资产配置比例',n)
            positive=positive or re.search(r'(?:动态|灵活|适时)(?:地)?调整[^。；;]{0,100}(?:各大类资产|各类资产|资产类别|资产配置|股票|债券)[^。；;]{0,60}(?:比例|权重)|(?:资产|股票|债券)[^。；;]{0,100}(?:配置比例|投资比例|配置权重|投资权重)[^。；;]{0,60}(?:动态|灵活|适时)(?:地)?调整|(?:大类资产|资产类别)[^。；;]{0,60}(?:比例|权重)[^。；;]{0,40}(?:动态|灵活|适时)(?:地)?(?:调整|优化)|资产[^。；;]{0,100}配置比例[^。；;]{0,35}动态优化(?:投资)?组合|动态确定[^。；;]{0,100}(?:配置比例|投资比例|权重)',n)
            # Positive own discretionary allocation requires a decision action
            # and an allocation object; macro/valuation discussion alone is not
            # evidence. These are own labelled fields, after child/negation
            # filtering, with the fixed-index/target-fund guards above intact.
            for statement in re.split(r'[。；;]',n):
                macro=bool(re.search(r'宏观经济|宏观政策|宏观及市场|经济环境|经济周期|政策面|市场发展趋势|证券市场发展趋势|市场因素|市场面|证券市场走势|资产配置模型|战略资产配置|战术资产配置',statement))
                if macro:
                    positive=positive or re.search(r'(?:确定|决定|调整|优化)[^。；;]{0,100}(?:股票|债券|大类资产|各类资产|资产配置|投资组合)[^。；;]{0,60}(?:比例|权重)|(?:股票|债券|大类资产|各类资产|投资组合)[^。；;]{0,100}(?:比例|权重)[^。；;]{0,40}(?:确定|调整|优化)|适度动态配置|在大类资产中进行配置|(?:进行|开展|实施)[^。；;]{0,20}(?:合理的)?资产配置|(?:选取|选择)[^。；;]{0,25}资产(?:种类|类别)',statement)
                    multiple_assets=sum(bool(re.search(pattern,statement)) for pattern in (r'股票|权益类',r'债券|固定收益',r'现金|货币'))>=2
                    if multiple_assets:
                        positive=positive or re.search(r'(?:进行|开展|合理地?进行)[^。；;]{0,100}(?:资产|股票|债券|现金)[^。；;]{0,50}(?:合理)?配置',statement)
                    positive=positive or re.search(r'(?:评估|分析)[^。；;]{0,35}各类资产[^。；;]{0,35}风险收益[^。；;]{0,30}动态调整策略',statement)
            positive=positive or re.search(r'(?:采用|采取|运用)[^。；;]{0,30}自上而下[^。；;]{0,70}(?:资产配置|大类配置|配置资产)|自主研发[^。；;]{0,30}大类资产配置|股债轮动',n)
            if re.search(r'风险平价策略[^。；;]{0,25}大类资产配置',n) and re.search(r'分散投资于不同风险收益特征的基金',n):positive=True
            positive=positive or re.search(r'优选投资标的|对看好[^。；;]{0,35}增加投资[^。；;]{0,35}对看淡[^。；;]{0,35}减少投资',n)
            if not re.search(r'FOF|基金中基金',norm(name)):
                positive=positive or re.search(r'选股(?:模型|策略)|(?:量化|基本面|模型)[^。；;]{0,12}选股|市场中性策略|股票筛选|个股的(?:精选|选择)|(?:精选|优选|筛选|选取|选择)[^。；;]{0,100}(?:股票|个股|上市公司|企业|公司|证券)|(?:股票|个股|上市公司|证券)[^。；;]{0,40}(?:研究和)?(?:精选|筛选)|挑选[^。；;]{0,40}(?:企业|公司|股票|个股)|(?:挖掘|甄选)[^。；;]{0,100}(?:股票|个股|上市公司|企业|公司)',n)
            if re.search(r'FOF|基金中基金',norm(name)):
                positive=positive or re.search(r'基金优选|(?:选择|选取)[^。；;]{0,60}基金[^。；;]{0,20}构建|(?:精选|优选|筛选).{0,15}(?:基金|管理人)|基金(?:组合)?.{0,25}(?:筛选|评分)|(?:定性|定量).{0,50}(?:选择|精选|筛选)|灵活投资于多种|基金投资选择策略',n)
            if positive:active='POSITIVE_OWN_ACTIVE_STRATEGY';break
    if active and not passive:return dict(status=NON,reason=active,identity='ACTIVE_NON_INDEX_MANDATE',family='ACTIVE_NON_INDEX',channel=channel)
    reason='TARGET_ETF_NOT_RESOLVED' if re.search(r'联接|目标ETF|目标基金',norm(name+' '.join(f['value'] for f in fields if f['label']!='业绩比较基准'))) else 'FOF_RELATION_NOT_RESOLVED' if re.search(r'FOF|基金中基金',norm(name)) else 'ACTIVE_OR_PASSIVE_AMBIGUOUS'
    if not passive and any(index_identity(f['value'],True) for f in fields if f['label']=='业绩比较基准'):reason='BENCHMARK_ONLY'
    return dict(status=INSUFF,reason=reason,identity='',family='',channel=channel)

class Dataset:
    def __init__(self):
        self.rows=inputs();self.bycode={r['primary_code']:r for r in self.rows}
        self.metadata=collections.defaultdict(list)
        for r in fixed_csv('FUND-EID-METADATA-20261016-normalized-metadata.csv'):self.metadata[r['fundCode']].append(r)
        self.old_catalog={r['receipt_id']:r for r in map(json.loads,git_bytes('docs/work-units/FUND-EID-METADATA-20261016-raw-manifest.jsonl').decode().splitlines())}
        self.graph=fixed_json('FUND-TARGET-CLOSURE-20261016-relation-graph.json')['graph']
        self.known39={r['primary_code']:r for r in self.graph['target_paths']};assert len(self.known39)==39
        self.inherited={r['primary_code']:dict(raw=r['raw'],source_url=r['source_url'],report_id=r['catalog_uploadInfoId'],upload_info_id=r['catalog_uploadInfoId'],fund_id=r['catalog_fundId']) for r in fixed_json('FUND-CANDIDATE264-20261016-cases.json')['rows']}
        self.receipts={}
        for path in (Path(r'D:\Asset Manage\business-closure-wave3-evidence-20261016\fund\capture-receipts.json'),Path(r'D:\Asset Manage\business-closure-wave2-evidence-20261016\fund\mechanism-receipts.json')):
            for r in json.loads(path.read_text('utf-8')):
                if r.get('sha256') and urlsplit(r.get('url','')).hostname=='eid.csrc.gov.cn':self.receipts[r['sha256']]=r
        for path in (Path(r'D:\Asset Manage\fund-only-eid-evidence-20261016\selective-legal\capture-events.jsonl'),Path(r'D:\Asset Manage\fund-candidate264-evidence-20261016\http\capture-events.jsonl')):
            for r in jsonlines(path):
                if r.get('sha256'):self.receipts[r['sha256']]=r
        for n in self.graph['nodes']:
            if n['type']=='FUND_PRIMARY' and n.get('code') in self.known39:
                raw=n['legal_name_evidence']['raw'];receipt=self.receipts.get(raw['sha256'],{})
                assert receipt, ('MISSING_KNOWN39_ORIGINAL_RECEIPT',n['code'],raw)
                self.inherited[n['code']]=dict(raw=raw,source_url=receipt['url'],report_id=receipt.get('id',''),upload_info_id='',fund_id='')
        self.refresh()
    def refresh(self):
        self.queries={(r['primary_code'],r['query_kind']):r for r in jsonlines(EVIDENCE/'queries.jsonl')}
        for r in jsonlines(EVIDENCE/'additional-metadata.jsonl'):self.metadata[r['primary_code']]=r['metadata']
    def legal(self,code):
        new=self.queries.get((code,'body'))
        if new and new['outcome']=='SUCCESS':
            r=new['receipt'];return parse_report(r['raw_path'],r['sha256'],code),r['source_url'],r
        old=self.inherited.get(code)
        if old:
            r=old['raw'];return parse_report(r['path'],r['sha256'],code),old['source_url'],dict(raw_path=r['path'],sha256=r['sha256'],source_url=old['source_url'],inherited=True)
        return None,None,None
    def decision(self,code,visited=()):
        source=self.bycode.get(code,{})
        fund=self.queries.get((code,'fund'));detail=self.queries.get((code,'detail'));reports=self.queries.get((code,'reports'))
        metas=self.metadata.get(code,[]);rows=fund.get('rows') or [] if fund else []
        report_rows=reports.get('rows') or [] if reports else []
        ids=sorted({str(r['idStr']) for r in rows}|{str(r['fundId']) for r in metas}|{str(r['fundId']) for r in report_rows})
        name=rows[0]['shortName'] if rows else metas[0]['fundShortName'] if metas else report_rows[0].get('fundShortName','') if report_rows else ''
        attempts=list(dict.fromkeys(a for (c,_),q in self.queries.items() if c==code for a in q.get('attempt_ids',[])))
        result=dict(primary_code=code,official_name=name,eid_identity_found=bool(rows or metas or report_rows),eid_fund_ids=ids,eid_report_count=max(len(metas),int(reports.get('reported_total') or len(report_rows)) if reports else 0),
            final_eid_status=INSUFF,resolved_index_identity='',resolved_index_family='',target_etf_code='',target_etf_name='',
            channel_status='CHANNEL_STILL_UNKNOWN',decision_reason='REPORT_BODY_NOT_AVAILABLE',evidence_type='FRESH_EXACT_CODE_EID_FUND_REGISTRY_QUERY' if fund else '',evidence_url=fund['receipt']['source_url'] if fund else '',
            evidence_report_id='',evidence_upload_info_id='',evidence_period='',evidence_hash=fund['receipt'].get('sha256','') if fund else '',source_route=source.get('final_route','KNOWN39_CONTROL'),
            query_attempts=attempts,positive_proof=[],recursive_chain=[],cutoff_conflict_reviewed=False,cutoff_review_note='')
        def finish(status,reason):
            result.update(final_eid_status=status,decision_reason=reason,eid_no_information=status==NOINFO,eid_information_insufficient=status==INSUFF,manager_site_required=status in UNRESOLVED)
            return result
        if not fund or fund['outcome']!='SUCCESS':return finish(TECH,'EXACT_CODE_QUERY_NOT_COMPLETED' if not fund else 'EXACT_CODE_QUERY_EXHAUSTED_FINITE_RETRIES')
        if len(ids)>1:return finish(INSUFF,'LEGAL_NAME_CONFLICT')
        if detail and detail['outcome']=='SUCCESS':
            receipt=detail['receipt'];current=parse_detail(receipt['raw_path'],receipt['sha256'],code)
            after=current['contract_date'] and current['contract_date']>CUTOFF
            changed=metas and current['identity_valid'] and cutoff_name_conflict(current['name'],metas[0]['fundShortName'])
            if after or changed:
                result.update(official_name=current['name'],evidence_type='FRESH_FORMAL_IDENTITY_WITH_VISIBLE_CUTOFF_CONFLICT',evidence_url=receipt['source_url'],evidence_hash=receipt['sha256'],
                    cutoff_conflict_reviewed=True,cutoff_review_note='Contract effectiveness after cutoff or material formal identity disagreement with retained interim identity; current name does not overwrite cutoff.')
                return finish(INSUFF,'CUTOFF_CONFLICT')
        if source.get('cutoff_conflict')=='TRUE':
            # Route F does not skip EID legal reads. Preserve the conflict until
            # a historical effective-date chain resolves it; current aliases
            # and an interim publication alone do not erase contrary history.
            for kind in ('detail','reports','interim','view','body'):
                q=self.queries.get((code,kind))
                if q and q['outcome']=='TECHNICAL_FAILURE':return finish(TECH,kind.upper()+'_QUERY_EXHAUSTED_FINITE_RETRIES')
            law,url,receipt=self.legal(code)
            resolved=law and inherited_conflict_resolved(law,source)
            if law and not resolved:
                if law.get('application_error'):return finish(TECH,'BODY_RESPONSE_APPLICATION_ERROR')
                if law['primary_code'] and not law['identity_valid']:return finish(INSUFF,'LEGAL_NAME_CONFLICT')
                result.update(official_name=law['name'],evidence_type='OWN_INTERIM_LEGAL_BODY_WITH_UNRESOLVED_INHERITED_CUTOFF_CONFLICT',evidence_url=url,
                    evidence_hash=law['sha256'],evidence_period=CUTOFF if law['period_valid'] else '',positive_proof=law['fields'],cutoff_conflict_reviewed=True,
                    cutoff_review_note='Own report read; the inherited conflicting name/history relationship has not been established effective at cutoff. Retain for manager historical evidence.')
                old=self.inherited.get(code,{})
                body=self.queries.get((code,'body'));params=body['receipt'].get('query_params',{}) if body else {}
                result.update(evidence_upload_info_id=str(params.get('uploadInfoId',old.get('upload_info_id',''))),evidence_report_id=str(params.get('uploadInfoId',old.get('report_id',''))),
                    target_etf_code=law['target_etf_code'],target_etf_name=law['target_etf_name'])
            elif not law and detail and detail['outcome']=='SUCCESS':
                r=detail['receipt'];item=parse_detail(r['raw_path'],r['sha256'],code)
                result.update(official_name=item['name'],evidence_type='FRESH_FORMAL_NAME_WITH_PENDING_CUTOFF_CONFLICT_REVIEW',evidence_url=r['source_url'],evidence_hash=r['sha256'],
                    cutoff_conflict_reviewed=bool(item['contract_date'] and item['contract_date']>CUTOFF),cutoff_review_note='Current formal name cannot by itself resolve inherited cutoff conflict.')
            if resolved:
                result.update(cutoff_conflict_reviewed=True,cutoff_review_note='Inherited aliases reconciled by exact own-code report labels and/or an explicit own rename/transformation clause effective by cutoff; no fuzzy code/name join.')
            else:return finish(INSUFF,'CUTOFF_CONFLICT')
        if not rows and not metas:
            if reports and reports['outcome']=='SUCCESS' and not reports['rows'] and int(reports.get('reported_total') or 0)==0:return finish(NOINFO,'SUCCESSFUL_EMPTY_EXACT_REGISTRY_AND_ALL_YEAR_XBRL_REPORT_CATALOG')
            if reports and reports['outcome']!='SUCCESS':return finish(TECH,'REPORT_CATALOG_QUERY_EXHAUSTED_FINITE_RETRIES')
            return finish(INSUFF,'REPORT_BODY_NOT_AVAILABLE')
        legal,url,receipt=self.legal(code)
        if legal:
            if legal.get('application_error'):return finish(TECH,'BODY_RESPONSE_APPLICATION_ERROR')
            if not legal['primary_code']:return finish(INSUFF,'REPORT_BODY_NOT_AVAILABLE')
            if not legal['identity_valid']:return finish(INSUFF,'LEGAL_NAME_CONFLICT')
            if not legal['period_valid'] or legal['post_cutoff_history']:
                result['cutoff_conflict_reviewed']=True
                return finish(INSUFF,'CUTOFF_CONFLICT')
            facts=classify_legal(legal['name'],legal['fields'],legal['channel'])
            if facts['family']=='ACTIVE_NON_INDEX' and (legal['target_etf_code'] or legal['target_etf_name']):
                facts=dict(status=INSUFF,reason='TARGET_ETF_NOT_RESOLVED',identity='',family='',channel=legal['channel'])
            result.update(official_name=legal['name'],channel_status=legal['channel'],target_etf_code=legal['target_etf_code'],target_etf_name=legal['target_etf_name'],
                evidence_type='OWN_EXACT_CODE_2026_INTERIM_LEGAL_BODY',evidence_url=url,evidence_hash=legal['sha256'],evidence_period=CUTOFF,
                positive_proof=[dict(label='基金名称',value=legal['name'])]+legal['fields'])
            result.update(resolved_index_identity=facts['identity'],resolved_index_family=facts['family'])
            body_query=self.queries.get((code,'body'))
            if body_query:
                body_params=body_query['receipt'].get('query_params') or {}
                result.update(evidence_upload_info_id=str(body_params.get('uploadInfoId','')),evidence_report_id=str(body_params.get('uploadInfoId','')))
            elif code in self.inherited:
                result.update(evidence_upload_info_id=self.inherited[code].get('upload_info_id',''),evidence_report_id=self.inherited[code]['report_id'])
            if facts['status']==INSUFF and (legal['target_etf_code'] or legal['target_etf_name']):
                target=legal['target_etf_code']
                result['recursive_chain']=[dict(from_code=code,to_code=target,target_etf_name=legal['target_etf_name'],relationship='OWN_LABELLED_TARGET_FUND_IDENTITY_BLOCK',evidence_hash=legal['sha256'],
                    queryable_eid_primary_code=bool(re.fullmatch(r'[0-9]{6}',target or '')))]
                if re.fullmatch(r'[0-9]{6}',target or '') and target not in (*visited,code) and (target,'fund') in self.queries:
                    child=self.decision(target,(*visited,code))
                    result['recursive_chain'].append(dict(target_decision=child))
                    if child['final_eid_status']==TECH:return finish(TECH,'TARGET_ETF_QUERY_TECHNICAL_FAILURE')
                    if child['resolved_index_identity'] in ('SP500','NASDAQ100'):
                        status=SP if child['resolved_index_identity']=='SP500' else ND
                        if legal['channel'] not in ('PROVEN_OTC_ACCESSIBLE','PROVEN_DUAL_CHANNEL'):status=CHANNEL
                        result.update(resolved_index_identity=child['resolved_index_identity'],resolved_index_family=child['resolved_index_family'])
                        return finish(status,'OWN_DESIGNATED_TARGET_ETF_RECURSIVELY_CONFIRMED_FULL_TARGET_INDEX')
                    if child['final_eid_status']==NON and child['resolved_index_family'] not in ('ACTIVE_NON_INDEX',''):
                        result.update(resolved_index_identity=child['resolved_index_identity'],resolved_index_family=child['resolved_index_family'])
                        return finish(NON,'OWN_DESIGNATED_TARGET_ETF_RECURSIVELY_CONFIRMED_NON_TARGET_INDEX_OR_ASSET')
            return finish(facts['status'],facts['reason'])
        # Current registry asset types corroborate an exact-code 2026 interim
        # identity only when the interim name itself states the same asset type.
        if len(rows)==1 and metas and len(ids)==1:
            cat_asset=asset_identity(metas[0]['fundShortName'])
            expected='MONEY_MARKET' if rows[0]['fundType']=='货币型' else 'BOND' if rows[0]['fundType']=='债券型' else ''
            if expected and cat_asset==expected:
                r=fund['receipt'];result.update(resolved_index_identity=expected,resolved_index_family='MUTUALLY_EXCLUSIVE_ASSET_CLASS',evidence_type='FRESH_EXACT_EID_ASSET_TYPE_AND_2026_INTERIM_EXPLICIT_ASSET_NAME',evidence_url=r['source_url'],evidence_hash=r['sha256'],evidence_period=CUTOFF,positive_proof=[dict(label='fundType',value=rows[0]['fundType']),dict(label='2026_interim_fundShortName',value=metas[0]['fundShortName'])])
                return finish(NON,'POSITIVE_EID_ASSET_TYPE_CORROBORATED_BY_INTERIM_NAME')
        if detail and detail['outcome']=='SUCCESS':
            r=detail['receipt'];d=parse_detail(r['raw_path'],r['sha256'],code)
            if not d['primary_code']:return finish(INSUFF,'REPORT_BODY_NOT_AVAILABLE')
            if not d['identity_valid']:return finish(INSUFF,'LEGAL_NAME_CONFLICT')
            result['official_name']=d['name']
            if metas and cutoff_name_conflict(d['name'],metas[0]['fundShortName']):return finish(INSUFF,'CUTOFF_CONFLICT')
            if d['contract_date'] and d['contract_date']>CUTOFF:
                result['cutoff_conflict_reviewed']=True
                return finish(INSUFF,'CUTOFF_CONFLICT')
            if not d['contract_date']:return finish(INSUFF,'REPORT_BODY_NOT_AVAILABLE')
            if len(ids)>1:return finish(INSUFF,'LEGAL_NAME_CONFLICT')
            channel='PROVEN_OTC_ACCESSIBLE' if '开放式' in d['operation'] and '交易型' not in d['operation'] else 'CHANNEL_STILL_UNKNOWN'
            facts=classify_legal(d['name'],channel=channel)
            if facts['status']!=INSUFF:
                result.update(resolved_index_identity=facts['identity'],resolved_index_family=facts['family'],channel_status=channel,
                    evidence_type='FRESH_EXACT_CODE_EID_FORMAL_NAME_WITH_INTERIM_IDENTITY' if metas else 'FRESH_EXACT_CODE_EID_FORMAL_NAME_NO_VISIBLE_CUTOFF_CONFLICT',evidence_url=r['source_url'],evidence_hash=r['sha256'],evidence_period=CUTOFF if metas else '',
                    evidence_upload_info_id=metas[0]['uploadInfoId'] if metas else '',evidence_report_id=metas[0]['uploadInfoId'] if metas else '',positive_proof=[dict(label='基金名称',value=d['name']),dict(label='基金类别',value=d['category']),dict(label='基金合同生效日期',value=d['contract_date'])]+([dict(label='2026_interim_fundShortName',value=metas[0]['fundShortName'])] if metas else []))
                return finish(facts['status'],facts['reason'])
        if reports and reports.get('rows'):
            result['eid_identity_found']=True;result['eid_report_count']=max(result['eid_report_count'],int(reports.get('reported_total') or len(reports['rows'])))
        if detail and detail['outcome']=='TECHNICAL_FAILURE':return finish(TECH,'DETAIL_QUERY_EXHAUSTED_FINITE_RETRIES')
        for kind in ('reports','interim','view','body'):
            query=self.queries.get((code,kind))
            if query and query['outcome']=='TECHNICAL_FAILURE':return finish(TECH,kind.upper()+'_QUERY_EXHAUSTED_FINITE_RETRIES')
        return finish(INSUFF,'REPORT_BODY_NOT_AVAILABLE')

def controls(dataset):
    records=[];evidence=[]
    for c,expected in dataset.known39.items():
        a=dataset.decision(c)
        records.append(dict(control='KNOWN39',primary_code=c,expected_index=expected['index'],observed_index=a['resolved_index_identity'],
            final_eid_status=a['final_eid_status'],fresh_exact_query=(c,'fund') in dataset.queries,index_recalled=a['resolved_index_identity']==expected['index'],
            false_non_target=a['final_eid_status']==NON,false_target=False,evidence_hash=a['evidence_hash'],evidence_url=a['evidence_url']))
    negative_codes=set()
    for r in fixed_json('FUND-CANDIDATE264-20261016-cases.json')['rows']:
        if r['decision']!='NON_TARGET_PROVEN':continue
        c=r['primary_code'];negative_codes.add(c)
        legal=parse_report(r['raw']['path'],r['raw']['sha256'],c)
        assert legal['identity_valid'] and legal['period_valid']
        a=classify_legal(legal['name'],legal['fields'],legal['channel'])
        records.append(dict(control='KNOWN159',primary_code=c,expected_index='NON_TARGET',observed_index=a['identity'],final_eid_status=a['status'],
            fresh_exact_query=False,index_recalled=False,false_non_target=False,false_target=a['status'] in (SP,ND,CHANNEL),evidence_hash=r['raw']['sha256'],evidence_url=r['source_url']))
        evidence.append(dict(primary_code=c,raw=r['raw'],source_url=r['source_url'],role='KNOWN159_EXISTING_OWN_LEGAL_HTML_REGRESSION',retrieved_at='INHERITED_CAPTURE_REFERENCED_BY_FIXED_CANDIDATE_ARTIFACT',uploadInfoId=r['catalog_uploadInfoId'],fundId=r['catalog_fundId']))
    for r in fixed_json('FUND-TARGET-CLOSURE-20261016-legal-classifications.json')['rows']:
        if r['classification']!='NON_TARGET_PROVEN':continue
        c=r['primary_code'];assert c not in negative_codes;negative_codes.add(c)
        raw=Path(r['raw']['path']).read_bytes();assert digest(raw)==r['raw']['sha256']
        derivative=Path(r['text_pages']['path']).read_bytes();assert digest(derivative)==r['text_pages']['sha256']
        pages=json.loads(derivative)
        if isinstance(pages,dict):pages=pages['pages']
        pages=[p if isinstance(p,str) else p['text'] for p in pages]
        name=re.split(r'2026|二[〇零0]二六|二0\s*二六',pages[0],maxsplit=1)[0]
        assert c in norm(' '.join(pages)) or r.get('source_document_type') in ('PROSPECTUS','FUND_CONTRACT'), ('KNOWN159_CODE_NOT_IN_BOUND_REPORT',c)
        a=classify_legal(name)
        records.append(dict(control='KNOWN159',primary_code=c,expected_index='NON_TARGET',observed_index=a['identity'],final_eid_status=a['status'],fresh_exact_query=False,
            index_recalled=False,false_non_target=False,false_target=a['status'] in (SP,ND,CHANNEL),evidence_hash=r['raw']['sha256'],evidence_url=r['source_url']))
        receipt=r['capture_receipt'];evidence.append(dict(primary_code=c,raw=r['raw'],source_url=r['source_url'],role='KNOWN159_EXISTING_OWN_LEGAL_PDF_COVER_REGRESSION',
            retrieved_at=receipt.get('ended_at_utc',receipt.get('completed_at_utc',receipt.get('fetched_at_utc',''))),uploadInfoId='',report_id=parse_qs(urlsplit(r['source_url']).query).get('instanceid',[''])[0],fundId='',derivative=r['text_pages']))
    assert len(negative_codes)==159 and not negative_codes&set(dataset.bycode) and not negative_codes&set(dataset.known39)
    known=[r for r in records if r['control']=='KNOWN39']
    return records,evidence,dict(known39=dict(index_recall=sum(r['index_recalled'] for r in known),total=39,eid_target_confirmed=sum(r['index_recalled'] for r in known),
        eid_insufficient=sum(r['final_eid_status'] in (INSUFF,CHANNEL) and not r['index_recalled'] for r in known),eid_no_information=sum(r['final_eid_status']==NOINFO for r in known),
        technical_failure=sum(r['final_eid_status']==TECH for r in known),false_non_target=sum(r['false_non_target'] for r in known)),known159=dict(total=159,false_targets=sum(r['false_target'] for r in records)))

def request_audit():
    events=jsonlines(EVIDENCE/'requests.jsonl')
    starts=[r for r in events if r['event']=='REQUEST_STARTED'];ends=[r for r in events if r['event']=='REQUEST_COMPLETED']
    assert len(starts)==len(ends)==len({r['attempt_id'] for r in starts})
    assert {r['attempt_id'] for r in starts}=={r['attempt_id'] for r in ends}
    ss=[];es=[]
    for i,r in enumerate(ends):
        assert r['attempt_id']==starts[i]['attempt_id']
        assert urlsplit(r['source_url']).hostname=='eid.csrc.gov.cn'
        assert r['authentication']==r['cookies']=='NONE' and not r['environment_proxy'] and not r['automatic_redirects']
        if r.get('raw_path'):
            raw=Path(r['raw_path']).read_bytes();assert digest(raw)==r['sha256'] and len(raw)==r['bytes']
        if r['query_kind'] in ('fund','interim','reports'):
            params={p['name']:p['value'] for p in r['query_params']};assert params['fundCode']==r['primary_code'] and params['iDisplayLength']==20
        if i:
            ss.append((datetime.fromisoformat(r['request_started_at'])-datetime.fromisoformat(ends[i-1]['request_started_at'])).total_seconds())
            es.append((datetime.fromisoformat(r['request_started_at'])-datetime.fromisoformat(ends[i-1]['request_finished_at'])).total_seconds())
    assert not es or min(es)>=5.1
    invalid={r['attempt_id'] for r in events if r['event']=='APPLICATION_RESPONSE_INVALID'}
    invalid.update(r['attempt_id'] for r in ends if r.get('source_stop'))
    for q in jsonlines(EVIDENCE/'queries.jsonl'):
        if q['outcome']=='TECHNICAL_FAILURE':invalid.update(q['attempt_ids'])
        elif q['outcome'] in ('SUCCESS','REDIRECT_OBSERVED'):invalid.update(q['attempt_ids'][:-1])
    success=sum(r['complete'] and r['HTTP_status'] in (200,302) and r['attempt_id'] not in invalid for r in ends)
    return events,ends,dict(total=len(ends),success=success,failures=len(ends)-success,http_success=sum(r['complete'] and r['HTTP_status'] in (200,302) for r in ends),application_invalid_attempts=len(invalid),
        retries=sum(r['retry_count']>0 for r in ends),min_start_to_start_seconds=min(ss) if ss else None,min_end_to_start_seconds=min(es) if es else None,
        first_request_started_at=starts[0]['request_started_at'] if starts else None,last_request_finished_at=ends[-1]['request_finished_at'] if ends else None,
        per_query_kind=dict(collections.Counter(r['query_kind'] for r in ends)),concurrent_requests=0,auth_requests=0,cookie_requests=0,environment_proxy_requests=0)

def evidence_rows(dataset,answers,request_ends,control_evidence):
    out=[];seen=set();verified={};hashes={}
    def add(code,role,url,path,sha,**kw):
        assert urlsplit(url).hostname=='eid.csrc.gov.cn'
        if path not in verified:
            raw=Path(path).read_bytes();assert digest(raw)==sha;verified[path]=len(raw);hashes[path]=sha
        assert hashes[path]==sha
        key=(code,role,path,kw.get('uploadInfoId',''))
        if key in seen:return
        seen.add(key)
        out.append(dict(primary_code=code,evidence_role=role,source_url=url,endpoint=url.split('?')[0],query_params=kw.get('query_params',{}),
            retrieved_at=kw.get('retrieved_at',''),HTTP_status=kw.get('HTTP_status',200),raw_path=path,sha256=sha,bytes=verified[path],
            report_period=kw.get('report_period',''),effective_date=kw.get('effective_date',''),fundId=kw.get('fundId',''),uploadInfoId=kw.get('uploadInfoId',''),
            report_or_receipt_id=kw.get('receipt_id',''),row_locator=kw.get('row_locator',''),origin=kw.get('origin','INHERITED_EID_CAPTURE'),notes=kw.get('notes','')))
    for r in request_ends:
        if not r.get('raw_path'):continue
        params=r.get('query_params') or {};pd=params if isinstance(params,dict) else {}
        effective=''
        if r['query_kind']=='detail' and r['HTTP_status']==200:
            effective=parse_detail(r['raw_path'],r['sha256'],r['primary_code'])['contract_date']
        add(r['primary_code'],'FRESH_'+r['query_kind'].upper(),r['source_url'],r['raw_path'],r['sha256'],
            query_params=params,retrieved_at=r['request_finished_at'],HTTP_status=r['HTTP_status'],report_period=pd.get('report_period',''),effective_date=effective,
            fundId=pd.get('fundId',''),uploadInfoId=pd.get('uploadInfoId',''),receipt_id=r['attempt_id'],origin='FRESH_DIRECT_EID_QUERY')
    needed=set(dataset.bycode)|set(dataset.known39)|{r['primary_code'] for r in request_ends}
    for c in sorted(needed):
        for meta in dataset.metadata.get(c,[]):
            receipt=dataset.old_catalog.get(meta.get('receipt_id',''))
            if not receipt:continue  # additional exact catalogs are already fresh evidence above
            path=receipt['raw_response_path'];sha=receipt['raw_response_sha256']
            if path not in verified:
                raw=Path(path).read_bytes();assert digest(raw)==sha;verified[path]=len(raw);hashes[path]=sha
            row=json.loads(Path(path).read_bytes())['aaData'][int(meta['page_row_ordinal_0'])]
            assert str(row['fundCode'])==c and str(row['fundId'])==str(meta['fundId']) and str(row['uploadInfoId'])==str(meta['uploadInfoId']) and row['fundShortName']==meta['fundShortName']
            params=json.loads(parse_qs(urlsplit(receipt['query_url']).query)['aoData'][0])
            add(c,'CUTOFF_RELEVANT_2026_INTERIM_REPORT_CATALOG',receipt['query_url'],path,sha,query_params=params,retrieved_at=receipt['completed_at'],
                report_period=CUTOFF,fundId=str(meta['fundId']),uploadInfoId=str(meta['uploadInfoId']),receipt_id=receipt['receipt_id'],row_locator='/aaData/'+meta['page_row_ordinal_0'],
                notes='2026 interim catalog metadata; publication-time short name is corroboration, not a fundId legal-equivalence edge or complete historical timeline.')
    for c in sorted(needed):
        a=next((r for r in answers if r['primary_code']==c),None)
        if c not in dataset.known39 and (not a or 'LEGAL_BODY' not in a['evidence_type']):continue
        old=dataset.inherited.get(c)
        if old and not dataset.queries.get((c,'body')):
            raw=old['raw'];receipt=dataset.receipts.get(raw['sha256'],{})
            add(c,'INHERITED_OWN_EXACT_CODE_2026_INTERIM_LEGAL_BODY',old['source_url'],raw['path'],raw['sha256'],report_period=CUTOFF,
                retrieved_at=receipt.get('completed_at_utc',receipt.get('ended_at_utc','INHERITED_TIMESTAMP_IN_FIXED_SOURCE_ARTIFACT')),receipt_id=receipt.get('id',''),fundId=old.get('fund_id',''),uploadInfoId=old.get('upload_info_id',''))
    for r in control_evidence:
        raw=r['raw'];receipt=dataset.receipts.get(raw['sha256'],{});retrieved=r['retrieved_at']
        if retrieved.startswith('INHERITED_'):retrieved=receipt.get('completed_at_utc',receipt.get('ended_at_utc',retrieved))
        add(r['primary_code'],r['role'],r['source_url'],raw['path'],raw['sha256'],retrieved_at=retrieved,report_period=CUTOFF,
            fundId=r['fundId'],uploadInfoId=r['uploadInfoId'],receipt_id=r.get('report_id',receipt.get('id','')),notes=packed({'derivative_binding':r.get('derivative'),'identity_binding':'FIXED_ACCEPTED_EXACT_CODE_CONTROL_LEGAL_CLASSIFICATION_NOT_FUZZY_NAME_JOIN'}))
    return out,dict(unique_raw_files=len(verified),unique_raw_bytes=sum(verified.values()),evidence_rows=len(out),hash_validation='PASS')

def write_csv(path,rows,fields):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader()
        for row in rows:
            w.writerow({k:packed(v) if isinstance(v,(list,dict)) else 'TRUE' if v is True else 'FALSE' if v is False else v for k,v in row.items() if k in fields})

def build_outputs(allow_incomplete=False):
    assert not (EVIDENCE/'requester.lock').exists(),'NETWORK_WORKER_STILL_RUNNING'
    assert subprocess.check_output(['git','rev-parse','origin/main'],cwd=ROOT,text=True).strip()==MAIN
    d=Dataset();fresh=sum((c,'fund') in d.queries for c in d.bycode)
    checked={r['primary_code'] for r in jsonlines(EVIDENCE/'decisions-checkpoints.jsonl')}
    if not allow_incomplete:assert fresh==1715 and set(d.bycode)<=checked,'ALL_CODES_AND_NECESSARY_FOLLOWUP_MUST_FINISH_BEFORE_FINAL_OUTPUT'
    answers=[d.decision(r['primary_code']) for r in d.rows]
    assert len(answers)==len({r['primary_code'] for r in answers})==1715
    assert {r['primary_code'] for r in answers}==set(d.bycode)
    for r in answers:
        assert r['final_eid_status'] in STATES
        if r['final_eid_status']==NON:assert r['positive_proof'] and r['evidence_hash'] and r['evidence_type']
    control_rows,control_evidence,stats=controls(d)
    assert stats['known39']['false_non_target']==stats['known159']['false_targets']==0
    events,ends,requests=request_audit()
    evidences,raw_stats=evidence_rows(d,answers,ends,control_evidence)
    counts={s:sum(r['final_eid_status']==s for r in answers) for s in STATES};assert sum(counts.values())==1715
    manager=[r for r in answers if r['manager_site_required']]
    complete=fresh==1715 and set(d.bycode)<=checked and counts[TECH]==0 and stats['known39']['technical_failure']==0
    summary=dict(schema_version='FUND_EID_FINAL_PASS_V1',result='FUND_EID_FINAL_PASS_CANDIDATE_REVIEW_REQUIRED' if complete else 'FUND_EID_FINAL_PASS_INCOMPLETE',eid_pass_completion_eligible=complete,
        source_main_sha=MAIN,reconciliation_sha=PARENT,eid_domain='eid.csrc.gov.cn',fixed_cutoff=CUTOFF,input_rows=1715,input_unique_codes=1715,input_sha256=INPUT_HASH,
        fresh_business_exact_codes=fresh,eid_identity_found=sum(r['eid_identity_found'] for r in answers),eid_no_identity=sum(not r['eid_identity_found'] for r in answers),
        result_counts=counts,eid_closed_total=sum(counts[s] for s in (SP,ND,NON)),manager_site_required=len(manager),
        manager_site_reason_counts={s:counts[s] for s in UNRESOLVED},insufficient_reason_counts=dict(collections.Counter(r['decision_reason'] for r in manager)),
        requests=requests,controls=stats,conservation=dict(final_rows=1715,unique_codes=1715,duplicates=0,missing=0,extra=0),raw_evidence=raw_stats,
        cutoff_policy='2026-06-30; inherited and newly observed conflicts retained; current exact EID formal name direct exclusion follows user section11 with own-code identity, contract effective by cutoff, and available interim corroboration; an interim catalog is not mandatory; no full lifetime history completeness claim',
        report_count_semantics='Retained cutoff-relevant report associations, or returned all-year catalog total where queried; not a full-history download count',
        independent_accuracy_review='NOT_YET_PERFORMED',branch='fund-eid-final-pass-20261016',push='NOT_PERFORMED',merge='NOT_PERFORMED',
        blockers=[] if complete else ['INCOMPLETE_DIRECT_QUERY_OR_FOLLOWUP_OR_TECHNICAL_FAILURE'],
        next_action='RETURN_TO_OWNER_FOR_MANAGER_SITE_FINAL_CLOSURE' if manager else 'RETURN_TO_OWNER_FOR_FUND_UNIVERSE_FREEZE')
    fields=list(answers[0]);write_csv(DOCS/(PREFIX+'-results.csv'),answers,fields)
    for suffix,states in (('targets',(SP,ND)),('non-targets',(NON,)),('insufficient',(INSUFF,)),('no-information',(NOINFO,)),('target-index-channel-unresolved',(CHANNEL,)),('technical-failures',(TECH,)),('manager-site-required',UNRESOLVED)):
        write_csv(DOCS/(PREFIX+'-'+suffix+'.csv'),[r for r in answers if r['final_eid_status'] in states],fields)
    write_csv(DOCS/(PREFIX+'-controls.csv'),control_rows,list(control_rows[0]))
    write_csv(DOCS/(PREFIX+'-evidence.csv'),evidences,list(evidences[0]))
    (DOCS/(PREFIX+'-request-manifest.jsonl')).write_text(''.join(packed(r)+'\n' for r in events),encoding='utf-8')
    (DOCS/(PREFIX+'-control-events.jsonl')).write_text(''.join(packed(r)+'\n' for r in jsonlines(EVIDENCE/'control-events.jsonl')),encoding='utf-8')
    (DOCS/(PREFIX+'.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    report=['# FUND FINAL IDENTIFICATION — DIRECT CSRC EID PASS','',f"RESULT = {summary['result']}",'',
        f'输入：固定 reconciliation 的 1,715 个唯一 primary_code；已直接查询 {fresh} 个。截止日：2026-06-30。基金外部来源仅 eid.csrc.gov.cn。','',
        '| 状态 | 数量 |','| --- | ---: |']+[f'| {s} | {n} |' for s,n in counts.items()]+['',
        f"EID 闭合 {summary['eid_closed_total']} 只；官网补证集合 {len(manager)} 只。七状态守恒 1,715，重复、遗漏、额外代码均为零。",'',
        f"Known39 指数识别 {stats['known39']['index_recall']}/39，误排 {stats['known39']['false_non_target']}；Known159 误保留为目标 {stats['known159']['false_targets']}。",'',
        '## 证据与判定','',
        '每个输入均从 primary_code 精确查询基金目录。基金详情页自身代码准确、合同生效不晚于截止日且无可见截止日冲突时，正式名称按用户第11条可直接证明互斥身份；已有中期目录用于身份佐证，但没有中期目录不是拒绝正式名称证据的额外门槛。仅简称、普通主题、平台股票类别或缺少指数词不能证明主动。FOF须有明确主动身份或自身基金选择、动态配置等正面策略；目标风险/目标日期名称单独不作主动排除证据。',
        '已有截止日/名称冲突继续保留；新增可见类别、结构、指数或生效日冲突同样保留。当前详情页未标为历史快照，个别基金完整历史更名时间线未重建；当前名称不会用于覆盖已知截止日冲突。',
        '需要正文时读取与精确主代码关联的2026年中期报告，仅使用自身简介、投资目标和投资策略；目标ETF块与自身字段分开。业绩比较基准与普通持仓不建立跟踪关系。指定目标ETF的递归仅沿EID自身证据和精确代码继续。',
        'EID_NO_INFORMATION必须有成功空基金目录与成功空全年度XBRL报告目录；缺页、超时、HTTP错误和解析失败不会成为无信息或负面证据。报告正文不存在与传输技术失败分别记录。','',
        '## 请求与原始保存','',
        f"请求 {requests['total']} 次；有效响应 {requests['success']}，失败尝试 {requests['failures']}，重试 {requests['retries']}。其中完整HTTP 200/302响应 {requests['http_success']} 次，应用层无效尝试 {requests['application_invalid_attempts']} 次。最短起始间隔 {requests['min_start_to_start_seconds']} 秒；最短结束到下次起始 {requests['min_end_to_start_seconds']} 秒。单一请求器、匿名、无代理、无自动重定向。",'',
        f"原始证据根目录：`{EVIDENCE}`。证据CSV保留URL、参数、时间、状态、精确代码、fundId、uploadInfoId、报告期、定位及原始文件SHA256；原始文件未改写。",'',
        '早期采集日志script_sha256字段为请求时磁盘脚本哈希；运行中增加过一个未执行的资源缺失分支。执行版本的追加绑定保存在control-events，不重写旧日志；后续进程在导入时固定脚本哈希并记录PID。响应字节及其SHA256未受影响。','',
        '补查期间发现一次旧进程已退出而锁文件残留；确认旧PID不存在、请求开始与完成记录完整配对且无在途请求后，保留旧锁与恢复事件，按已有成功查询检查点恢复。未将进程中断解释为基金无信息或负面证据。','',
        '## 独立审查与后续','',
        '前三轮独立审查发现保守漏判：局部跟踪/被动表述误阻断整体主动证据、自身主动选择及宏观配置决策表达遗漏、明确其他指数遗漏、将中期目录设为正式名称证据的额外门槛。三份完整FAIL回执原样保留；所有affected代码自动加入逐码回归，另验证普通主题、工具模型、否定/可选/子基金语句、真实被动策略和截止日冲突不会被强排。基于相同原始响应离线重算，未增加EID请求。最终状态以精确修复候选的复审回执为准。','',
        '独立accuracy review待对精确候选完成。未push、未merge，未访问管理人官网。',
        summary['next_action'],'']
    (DOCS/(PREFIX+'.md')).write_text('\n'.join(report),encoding='utf-8')
    return summary

def safeguards():
    for text in ('标普500指数证券投资基金','S&P 500 INDEX','纳斯达克100指数证券投资基金','NASDAQ-100 ETF'):
        assert classify_legal(text,channel='PROVEN_OTC_ACCESSIBLE')['status'] in (SP,ND),text
    for text in ('标普500等权重指数','S&P500 ESG INDEX','S&P500 Growth INDEX','S&P500 Low Volatility INDEX','标普中国指数','S&P MidCap 400 INDEX','S&P SmallCap 600 INDEX','NASDAQ COMPOSITE INDEX','纳斯达克生物科技指数','NASDAQ NEXT GENERATION 100 INDEX','NASDAQ Equal Weighted INDEX','纳斯达克100科技指数','中证1000指数','沪深300ETF联接','恒生科技指数','日经225指数','TOPIX INDEX'):
        assert classify_legal(text)['status']==NON,text
    for text in ('科技','成长','美国科技','全球精选','某股票型证券投资基金','某混合型基金中基金(FOF)'):
        assert classify_legal(text)['status']==INSUFF,text
    assert classify_legal('某基金',[dict(label='业绩比较基准',value='S&P500指数')])['status']==INSUFF
    assert classify_legal('某基金',[dict(label='投资目标',value='本基金紧密跟踪标普500指数。')],channel='PROVEN_OTC_ACCESSIBLE')['status']==SP
    assert classify_legal('某ETF联接',[dict(label='投资目标',value='投资于目标ETF。')])['status']==INSUFF
    assert classify_legal('某成长股票型证券投资基金',[dict(label='投资目标',value='本基金被动跟踪目标指数。')])['status']!=NON
    return {'boundary_and_positive_evidence_safeguards':'PASS'}

if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--check',action='store_true');cli.add_argument('--preview',action='store_true');cli.add_argument('--write',action='store_true');cli.add_argument('--allow-incomplete',action='store_true');args=cli.parse_args()
    print(packed(safeguards()))
    if args.preview:
        d=Dataset();answers=[d.decision(c) for c in d.bycode]
        print(packed(dict(counts=dict(collections.Counter(r['final_eid_status'] for r in answers)),reasons=dict(collections.Counter(r['decision_reason'] for r in answers)),fresh_exact_codes=sum((c,'fund') in d.queries for c in d.bycode))))
    if args.write:print(packed(build_outputs(args.allow_incomplete)))
