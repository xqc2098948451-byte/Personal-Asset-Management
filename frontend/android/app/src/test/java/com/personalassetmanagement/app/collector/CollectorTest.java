package com.personalassetmanagement.app.collector;

import static com.personalassetmanagement.app.collector.parser.CaptureResult.Flag.*;
import static com.personalassetmanagement.app.collector.parser.Source.*;
import static org.junit.Assert.*;

import com.personalassetmanagement.app.collector.parser.CaptureResult;
import com.personalassetmanagement.app.collector.parser.CashAdapters;
import com.personalassetmanagement.app.collector.parser.FundCardParser;
import com.personalassetmanagement.app.collector.parser.MoneyParser;
import com.personalassetmanagement.app.collector.parser.NodeSnapshot;
import com.personalassetmanagement.app.collector.parser.RectBounds;
import com.personalassetmanagement.app.collector.parser.Source;
import com.personalassetmanagement.app.collector.parser.WebViewSettler;
import java.util.Arrays;
import java.util.Collections;
import java.util.Set;
import org.junit.Test;

public class CollectorTest {
    private static NodeSnapshot text(String s, int x, int y) {
        return new NodeSnapshot(s, "TextView", new RectBounds(x, y, x + 100, y + 20), Collections.emptyList());
    }

    private static NodeSnapshot box(int top, int bottom, NodeSnapshot... children) {
        return new NodeSnapshot("", "Group", new RectBounds(0, top, 600, bottom), Arrays.asList(children));
    }

    private static NodeSnapshot page(NodeSnapshot... children) {
        return box(0, 1000, children);
    }

    private static CaptureResult cash(Source source, NodeSnapshot... children) {
        return CashAdapters.parse(source, "", page(children), 1);
    }

    private static CaptureResult fund(Source source, NodeSnapshot... children) {
        return FundCardParser.parse(source, page(children), 1, Set.of("001234"));
    }

    @Test public void exactFenOnly() {
        assertEquals(Long.valueOf(123456), MoneyParser.parseFen("￥1,234.56元"));
        assertEquals(Long.valueOf(-1230), MoneyParser.parseFen("−12.3"));
        assertEquals(Long.valueOf(1), MoneyParser.parseFen("+0.01"));
        assertEquals(Long.valueOf(0), MoneyParser.parseFen("0"));
        for (String invalid : Arrays.asList("1.23%", "1.00％", "1.2345", "1.0000", "****", "1**.34",
                "12,34.56", "12万元", "USD 50", "2e8", "92233720368547758.08", "2026-12-20")) {
            assertNull(invalid, MoneyParser.parseFen(invalid));
        }
    }

    @Test public void alipayTwoDimensionalTilesIgnoreTraversalOrderAndCredit() {
        CaptureResult result = cash(ALIPAY, text("总资产 99999.00", 10, 10),
            text("100.23", 220, 130), text("余额宝", 220, 80), text("余额", 20, 82),
            text("0.07", 30, 130), text("花呗", 430, 80), text("5000.00", 430, 130),
            text("借呗 1234.00", 20, 225), text("信用 880.00", 20, 260));
        assertEquals(10030, result.balance().amountFen());
        assertEquals(Long.valueOf(7), result.balance().breakdown().get("余额"));
        assertEquals(Long.valueOf(10023), result.balance().breakdown().get("余额宝"));
    }

    @Test public void alipaySeparateRowsAndNoPartialSum() {
        NodeSnapshot row = box(80, 130, text("余额", 10, 90), text("100.00", 420, 91));
        NodeSnapshot row2 = box(135, 185, text("余额宝", 10, 140), text("1.23", 430, 140));
        assertEquals(10123, cash(ALIPAY, text("总资产", 10, 10), row, row2).balance().amountFen());
        assertNull(cash(ALIPAY, row, row2).balance());
        assertNull(cash(ALIPAY, text("总资产", 10, 10), row, text("余额宝", 10, 140),
            text("花呗", 10, 200), text("500.00", 10, 240)).balance());
    }

    @Test public void ccbOnlyPrimaryBeforeInvestment() {
        assertEquals(10500, cash(CCB, text("活钱管理（元）", 20, 50), text("105.00", 20, 90),
            text("银行卡", 20, 180), text("100.00", 300, 180), text("零钱", 20, 230),
            text("5.00", 300, 230), text("投资", 20, 300), text("活钱 2345.00", 20, 380)).balance().amountFen());
        for (String section : Arrays.asList("稳健", "基金", "贷款", "理财", "信用卡", "投资")) {
            assertNull(cash(CCB, text("活钱", 10, 30), text(section, 10, 80),
                text("50.00", 10, 120), text("活钱 250.00", 10, 200)).balance());
        }
    }

