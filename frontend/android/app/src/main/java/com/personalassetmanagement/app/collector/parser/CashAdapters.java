package com.personalassetmanagement.app.collector.parser;

import static com.personalassetmanagement.app.collector.parser.CardGeometryGrouper.label;
import static com.personalassetmanagement.app.collector.parser.CaptureResult.Flag.*;

import com.personalassetmanagement.app.collector.parser.CardGeometryGrouper.Card;
import com.personalassetmanagement.app.collector.parser.CaptureResult.Balance;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

public final class CashAdapters {
    private static final Pattern LOWER = Pattern.compile("^(投资|稳健|理财|基金|贷款|信用卡)");
    private static final Pattern PRIMARY = label("活钱管理|活钱");
    private static final Pattern CNY = label("人民币|CNY");
    private static final Pattern MORGAN = Pattern.compile("(?<![0-9.])000857(?![0-9.])|摩根天添盈E?(?![A-Za-z])");
    private static final Pattern ASSET = label("资产余额|持有金额|资产|市值|余额|持有资产");

    private CashAdapters() {}

    public static CaptureResult parse(Source source, String activity, NodeSnapshot root, float density) {
        CardGeometryGrouper layout = new CardGeometryGrouper(root, density);
        Card page = layout.page();
        CaptureResult result = new CaptureResult();
        if (page.fields().stream().anyMatch(node -> MoneyParser.masked(node.text()))) {
            result.flag(MASKED_AMOUNTS_DETECTED);
        }
        Map<String, Long> parts = new LinkedHashMap<>();
        switch (source) {
            case ALIPAY -> {
                if (!page.contains("总资产")) return CaptureResult.failure(INCOMPLETE);
                parts.put("余额", layout.amount(page, label("余额")));
                parts.put("余额宝", layout.amount(page, label("余额宝")));
            }
            case ABC -> {
                parts.put("活期", layout.amount(page, label("活期")));
                parts.put("存款", layout.amount(page, label("存款")));
            }
            case CCB -> {
                List<NodeSnapshot> upper = new ArrayList<>();
                for (NodeSnapshot n : page.fields()) {
                    if (LOWER.matcher(n.text()).find()) break;
                    upper.add(n);
                }
                Card scope = new Card(root, upper);
                String value = layout.field(scope, PRIMARY);
                if ("人民币".equals(value) || "CNY".equals(value)) value = layout.field(scope, CNY);
                parts.put("活钱", MoneyParser.parseFen(value));
            }
            case MORGAN_000857 -> {
                morgan(result, layout, activity, root.bounds());
                return result;
            }
            default -> throw new IllegalArgumentException("Unsupported cash source");
        }

        long total = 0;
        for (Long amount : parts.values()) {
            if (amount == null || amount < 0) {
                result.flag(INCOMPLETE);
                return result;
            }
            try {
                total = Math.addExact(total, amount);
            } catch (ArithmeticException overflow) {
                result.flag(AMOUNT_OVERFLOW);
                return result;
            }
        }
        result.setBalance(new Balance(source, total, parts, false, false));
        return result;
    }

    private static void morgan(CaptureResult result, CardGeometryGrouper layout, String activity, RectBounds viewport) {
        boolean detail = (activity != null && (activity.equals("FundHomeActivity") || activity.endsWith(".FundHomeActivity")))
            || (layout.page().contains("持仓份额")
                && layout.page().fields().stream().map(FundCardParser::code).allMatch(c -> c == null || c.equals("000857")));
        for (NodeSnapshot anchor : layout.page().fields()) {
            if (!MORGAN.matcher(anchor.text()).find()) continue;
            Card card = detail ? layout.page() : layout.card(anchor,
                n -> FundCardParser.code(n) != null, n -> ASSET.matcher(n.text()).matches());
            if (card == null) continue;
            if (!detail && card.clipped(viewport)) {
                result.flag(PARTIAL_CLIPPED);
                continue;
            }
            if (card.fields().stream().map(FundCardParser::code).anyMatch(c -> c != null && !c.equals("000857"))) continue;
            Long amount = layout.amount(card, ASSET);
            if (amount == null || amount < 0) continue;
            boolean pending = card.contains("在途") || card.contains("确认中");
            result.setBalance(new Balance(Source.MORGAN_000857, amount,
                Collections.singletonMap("000857", amount), pending, detail));
            return;
        }
        result.flag(INCOMPLETE);
    }
}
