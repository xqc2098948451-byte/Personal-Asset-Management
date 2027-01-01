package com.personalassetmanagement.app.collector.parser;

import static com.personalassetmanagement.app.collector.parser.CardGeometryGrouper.label;
import static com.personalassetmanagement.app.collector.parser.CaptureResult.Flag.*;

import com.personalassetmanagement.app.collector.parser.CardGeometryGrouper.Card;
import com.personalassetmanagement.app.collector.parser.CaptureResult.Fund;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class FundCardParser {
    private static final Pattern CODE = Pattern.compile("(?<![0-9.,¥￥+\\-])([0-9]{6})(?![0-9.,元%])");
    private static final Pattern MARKET = label("资产|持有金额|市值");
    private static final Pattern HOLDING = label("持仓收益|持有收益");
    private static final Pattern CUMULATIVE = label("累计收益");
    private static final Pattern DATE = Pattern.compile("(?<![0-9.])(?:[0-9]{4}[-/.年])?[0-9]{1,2}[-/.月][0-9]{1,2}日?(?![0-9.])");
    private static final Pattern NAV = label("(?:单位净值|最新净值|净值)(?:\\s*[（(]" + DATE.pattern() + "[）)])?");
    private static final Pattern NAV_DATE = label("净值日期|净值日");

    private FundCardParser() {}

    static String code(NodeSnapshot node) {
        Matcher matcher = CODE.matcher(node.text());
        return matcher.find() ? matcher.group(1) : null;
    }

    public static CaptureResult parse(Source source, NodeSnapshot root, float density, Set<String> targets) {
        if (source != Source.EFUND && source != Source.FULLGOAL && source != Source.SOUTHERN) {
            throw new IllegalArgumentException("Unsupported fund source");
        }
        CaptureResult result = new CaptureResult();
        CardGeometryGrouper layout = new CardGeometryGrouper(root, density);
        Set<String> seen = new HashSet<>();
        boolean external = false;
        for (NodeSnapshot node : layout.page().fields()) {
            if (source == Source.EFUND) {
                if (node.text().contains("其他销售机构")) external = true;
                if (node.text().matches("本平台|直销|本公司直销|易方达直销")) external = false;
            }
            String code = code(node);
            if (code == null || !targets.contains(code) || seen.contains(code)) continue;
            Card card = layout.card(node, n -> code(n) != null, n -> MARKET.matcher(n.text()).matches());
            if (external || (source == Source.EFUND && card != null && card.contains("其他销售机构"))) {
                result.flag(OTHER_SALES_CHANNEL);
                continue;
            }
            if (card == null) {
                result.flag(INCOMPLETE);
                continue;
            }
            if (card.clipped(root.bounds())) {
                result.flag(PARTIAL_CLIPPED);
                continue;
            }
            if (card.fields().stream().anyMatch(n -> MoneyParser.masked(n.text()))) {
                result.flag(MASKED_AMOUNTS_DETECTED);
                continue;
            }
            Long market = layout.amount(card, MARKET);
            if (market == null || market < 0) {
                result.flag(INCOMPLETE);
                continue;
            }
            boolean holding = card.fields().stream().anyMatch(n -> HOLDING.matcher(n.text()).matches());
            Long profit = layout.amount(card, holding ? HOLDING : CUMULATIVE);
            String nav = layout.field(card, NAV);
            if (nav != null && !nav.matches("[0-9]+\\.[0-9]{1,6}")) nav = null;
            String date = layout.field(card, NAV_DATE);
            if (date != null && !DATE.matcher(date).matches()) date = null;
            for (NodeSnapshot field : card.fields()) {
                if (date != null || !field.text().contains("净值")) continue;
                Matcher match = DATE.matcher(field.text());
                if (match.find()) date = match.group();
            }
            result.add(new Fund(source, code, market, profit, !holding && profit != null,
                date, nav, card.contains("交易确认中")));
            seen.add(code);
        }
        if (result.funds().isEmpty() && result.flags().isEmpty()) result.flag(INCOMPLETE);
        return result;
    }
}