    @Test public void abcExplicitSumMaskedValuesAndCheckedOverflow() {
        assertEquals(3003, cash(ABC, text("总资产 500", 10, 10), text("活期", 10, 50),
            text("10.01", 300, 50), text("存款", 10, 100), text("20.02", 300, 100),
            text("基金 450", 10, 200)).balance().amountFen());
        CaptureResult masked = cash(ABC, text("活期", 10, 50), text("****", 300, 50), text("存款 5.00", 10, 100));
        assertNull(masked.balance());
        assertTrue(masked.flags().contains(MASKED_AMOUNTS_DETECTED));
        assertTrue(cash(ABC, text("活期 92233720368547758.07", 10, 50),
            text("存款 0.01", 10, 100)).flags().contains(AMOUNT_OVERFLOW));
    }

    @Test public void toleranceScalesInDp() {
        NodeSnapshot page = page(text("活钱", 10, 80), text("12.00", 320, 112));
        assertNull(CashAdapters.parse(CCB, "", page, 1).balance());
        assertEquals(1200, CashAdapters.parse(CCB, "", page, 2).balance().amountFen());
    }

    @Test public void morganDetailSupersedesListWithoutDoubleCounting() {
        CaptureResult list = cash(MORGAN_000857, box(50, 210, text("摩根天添盈E 000857", 10, 60),
            text("资产 25.50", 10, 110), text("在途", 10, 160)));
        assertTrue(list.balance().inTransit());
        CaptureResult detail = CashAdapters.parse(MORGAN_000857, "com.stfund.FundHomeActivity",
            page(text("摩根天添盈", 10, 50), text("资产余额", 10, 90), text("26.50", 10, 140)), 1);
        CaptureSessionStore store = new CaptureSessionStore();
        store.start(Set.of(), 10);
        store.accept(list);
        store.accept(detail);
        store.accept(list);
        assertEquals(1, store.balances().size());
        assertEquals(2650, store.balances().get(0).amountFen());
        assertNull(cash(MORGAN_000857, box(30, 200, text("摩根天添盈A 000858", 10, 60),
            text("资产 5.00", 10, 90))).balance());
        assertNull(cash(MORGAN_000857, box(30, 1000, text("000857", 10, 60),
            text("资产 5.00", 10, 90))).balance());
    }

    @Test public void fullgoalRequiresTwoConsecutiveStableFrames() {
        WebViewSettler settler = new WebViewSettler();
        NodeSnapshot web = new NodeSnapshot("", "android.webkit.WebView", page().bounds(), Collections.emptyList());
        NodeSnapshot loaded = page(text("001234", 10, 40));
        assertFalse(settler.settled(web));
        assertFalse(settler.settled(web));
        assertFalse(settler.settled(loaded));
        assertFalse(settler.settled(page(text("加载中…", 10, 40))));
        assertFalse(settler.settled(loaded));
        assertFalse(settler.settled(page(text("001234", 10, 41))));
        assertTrue(settler.settled(page(text("001234", 10, 41))));
    }

    @Test public void fundUsesHoldingProfitAndKeepsInformationalNav() {
        NodeSnapshot card = box(20, 400, text("基金 001234", 20, 50),
            text("资产（元）", 10, 90), text("累计收益", 225, 90), text("持仓收益", 400, 90),
            text("1,000.10", 10, 130), text("+12.20", 225, 130), text("-2.43", 400, 130),
            text("单位净值", 10, 200), text("1.2500", 210, 200), text("净值日期 2026-12-25", 10, 240),
            text("交易确认中", 10, 310));
        CaptureResult result = fund(SOUTHERN, card, box(420, 690, text("002345", 10, 450),
            text("持有金额 125.00", 10, 520)));
        assertEquals(1, result.funds().size());
        CaptureResult.Fund preview = result.funds().get(0);
        assertEquals(100010, preview.marketValueFen());
        assertEquals(Long.valueOf(-243), preview.holdingProfitFen());
        assertFalse(preview.cumulativeOnly());
        assertEquals("1.2500", preview.unitNav());
        assertEquals("2026-12-25", preview.navDate());
        assertTrue(preview.inTransit());
        assertTrue(FundCardParser.parse(SOUTHERN, page(card), 1, Set.of()).funds().isEmpty());
    }

    @Test public void exclusionsAndClippingFailClosed() {
        NodeSnapshot code = text("001234", 20, 110);
        NodeSnapshot value = text("市值 35.00", 20, 160);
        CaptureResult external = fund(EFUND, text("其他销售机构", 10, 40), box(90, 250, code, value));
        assertTrue(external.funds().isEmpty());
        assertTrue(external.flags().contains(OTHER_SALES_CHANNEL));
        for (NodeSnapshot partial : Arrays.asList(box(0, 260, code, value), box(80, 1000, code, value))) {
            CaptureResult clipped = fund(FULLGOAL, partial);
            assertTrue(clipped.funds().isEmpty());
            assertTrue(clipped.flags().contains(PARTIAL_CLIPPED));
        }
        assertTrue(fund(FULLGOAL, box(90, 250, code),
            box(270, 600, text("002345", 10, 300), text("资产 999.00", 10, 350))).funds().isEmpty());
    }

