"""Seal stable review inputs and render the final assessment; no network or runtime."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

D=Path(__file__).resolve().parent
P='SOURCE02-FORMAL-FIELD-ADMISSION-20261018'
POL='SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018'
REG='SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018'
STATEMENT='Owner将正式数据源准入改为field-scoped：官方来源只要当前能够通过正常、无安全绕过的自动方式取得目标字段，且字段语义、exact scope和provenance可验证，就列为FORMAL_V1 source。当前不要求证明固定刷新频率、长期稳定性或explicit licence；只有明确当前禁止、技术不可抓取、字段缺失或语义无法验证才阻断。该规则不改变已冻结的79条基金业务事实。'


def load(name):
    return json.loads((D/name).read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name,value):
    (D/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def core_files():
    excluded={P+'.md',P+'.json',P+'-sha256.json',P+'-review-inputs.json',P+'-plan.md'}
    paths=[p for p in D.glob(P+'*') if p.is_file() and p.name not in excluded and 'accuracy-review' not in p.name]
    paths += [p for p in D.glob(REG+'*') if p.is_file()]
    paths += [D/(POL+'.md'),D/(POL+'.json'),D/'SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv',D/'.gitattributes']
    paths += [p for p in (D/'evidence'/P).rglob('*') if p.is_file()]
    return sorted(set(paths))


def main():
    assessment=load(P+'.json'); policy=load(POL+'.json'); verification=load(P+'-verification.json')
    assert verification['result']=='PASS'
    files=core_files()
    core=dict(base_commit='fa92fb86ef4f20972637ca8159ab108776232fb0',
        expected_origin_main='f8755c497314995171a86ea1c009ebcef819b83c',
        stable_review_scope='Owner policy, field registry, observations/raw/recipe provenance, exact coverage, current requests, offline tooling; WU014 runtime excluded by missing field coverage',
        artifacts=[dict(path=p.relative_to(D).as_posix(),sha256=sha(p)) for p in files])
    write(P+'-review-inputs.json',core)
    core_hash=sha(D/(P+'-review-inputs.json'))
    review_path=D/(P+'-accuracy-review.json')
    if review_path.exists():
        review=load(review_path.name)
        assert review['reviewed_manifest_sha256']==core_hash,'STALE_REVIEW_INPUTS'
        assert review['result']=='PASS' and review['material_findings']==0 and review['independent_reviewer'] is True
        assessment['SOURCE_REVIEW']='PASS'
    else:
        assessment['SOURCE_REVIEW']='PENDING'
    assessment['OWNER_SOURCE_POLICY']={k:v for k,v in policy.items() if k.isupper()}
    assessment['OWNER_SOURCE_POLICY'].update(CURRENT_AUTOMATED_FETCH_REQUIRED='YES', SEMANTIC_VALIDATION_REQUIRED='YES',
        FIXED_FREQUENCY_PROOF_REQUIRED='NO', LONG_TERM_STABILITY_PROOF_REQUIRED='NO')
    assessment['TARGETED_TESTS']='ASSESSMENT_VERIFIER_PASS; WU014_RUNTIME_NOT_RUN'
    assessment['ASSESSMENT_REVIEW_INPUT_MANIFEST_SHA256']=core_hash
    assessment['FIELD_REGISTRY_SHA256']=sha(D/(REG+'.json'))
    assessment['SOURCE01_MODIFIED']='NO'
    assessment['COMMIT']='RETURNED_AS_FINAL_GIT_HEAD; NO_SELF_REFERENTIAL_COMMIT_HASH_IN_PAYLOAD'
    assessment['SHA256']=P+'-sha256.json'
    outputs=[p for p in D.glob(P+'*') if p.is_file()]+[p for p in D.glob(REG+'*') if p.is_file()]+[D/(POL+'.md'),D/(POL+'.json'),D/'SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv']
    assessment['ARTIFACTS']=sorted({p.name for p in outputs}|{P+'.md',P+'-sha256.json'})
    write(P+'.json',assessment)
    with (D/(P+'-blockers.csv')).open(encoding='utf-8',newline='') as stream:
        blockers=list(csv.DictReader(stream))
    groups=defaultdict(list)
    for r in blockers:
        groups[(r['parent_code'],r['field_group'])].append(r['share_code'])
    report=['# SOURCE02 字段级正式来源准入 — 2026-10-18','',
        '`RESULT = '+assessment['RESULT']+'`。属于现有 WU-014；本轮不新建正式 WU。','',
        '9/9 必需字段组各至少有一条正式官方路径，但精确份额覆盖为 '+assessment['FORMAL_SOURCE_EXACT_SHARE_COVERAGE']+
        '，仍缺 '+str(assessment['MISSING_EXACT_FIELD_CELLS'])+' 个 exact-share × field 单元，因此 SOURCE02 仍为 NOT_PASS。独立审查 PASS 表示本次评估准确，不表示来源覆盖或 runtime 门禁已通过。','',
        '## Owner policy / governance alignment','',
        'Owner 决策见 '+POL+'.md / .json。BCR-003、MD-09、IPCR-010 的当前有界用途、可替换 adapter 和 fail-safe 合同可按本次规则解释，使用最小解释附录；冻结 Product/Architecture/Implementation 正文、manifest 与 .gpt-codex 未更改。旧条款/能力评估保留历史，不覆写。','',
        '准入单位为 source + field + exact scope + recipe。一般条款不确定性与 FORMAL_V1 可以并存；只有明确适用于当前用途的禁止才 fail closed。没有把 Owner 截图、普通目录访问或空动态容器当作正式字段证据。','',
        '## 剩余自动官方字段缺口','',
        '| Parent | Field | Exact shares |','| --- | --- | --- |']
    report += ['| '+parent+' | '+field+' | '+', '.join(codes)+' |' for (parent,field),codes in sorted(groups.items())]
    report += ['',
        '广发管理人官网原招募说明书路径HTTP405、浏览器未取得正文；已接受的manager-authored EID招募说明书提供个人网上直销明示条款及A/C人民币、A/C美元现汇、F人民币五形态规则，结合R5 exact code/class/currency join，仅用于结构资格，不证明当前状态或金额。国泰017030正常公开产品页销售栏目本次未取得直销机构字段；017028、160213已自动取得并仅按各自exact scope登记。华泰柏瑞、宝盈所缺为当前限额公告自动路径：前者HTTP/正常浏览器无响应，后者HTTP403且浏览器PDF未取得正文。目录版本检查、纯身份/币种/个人定义或公共UI映射只保留辅助角色，不独立提供当前状态、直销资格或金额。实际剩余单元以上表及blockers.csv为准；原业务事实和Owner材料均未重分类。','',
        '## 证据与请求边界','',
        '从前次90个host、28个current-role候选及 accepted freeze/evidence refs 程序提取source paths。近期成功自动原始证据按URL/代码/字段/日期/hash复用；EID用于已支持的具体字段，没有因HTTPS失败否定已有HTTP披露路径，也未重请求全部79份额。','',
        '本轮5次HTTP单次尝试、7次浏览器顶层导航；浏览器子请求总数未知。HTTP与浏览器是必要的正常方法验证，不含多周期或频率试验。DNS/peer/TLS/HTTP/MIME在工具可提供时记录；浏览器未暴露的网络字段保持unknown。华泰柏瑞失败导航的精确时间未独立保存，记录已知时间区间，不伪造精确retrieved_at。','',
        '少数旧AX文本因Git checkout换行由LF转CRLF，验证明确记录原始规范文本hash、本地文件hash与仅限AX文本的CRLF→LF转换；HTTP body不做该转换。文本提取输出只使用已接受且body/text双hash配对的结果，或直接解析原PDF；不读取未经验证的伴随文本。旧Word97官方文档的自动main-document提取recipe继承 FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-doc-extract.py，仅读CFB/FIB/PlcPcd、不执行宏。','',
        '万家状态recipe保留精确产品页、公开fundState请求代码绑定、直接机构DOM、有效限额公告的完整组合；空响应fundcode不作为唯一身份依据，颜色/minmoney/NAV日期均不作申购限额或状态日期。','',
        '嘉实以物理PDF第7/42/43/81页的独立短条款验证个人定义、CNY网上/柜台直销、USD柜台及A/C/I形态，仅提供结构资格；最低申购额不作当前限额。摩根以7月27日起10CNY/1USD持续大额限制正文、exact direct资格与当前完整目录版本检查组合提供LIMITED_OPEN规则；旧300CNY/30USD不作当前cap。冻结CURRENTLY_AVAILABLE判定原样继承。目录所述pinned年度holiday已另查没有保留底层PDF/receipt，本轮不新增holiday日期有效性或某日实际可下单断言。广发统一页新增一次正常浏览器访问取得五个code行，但只有购买/定投链接，未取得可验证状态标签，保留状态及其派生限额缺口。','',
        '## 机械验证与停止边界','',
        '验证命令：`python docs/work-units/'+P+'-verify.py`。完整结果见 verification.json。79×9矩阵从formal子集重建，与711行role map及blocker反集一致；冻结CSV hash和23/79/29/48/2/0守恒通过。业务日期、公开日期、抓取/本地保存时点分别保留，未知不填造。','',
        'SOURCE02未通过，因此未进入WU014 runtime：没有model/migration/service/snapshot导入实现，未运行runtime targeted/code review/full backend。PARTIAL_REPLACEMENT_PROTECTION、HISTORY_IMMUTABILITY运行时测试均NOT_RUN；这不把冻结输入不变伪称运行时测试通过。SOURCE01未修改，NAV Owner范围仍29 available / 23 CNY required / 6 USD not required / 0 gaps / CLOSED。WU016/WU020/scheduler/cleanup/push/merge均未执行。','',
        '## 完整返回值','', '```json',json.dumps(assessment,ensure_ascii=False,indent=2),'```','',STATEMENT,'']
    (D/(P+'.md')).write_text('\n'.join(report),encoding='utf-8',newline='\n')
    seal=[p for p in D.glob(P+'*') if p.is_file() and p.name!=P+'-sha256.json']
    seal += [p for p in D.glob(REG+'*') if p.is_file()]+[D/(POL+'.md'),D/(POL+'.json'),D/'SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv',D/'.gitattributes']
    seal += [p for p in (D/'evidence'/P).rglob('*') if p.is_file()]
    write(P+'-sha256.json',dict(algorithm='SHA256',artifacts=[dict(path=p.relative_to(D).as_posix(),sha256=sha(p)) for p in sorted(set(seal))]))
    print(json.dumps(dict(review_input_manifest_sha256=core_hash,review=assessment['SOURCE_REVIEW'],exact_coverage=assessment['FORMAL_SOURCE_EXACT_SHARE_COVERAGE'],missing=len(blockers),sealed_artifacts=len(set(seal)))))


if __name__=='__main__':
    main()
