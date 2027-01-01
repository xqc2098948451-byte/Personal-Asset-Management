package com.personalassetmanagement.app.collector.parser;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Detached, immutable tree for one capture attempt only. */
public record NodeSnapshot(String text, String className, RectBounds bounds, List<NodeSnapshot> children) {
    public NodeSnapshot {
        text = text == null ? "" : text.trim();
        className = className == null ? "" : className;
        children = Collections.unmodifiableList(new ArrayList<>(children));
    }
}