    @Test public void sessionTargetsIdleAndStrictClear() {
        CaptureSessionStore store = new CaptureSessionStore();
        CaptureResult parsed = fund(FULLGOAL, box(20, 300, text("001234", 10, 45),
            text("持有金额 30.01", 10, 120), text("累计收益 +3.11", 10, 180)));
        assertTrue(parsed.funds().get(0).cumulativeOnly());
        store.start(Set.of(), 10);
        store.accept(parsed);
        assertTrue(store.previews().isEmpty());
        store.start(Set.of("001234"), 20);
        store.accept(parsed);
        store.accept(parsed);
        store.accept(cash(CCB, text("活钱 50.00", 10, 40)));
        store.accept(CaptureResult.failure(READ_FAILED));
        assertEquals(1, store.previews().size());
        assertEquals(1, store.balances().size());
        store.touch(50);
        assertFalse(store.idle(300049));
        assertTrue(store.idle(300050));
        store.clear();
        store.accept(parsed);
        assertFalse(store.active());
        assertTrue(store.targets().isEmpty());
        assertTrue(store.previews().isEmpty());
        assertTrue(store.balances().isEmpty());
        assertTrue(store.flags().isEmpty());
    }

    @Test public void ccbCnyAndSubRowsStayBounded() {
        assertEquals(1101, cash(CCB, text("活钱", 10, 20), text("人民币", 10, 70),
            text("11.01", 240, 70), text("零钱", 10, 110), text("3.01", 240, 110)).balance().amountFen());
        assertNull(cash(CCB, text("活钱", 10, 20), text("美元", 10, 70),
            text("7.00", 240, 70), text("投资", 10, 110), text("人民币 30.00", 10, 140)).balance());
    }

    @Test public void repeatedCardAncestorIncludesBadgesOutsideAmountRow() {
        NodeSnapshot header = box(50, 150, text("001234", 20, 60), text("市值 10.00", 20, 120));
        NodeSnapshot outer = box(30, 360, header, text("交易确认中", 20, 200),
            text("单位净值（12-25）", 20, 250), text("1.0050", 240, 250), text("持有收益 -0.25", 20, 300));
        NodeSnapshot other = box(380, 670, text("001235", 20, 420), text("持有金额 55.00", 20, 540));
        CaptureResult parsed = fund(SOUTHERN, outer, other);
        CaptureResult.Fund value = parsed.funds().get(0);
        assertTrue(value.inTransit());
        assertEquals("12-25", value.navDate());
        assertEquals("1.0050", value.unitNav());
        assertEquals(Long.valueOf(-25), value.holdingProfitFen());
        assertEquals(1000, value.marketValueFen());
    }

    @Test public void emptyTargetAndMaskedOrIncompletePreviewsNeverLeak() {
        NodeSnapshot code = text("001234", 10, 70);
        CaptureResult masked = fund(FULLGOAL, box(40, 210, code, text("持有金额 ****", 10, 120)));
        assertTrue(masked.flags().contains(MASKED_AMOUNTS_DETECTED));
        assertTrue(masked.funds().isEmpty());
        CaptureResult clipped = fund(FULLGOAL, box(0, 210, code),
            box(240, 450, text("002345", 10, 270), text("市值 99.00", 10, 315)));
        assertTrue(clipped.flags().contains(PARTIAL_CLIPPED));
        assertTrue(clipped.funds().isEmpty());
        CaptureResult plain = fund(EFUND, box(40, 205, code, text("持有金额 2.00", 10, 130)));
        assertNull(plain.funds().get(0).unitNav());
        assertNull(plain.funds().get(0).holdingProfitFen());
        CaptureSessionStore store = new CaptureSessionStore();
        store.start(Set.of("001234"), 5);
        store.accept(plain);
        store.start(Set.of(), 6);
        assertTrue(store.previews().isEmpty());
        assertTrue(store.targets().isEmpty());
    }

    @Test public void onlySevenPackagesAreReadable() {
        assertEquals(7, Source.values().length);
        assertNull(Source.fromPackage("cmb.pb"));
        assertNull(Source.fromPackage("com.tencent.mm"));
        assertNull(Source.fromPackage("com.android.bankabc.untrusted"));
        for (Source source : Source.values()) assertEquals(source, Source.fromPackage(source.packageName));
    }

    @Test public void morganDetailDetectedBySharesEvenWithoutActivityEvent() {
        CaptureResult result = CashAdapters.parse(MORGAN_000857, "",
            page(text("摩根天添盈E 000857", 10, 50), text("资产余额", 10, 90),
                text("31.25", 10, 140), text("持仓份额 31.25", 10, 200)), 1);
        assertNotNull(result.balance());
        assertTrue(result.balance().detail());
        assertEquals(3125, result.balance().amountFen());
    }
}
