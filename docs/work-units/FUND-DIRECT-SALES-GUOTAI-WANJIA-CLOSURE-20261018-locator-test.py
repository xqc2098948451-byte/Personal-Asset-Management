"""Meaningful regression: removing template routing or merging extraction states fails."""
import importlib.util, pathlib, unittest
D=pathlib.Path(__file__).resolve().parent;P='FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018'

class LocatorRegression(unittest.TestCase):
    def helper(self):
        path=D/(P+'-locator.py');self.assertTrue(path.exists(),'Research deterministic locator helper is missing')
        sp=importlib.util.spec_from_file_location('locator_under_test',path);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m
    def test_exact_targets_route_without_search(self):
        m=self.helper()
        for code in ['017028','017030','160213']:
            with self.subTest(code=code):self.assertEqual(m.locate(code)['official_url'],'https://e.gtfund.com/Etrade/Jijin/view/id/'+code);self.assertFalse(m.locate(code)['search_engine_required'])
        for code in ['019441','019442']:
            with self.subTest(code=code):self.assertEqual(m.locate(code)['official_url'],'https://www.wjasset.com/products/qdii/'+code+'/index.html');self.assertFalse(m.locate(code)['search_engine_required'])
    def test_gt_route_case_equivalence_preserves_exact_code_and_host(self):
        m=self.helper();self.assertEqual(m.route_key('https://e.gtfund.com/etrade/jijin/view/id/017030'),m.route_key('https://e.gtfund.com/Etrade/Jijin/view/id/017030'))
        self.assertNotEqual(m.route_key('https://www.gtfund.com/Etrade/Jijin/view/id/017030'),m.route_key('https://e.gtfund.com/Etrade/Jijin/view/id/017030'))
    def test_blocked_and_dynamic_are_not_missing(self):
        m=self.helper()
        for args,want in [(dict(http_status=404),'OFFICIAL_PAGE_NOT_FOUND'),(dict(http_status=None,transport_error='NON_PUBLIC_DNS'),'OFFICIAL_PAGE_ACCESS_BLOCKED'),(dict(http_status=200,static_has_exact=True),'OFFICIAL_PAGE_FOUND_STATIC_CONTENT_INCOMPLETE'),(dict(http_status=200,has_dynamic_markers=True),'OFFICIAL_PAGE_FOUND_DYNAMIC_RENDER_REQUIRED'),(dict(http_status=200,static_has_exact=True,current_fields=True),'OFFICIAL_PAGE_CURRENT_EVIDENCE_FOUND')]:
            with self.subTest(want=want):self.assertEqual(m.page_state(**args),want)
    def test_unknown_code_rejected(self):
        m=self.helper()
        for code in ['19441','../019441','000001']:
            with self.subTest(code=code):
                with self.assertRaises(ValueError):m.locate(code)
    def test_embedded_current_fields_do_not_replace_status_time_with_nav_time(self):
        m=self.helper();html='var gtOptions = {fundcode: \'160213\', navDate: "2026-10-14T16:00:00.000Z", limits: {"buy":{"high":100,"accumulation":100}}, flags: {"declare_state":false}};'
        self.assertTrue(hasattr(m,'extract_gt_initialization'),'Embedded public initialization extraction is missing')
        x=m.extract_gt_initialization(html)
        self.assertEqual(x['fundcode'],'160213');self.assertEqual(x['limits']['buy']['high'],100);self.assertIsNone(x['transaction_status_as_of']);self.assertEqual(x['navDate'],'2026-10-14T16:00:00.000Z')

if __name__=='__main__':unittest.main()
