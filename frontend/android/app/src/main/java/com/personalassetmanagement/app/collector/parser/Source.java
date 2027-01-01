package com.personalassetmanagement.app.collector.parser;

/** Keep in sync with the manifest and accessibility service allowlist. */
public enum Source {
    ALIPAY("com.eg.android.AlipayGphone"),
    CCB("com.chinamworld.main"),
    ABC("com.android.bankabc"),
    MORGAN_000857("com.stfund.android"),
    EFUND("com.efund.jqb"),
    FULLGOAL("com.fullgoal.android"),
    SOUTHERN("com.nanfangjijin.app");

    public final String packageName;

    Source(String packageName) {
        this.packageName = packageName;
    }

    public static Source fromPackage(CharSequence name) {
        if (name != null) {
            for (Source source : values()) {
                if (source.packageName.contentEquals(name)) return source;
            }
        }
        return null;
    }
}
