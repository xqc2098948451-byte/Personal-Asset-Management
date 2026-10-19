"""Safety and evidence-integrity boundaries for the research-only collector."""
import importlib.util
from pathlib import Path
import unittest
import tempfile
import io, zipfile

PATH = Path(__file__).with_name('FUND-MANAGER-SITE-CLOSURE-20261017-collector.py')

class CollectorBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('manager_collector', PATH)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_official_host_and_subdomain(self):
        self.assertTrue(self.module.allowed('https://www.boscam.com.cn/a.pdf', ['boscam.com.cn']))
        self.assertTrue(self.module.allowed('https://static.boscam.com.cn/a.pdf', ['boscam.com.cn']))

    def test_suffix_spoof_and_third_party_rejected(self):
        for url in ['https://boscam.com.cn.evil.test/a','https://evilboscam.com.cn/a','https://fund.eastmoney.com/a']:
            self.assertFalse(self.module.allowed(url, ['boscam.com.cn']))

    def test_non_http_and_credentials_rejected(self):
        for url in ['file:///tmp/a','ftp://boscam.com.cn/a','https://user:password@boscam.com.cn/a']:
            self.assertFalse(self.module.allowed(url, ['boscam.com.cn']))

    def test_http_200_captcha_not_success(self):
        self.assertEqual(self.module.response_outcome(200, b'<html>captcha verify you are human</html>', 'text/html'), 'SOFT_BLOCK')

    def test_virtual_container_shield_not_a_product_page(self):
        self.assertEqual(self.module.response_outcome(200,b'<html shield="Virtual Container Shield"><body><script src="/ob_test/js/index.js"></script></body></html>','text/html'),'SOFT_BLOCK')

    def test_http_200_real_document_success(self):
        self.assertEqual(self.module.response_outcome(200, '%PDF-1.7\n基金合同'.encode(), 'application/pdf'), 'SUCCESS')

    def test_http_error_never_success(self):
        self.assertEqual(self.module.response_outcome(404,b'not found','text/html'), 'HTTP_FAILURE')

    def test_http_200_application_error_is_not_success(self):
        self.assertEqual(self.module.response_outcome(200,b'{"code":"9999","data":"","msg":"busy"}','application/json'),'APPLICATION_FAILURE')

    def test_html_links_retain_navigation_parent(self):
        result = self.module.extract(b'<html><title>Official</title><a href="/legal/a.pdf">Contract</a></html>', 'text/html', 'https://www.boscam.com.cn/index.html')
        self.assertEqual(result['links'][0]['url'], 'https://www.boscam.com.cn/legal/a.pdf')
        self.assertEqual(result['links'][0]['text'], 'Contract')

    def test_jsonl_title_unicode_separators_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'manifest.jsonl'
            expected={'title':'Official\u2028Fund\u0085Contract'}
            self.module.append(path,expected)
            self.assertEqual(self.module.lines(path),[expected])

    def test_product_risk_label_does_not_hide_exact_code_navigation(self):
        spec=importlib.util.spec_from_file_location('prepare',PATH.with_name('FUND-MANAGER-SITE-CLOSURE-20261017-prepare.py'))
        prep=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prep)
        score=prep.rank({'code':'001073','name':'华泰柏瑞量化绝对收益策略定期开放混合型发起式证券投资基金','domains':['www.huatai-pb.com']},{'url':'https://www.huatai-pb.com/products/lianghua/001073/index.html','title':'华泰柏瑞量化绝对收益混合 001073 | 量化型 | R3中风险'})
        self.assertGreater(score,0)

    def test_missing_name_does_not_match_unrelated_fund_document(self):
        spec=importlib.util.spec_from_file_location('prepare',PATH.with_name('FUND-MANAGER-SITE-CLOSURE-20261017-prepare.py'))
        prep=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prep)
        self.assertEqual(prep.rank({'code':'021224','name':'','domains':['www.fsfund.com']},{'url':'https://www.fsfund.com/legal/other.pdf','title':'华宝中证全指农牧渔基金合同'}),0)

    def test_unicode_download_path_is_encoded_once(self):
        self.assertEqual(self.module.transport_url('https://www.example.cn/合同%20原文.pdf?a=中文&x=1'),'https://www.example.cn/%E5%90%88%E5%90%8C%20%E5%8E%9F%E6%96%87.pdf?a=%E4%B8%AD%E6%96%87&x=1')

    def test_official_docx_retains_paragraph_locators(self):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>基金投资目标</w:t></w:r></w:p></w:body></w:document>')
        result=self.module.extract(buffer.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document','https://www.bosera.com/file.docx')
        self.assertEqual(result['kind'],'DOCX')
        self.assertEqual(result['paragraphs'][0],'基金投资目标')

if __name__ == '__main__':
    unittest.main()
