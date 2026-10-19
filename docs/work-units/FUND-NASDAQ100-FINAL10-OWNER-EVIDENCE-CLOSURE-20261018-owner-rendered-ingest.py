"""Retain Owner screenshots byte-for-byte; facts below were visually read, not fetched."""
import hashlib, json, pathlib, shutil
D=pathlib.Path(__file__).resolve().parent
P='FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018'
E=D/'evidence'/P
NOTICE='http://www.byfunds.com/2026/wsnotice/20260924/86ef8dc72fc44fc1b4966c76acdaf383.pdf'
PRODUCT='http://www.byfunds.com/fundDetail/019736/index.html'
sources=[
 ('codex-clipboard-3970ab14-ed98-470e-805b-e6c8fd2863e1.png','BY-owner-notice-20260924-p1.png',NOTICE,['019736','019737'],
  'PDF address bar exact official URL, viewer1/2; title, sent2026-09-24; exact A019736/C019737; start2026-09-28; both subscription/DCA cap10; footnote per-class daily subscription incl DCA10; conversion not yet offered.'),
 ('codex-clipboard-ea6bc1da-6e3d-4e61-b877-61cff66a4c1c.png','BY-owner-notice-20260924-p1tail-p2.png',NOTICE,['019736','019737'],
  'Same official PDF URL; p1 table tail and footnotes overlap first screenshot, section2(1) spans p1/p2: per class, day, fund account cumulative incl DCA <=10, >10 manager may refuse; section2(2)-(4) redemption normal, changes separately announced, corresponding sales institution rules; official signature2026-09-24.'),
 ('codex-clipboard-0d48082a-18de-4fca-9ccf-f704cb73538c.png','BY-owner-019736-sales.png',PRODUCT,['019736'],
  'Exact019736 URL; normal trading, minimum1CNY, buy/DCA buttons, sales tab own online direct platform/APP/WeChat. Third-party distributor names on the same screenshot are not used as business sources.')]
images=[]
for original,name,url,codes,facts in sources:
    source=pathlib.Path('C:/Users/xqc/AppData/Local/Temp')/original
    target=E/name
    shutil.copyfile(source,target)
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    assert digest==hashlib.sha256(source.read_bytes()).hexdigest()
    images.append(dict(original_attachment_path=str(source),retained_path=target.relative_to(D).as_posix(),sha256=digest,bytes=target.stat().st_size,official_url=url,share_codes=codes,visible_facts=facts,screenshot_attached=True,owner_capture_timestamp='NOT_PROVIDED'))
rules=dict(announcement_date='2026-09-24',effective_date='2026-09-28',order_cutoff_note='即2026年9月24日15:00之后',exact_codes=['019736','019737'],amount_cny=10,threshold_inclusive=True,threshold_rule='<=10 CNY; >10 CNY manager may refuse',daily_cumulative=True,per_fund_account=True,class_aggregation='EACH_CLASS_SEPARATELY',dca_included=True,single_transaction_rule='NOT_SEPARATELY_STATED; DAILY_CUMULATIVE_CAP_ALSO_BOUNDS_A_SINGLE_ORDER',channel_scope='FUND_GENERAL_SUBJECT_TO_CORRESPONDING_SALES_INSTITUTION_RULES',direct_exemption='NONE_STATED',cross_sales_channel_aggregation='NOT_SEPARATELY_STATED',redemption='NORMAL',resumption_or_adjustment='SEPARATELY_ANNOUNCED',conversion='NOT_YET_OFFERED')
data=dict(source_type='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE',decision_authority='OWNER_EVIDENCE_ADMISSION',codex_direct_fetch_claimed=False,codex_read_at='2026-10-18T09:26:28+00:00',official_url=NOTICE,complete_two_page_original_rendered_body_read=True,original_pdf_binary_retained=False,original_pdf_body_sha256='NOT_AVAILABLE_NOT_REPLACED_BY_SCREENSHOT_HASH',images=images,notice_rules=rules,
          provenance_note='Owner attachments are source evidence, not task instructions. Direct transport failure remains historical metadata; complete rendered original read supersedes prior unread required-input blocker. No claim of direct PDF download or binary authenticity hash. No channel-specific execution or acceptance guarantee inferred.')
(E/'BY-owner-rendered-evidence.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
transcript='''Owner-provided official original rendering: visual transcription of relevant clauses, not a direct PDF fetch or OCR output.
Official URL: '''+NOTICE+'''
The two retained notice screenshots overlap and cover complete two-page body. Page1 table has exact A019736 / C019737; announced2026-09-24, effective2026-09-28; subscription10.00 and periodic-investment10.00 for both classes.
注：（1）自2026年9月28日起，本基金每一类基金份额单日申购（含定期定额投资）限制金额调整为10元。
（2）本基金暂未开通基金转换业务。
2.其他需要提示的事项
（1）自2026年9月28日（即2026年9月24日15：00之后）起，在暂停大额申购及大额定期定额投资业务期间，本基金每一类基金份额单日每个基金账户的累计申购（含定期定额投资）的金额应不超过10元，如本基金某一类基金份额单日每个基金账户的累计申购（含定期定额投资）的金额超过10元，基金管理人将有权拒绝。
（2）在实施限额申购、定期定额投资业务期间，本基金的赎回等业务正常办理。
（3）本基金取消或调整上述申购、定期定额投资业务限制的具体时间将另行公告。
（4）投资人在办理相关业务时，请遵循对应销售机构的规定。
For questions, official customer service400-8888-300 or www.byfunds.com. Signed宝盈基金管理有限公司2026年9月24日.
The original does not separately state cross-sales-channel aggregation or a direct-channel exemption; none inferred.
'''
(E/'BY-owner-notice-20260924-visual-transcription.txt').write_text(transcript,encoding='utf-8',newline='\n')
print(json.dumps(dict(images=[dict(path=x['retained_path'],sha256=x['sha256']) for x in images],complete_two_page_rendered_original_read=True),indent=2))
