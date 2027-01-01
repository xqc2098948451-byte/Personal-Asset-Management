package com.personalassetmanagement.app.collector.parser;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Keeps the structural boundaries of a page even when traversal order differs from visual order. */
public final class CardGeometryGrouper {
    private final Map<NodeSnapshot, NodeSnapshot> parents = new IdentityHashMap<>();
    private final List<NodeSnapshot> nodes = new ArrayList<>();
    private final NodeSnapshot root;
    private final int tolerance;
    private static final Pattern NUMERIC = Pattern.compile("^(?:[0-9¥￥+−*＊-]|人民币|CNY).*");

    public CardGeometryGrouper(NodeSnapshot root, float density) {
        this.root = root;
        tolerance = (int) (16 * density);
        index(root, null);
        nodes.sort(Comparator.comparingInt((NodeSnapshot n) -> n.bounds().centerY())
            .thenComparingInt(n -> n.bounds().centerX()));
    }

    private void index(NodeSnapshot node, NodeSnapshot parent) {
        parents.put(node, parent);
        if (!node.text().isEmpty() && !node.bounds().empty()) nodes.add(node);
        for (NodeSnapshot child : node.children()) index(child, node);
    }

    private boolean inside(NodeSnapshot node, NodeSnapshot box) {
        for (; node != null; node = parents.get(node)) {
            if (node == box) return true;
        }
        return false;
    }

    public record Card(NodeSnapshot container, List<NodeSnapshot> fields) {
        public boolean clipped(RectBounds viewport) {
            return container.bounds().clippedBy(viewport)
                || fields.stream().anyMatch(n -> n.bounds().clippedBy(viewport));
        }

        public boolean contains(String token) {
            return fields.stream().anyMatch(n -> n.text().contains(token));
        }
    }

    Card page() { return new Card(root, nodes); }

    /** Stop at the first repeated card, before climbing to a shared list or page total. */
    Card card(NodeSnapshot anchor, Predicate<NodeSnapshot> isAnchor, Predicate<NodeSnapshot> hasLabel) {
        NodeSnapshot fallback = null;
        for (NodeSnapshot box = anchor; box != null; box = parents.get(box)) {
            NodeSnapshot parent = parents.get(box);
            int anchors = 0;
            boolean labelled = false;
            boolean siblingAnchor = false;
            for (NodeSnapshot node : nodes) {
                if (inside(node, box)) {
                    if (isAnchor.test(node)) anchors++;
                    if (hasLabel.test(node)) labelled = true;
                } else if (parent != null && inside(node, parent) && isAnchor.test(node)) {
                    siblingAnchor = true;
                }
            }
            if (anchors > 1) break;
            if (labelled && fallback == null) fallback = box;
            if (siblingAnchor) {
                if (!labelled && box.children().isEmpty()) return null;
                fallback = box;
                break;
            }
        }
        if (fallback == null) return null;
        List<NodeSnapshot> fields = new ArrayList<>();
        for (NodeSnapshot node : nodes) if (inside(node, fallback)) fields.add(node);
        return new Card(fallback, fields);
    }

    static Pattern label(String alternatives) {
        return Pattern.compile("^(?:" + alternatives + ")\\s*(?:[（(](?:元|人民币|CNY)[)）])?\\s*"
            + "[:：]?\\s*((?:[+−\\-¥￥*＊0-9]|CNY|人民币).*)?$");
    }

    Long amount(Card card, Pattern pattern) {
        String value = field(card, pattern);
        return MoneyParser.parseFen(value);
    }

    String field(Card card, Pattern pattern) {
        for (NodeSnapshot node : card.fields) {
            Matcher match = pattern.matcher(node.text());
            if (match.matches()) {
                return match.group(1) != null ? match.group(1) : adjacent(card, node);
            }
        }
        return null;
    }

    /** Look right within a row, then below in the same column. The first intervening
     * label, mask or non-money value blocks that direction, even if a later number fits. */
    private String adjacent(Card card, NodeSnapshot label) {
        RectBounds a = label.bounds();
        for (NodeSnapshot box = parents.get(label); box != null; box = parents.get(box)) {
            NodeSnapshot right = null;
            NodeSnapshot below = null;
            for (NodeSnapshot other : card.fields) {
                if (other == label || !inside(other, box)) continue;
                RectBounds b = other.bounds();
                if (Math.abs(a.centerY() - b.centerY()) <= tolerance && b.left() >= a.right()) {
                    if (right == null || b.left() < right.bounds().left()) right = other;
                } else if (b.top() >= a.bottom() && (Math.abs(a.centerX() - b.centerX()) <= tolerance
                        || Math.abs(a.left() - b.left()) <= tolerance || Math.abs(a.right() - b.right()) <= tolerance)) {
                    if (below == null || b.top() < below.bounds().top()) below = other;
                }
            }
            if (right != null && (MoneyParser.masked(right.text()) || NUMERIC.matcher(right.text()).matches())) {
                return right.text();
            }
            if (below != null) return below.text();
            if (box == card.container) break;
        }
        return null;
    }
}
