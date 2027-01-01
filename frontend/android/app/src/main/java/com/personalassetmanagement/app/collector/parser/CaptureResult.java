package com.personalassetmanagement.app.collector.parser;

import java.util.ArrayList;
import java.util.Collections;
import java.util.EnumSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Structured draft only. No page text, screenshots, inferred shares or ledger operations. */
public final class CaptureResult {
    public enum Flag {
        MASKED_AMOUNTS_DETECTED, PARTIAL_CLIPPED, OTHER_SALES_CHANNEL,
        INCOMPLETE, AMOUNT_OVERFLOW, UNSTABLE_PAGE, WRONG_WINDOW, READ_FAILED
    }

    public record Balance(Source source, long amountFen, Map<String, Long> breakdown,
                          boolean inTransit, boolean detail) {
        public Balance {
            breakdown = Collections.unmodifiableMap(new LinkedHashMap<>(breakdown));
        }
    }

    public record Fund(Source source, String code, long marketValueFen, Long holdingProfitFen,
                       boolean cumulativeOnly, String navDate, String unitNav, boolean inTransit) {}

    private Balance balance;
    private final List<Fund> funds = new ArrayList<>();
    private final Set<Flag> flags = EnumSet.noneOf(Flag.class);

    public Balance balance() { return balance; }
    public List<Fund> funds() { return Collections.unmodifiableList(funds); }
    public Set<Flag> flags() { return Collections.unmodifiableSet(flags); }
    void setBalance(Balance value) { balance = value; }
    void add(Fund fund) { funds.add(fund); }
    void flag(Flag flag) { flags.add(flag); }

    public static CaptureResult failure(Flag flag) {
        CaptureResult result = new CaptureResult();
        result.flag(flag);
        return result;
    }
}
