package com.personalassetmanagement.app.collector.parser;

import java.math.BigDecimal;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class MoneyParser {
    private static final Pattern MASK = Pattern.compile("[*＊•●]{2,}");
    private static final Pattern MONEY = Pattern.compile(
        "([+\\-−]?)(?:人民币|CNY|[¥￥])?\\s*([+\\-−]?)\\s*" +
        "((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\\.[0-9]{1,2})?)\\s*(?:元|CNY)?");

    private MoneyParser() {}

    public static boolean masked(String text) {
        return MASK.matcher(text).find();
    }

    /** Full-field match only. Never truncate NAVs, rates or overflow to a usable amount. */
    public static Long parseFen(String text) {
        if (text == null) return null;
        Matcher match = MONEY.matcher(text.trim().replace('，', ','));
        if (!match.matches()) return null;
        String sign = match.group(1) + match.group(2);
        if (sign.length() > 1) return null;
        try {
            return new BigDecimal(sign.replace('−', '-') + match.group(3).replace(",", ""))
                .setScale(2).movePointRight(2).longValueExact();
        } catch (ArithmeticException invalid) {
            return null;
        }
    }
}
