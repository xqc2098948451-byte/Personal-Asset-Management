"""Seal final16 review inputs and report; no network or runtime operations."""
import hashlib
import json
from pathlib import Path

D=Path(__file__).resolve().parent
P='SOURCE02-FINAL16-FIELD-CLOSURE-20261018'
REG='SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018'
ROLE='SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv'
STATEMENT='本轮没有重新评估整个SOURCE02，也没有重新研究基金业务。只处理695/711之后剩余的16个字段单元。正式数据源采用Owner批准的field-scoped规则：官方来源当前能自动取得目标字段、exact scope和语义可验证即可FORMAL_V1；不要求固定频率、长期稳定性或explicit licence证明。'


def load(n):return json.loads((D/n).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(n,v):(D/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def files():
    return sorted(set([p for p in D.glob(P+'*') if p.is_file()]+[
        D/(REG+'.json'),D/(REG+'.csv'),D/ROLE,D/'.gitattributes']+[
        p for p in (D/'evidence'/P).rglob('*') if p.is_file()]))


def main():
    verification=load(P+'-verification.json');assert verification['result']=='PASS'
    excluded={P+'.md',P+'.json',P+'-plan.md',P+'-sha256.json',P+'-review-inputs.json'}
    core=[p for p in files() if p.name not in excluded and '-independent-review' not in p.name]
    write(P+'-review-inputs.json',dict(base_commit='c13ccd3089ca6f7f126cbddc62466f69c47489ed',
        review_scope='Only final16 delta, actual automated source fields, baseline313 entries/695 cells preservation; no whole SOURCE02 re-review',
        artifacts=[dict(path=p.relative_to(D).as_posix(),sha256=sha(p)) for p in core]))
    h=sha(D/(P+'-review-inputs.json'));summary=load(P+'.json')
    rp=D/(P+'-independent-review.json')
    if rp.exists():
        r=load(rp.name);assert r['reviewed_manifest_sha256']==h,'STALE_SOURCE_REVIEW'
        assert r['result']=='PASS' and r['material_findings']==0 and r['independent_reviewer'] is True
        summary['SOURCE_REVIEW']='PASS'
    else:summary['SOURCE_REVIEW']='PENDING'
    summary['WU014']['TARGETED_TESTS']='ASSESSMENT_VERIFIER_PASS; WU014_RUNTIME_NOT_RUN'
    summary['REVIEW_INPUT_MANIFEST_SHA256']=h
    summary['BASELINE_COMMIT']='c13ccd3089ca6f7f126cbddc62466f69c47489ed'
    summary['BASELINE_313_FORMAL_ENTRIES_UNCHANGED']=True
    summary['BASELINE_695_FIELD_CELLS_UNCHANGED']=True
    summary['SHA256']=P+'-sha256.json'
    summary['ARTIFACTS']=sorted({p.relative_to(D).as_posix() for p in files()}|{P+'.md',P+'-sha256.json'})
    write(P+'.json',summary)
    report=['# SOURCE02 Final 16 Field Cell Closure — 2026-10-18','',
        '`RESULT = '+summary['RESULT']+'`。属于原正式WU-014，不新建WU。','',
        '本轮16格中正式化11格：广发10/10，国泰1/1，华泰柏瑞0/3，宝盈0/2。程序实算324个FORMAL_V1条目、9/9字段组、706/711字段单元、74/79份额完整。其余5格仍无可用自动官方PDF正文，SOURCE02为NOT_PASS；WU014 runtime不启动。','',
        '## 本轮新增的实际字段','',
        '普通HTTP对000055、006480两个已有exact API返回405后，五个exact API均通过无登录正常浏览器取得JSON；另外三个API没有新增普通HTTP请求。data[0].FUNDCODE分别为000055、006479、006480、021778、270042，FUNDSTATUS均为“暂停申购”，BUYOPEN均N。人民币三代码优先检查已有registry产品locator，再使用同一个已接受公开queryFundByGFFundcode recipe的exact-code参数；未新增host/service/method/op或搜索其他基金。','',
        '各自的状态来源只覆盖实际代码；按既有normalized合同将全面暂停对应限额登记为NOT_APPLICABLE_WHILE_FULLY_SUSPENDED，金额保持空值，没有制造0。API没有暂停生效日，business_effective_date明确unknown；冻结生效日另栏保留。NAVDATE不作状态日；memtime仅作来源缓存时间，未声明时区，不当retrieved_at或生效日。人民币F份额使用FUNDCODE/FUNDNAME exact绑定，不把INTERNALTYPE=D当新share-class裁决。','',
        '国泰通过Owner指定大小写产品URL自动打开017030，点击销售机构后，exact017030标题下直销机构表实际显示“国泰基金管理有限公司电子交易平台”和“国泰基金管理有限公司直销柜台”。原Owner证据和decision authority原样保留，新自动字段仅追加独立来源provenance。空栏目或其他份额页面不作替代。','',
        '浏览器未暴露HTTP响应原字节、DNS/TLS或子请求数；body_sha256保持null，captured_source_sha256明确绑定实际自动AX文本，不冒充HTTP wire-body hash。该rendered DOM表示沿用Owner批准的正常公开动态recipe及body/rendered-artifact hash合同。HTTP响应有原字节时单独保留body_sha256。','',
        '## 仅剩的精确字段缺口','',
        '| share_code | field_group | official URL | technical result | exact missing reason |',
        '| --- | --- | --- | --- | --- |']
    for b in summary['SOURCE_BLOCKERS']:
        report.append('| '+' | '.join(b[k] for k in ('share_code','field_group','official_url','technical_result','exact_missing_reason'))+' |')
    report += ['',
        '华泰柏瑞5CNY和宝盈10CNY inclusive的已冻结业务语义、日期、account/day/DCA及PARTIAL scope原样保留。本轮没有重做10/5冲突或限额业务研究。失败原因是当前自动方法未取得可解析正文，不是scope部分未知。Owner已提供PDF不能替代本轮缺失的自动下载证明。未请求其他公告、其他基金或90个host。','',
        '## 复算、留存与边界','',
        'verify.py独立校验11格真实自动字段及来源hash，重建711格矩阵和79份额完整数；与c13ccd3逐项比较，既有313正式entry对象及695已覆盖role cell均未改变，冻结CSV字节完全一致。canonical registry和role map仅更新该11格；上一评估包保留为c13ccd3历史版本，其旧SHA清单按该commit解引用，本轮清单覆盖更新后的canonical文件。','',
        '本轮6次普通HTTP单次尝试、9次浏览器顶层导航、2次标准web.open工具尝试。后者均报告指定URL不可访问，网络请求数与HTTP状态未暴露；宝盈工具报告URL为HTTPS，未据此再尝试协议变体。浏览器及web失败没有伪造body hash或成功时间。不进行重复周期、频率、generic terms验证。','',
        'Native continuity仍为bootstrap revision0/LOCAL_UNSYNCED_STATE；未伪造Instruction/Result或改写.gpt-codex，沿用本次Owner明确授权和原WU合同。origin/main保持指定f8755c497314995171a86ea1c009ebcef819b83c。','',
        '新独立source review只审本轮delta与baseline不变性。其PASS确认评估准确及新增11格可准入，不等于全部16格完成或SOURCE02 gate PASS。未进入runtime，snapshot/atomic publish/history/partial replacement测试、code review与full backend均NOT_RUN；没有继承旧backend结果。','',
        '23 parents /79 shares /29 available /48 temporary /2 ineligible /0 unresolved保持；NAV Owner scope为29 available、23 CNY required、6 USD not required、0 gaps，SOURCE01未修改。WU016/WU020/scheduler/cleanup/push/merge均未执行。','',
        '## 完整返回值','', '```json',json.dumps(summary,ensure_ascii=False,indent=2),'```','',STATEMENT,'']
    (D/(P+'.md')).write_text('\n'.join(report),encoding='utf-8',newline='\n')
    all_files=[p for p in files() if p.name!=P+'-sha256.json']
    write(P+'-sha256.json',dict(algorithm='SHA256',artifacts=[dict(path=p.relative_to(D).as_posix(),sha256=sha(p)) for p in all_files]))
    print(json.dumps(dict(review_manifest_sha256=h,source_review=summary['SOURCE_REVIEW'],sealed_artifacts=len(all_files))))


if __name__=='__main__':main()
