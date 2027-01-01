package com.personalassetmanagement.app.collector.parser;

import java.util.regex.Pattern;

/** One instance per user tap. A loading frame breaks the consecutive pair. */
public final class WebViewSettler {
    private static final Pattern LOADING = Pattern.compile("加载中|正在加载|请稍候|请稍等|loading", Pattern.CASE_INSENSITIVE);
    private NodeSnapshot previous;

    public boolean settled(NodeSnapshot root) {
        Counts counts = new Counts();
        counts.visit(root);
        if (root == null || counts.loading || (counts.webViews > 0 && counts.textNodes == 0)) {
            previous = null;
            return false;
        }
        boolean stable = root.equals(previous);
        previous = stable ? null : root;
        return stable;
    }

    private static final class Counts {
        int webViews;
        int textNodes;
        boolean loading;

        void visit(NodeSnapshot node) {
            if (node == null) return;
            if (node.className().endsWith("WebView")) webViews++;
            if (!node.text().isEmpty()) textNodes++;
            if (LOADING.matcher(node.text()).find()) loading = true;
            for (NodeSnapshot child : node.children()) visit(child);
        }
    }
}
