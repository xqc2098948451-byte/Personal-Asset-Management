package com.personalassetmanagement.app.collector.parser;

/** All coordinates are screen pixels. */
public record RectBounds(int left, int top, int right, int bottom) {
    public int centerX() { return left + (right - left) / 2; }
    public int centerY() { return top + (bottom - top) / 2; }
    public boolean empty() { return right <= left || bottom <= top; }

    // Android may already have intersected the reported rectangle with the viewport.
    public boolean clippedBy(RectBounds viewport) {
        return empty() || top <= viewport.top || bottom >= viewport.bottom
            || left < viewport.left || right > viewport.right;
    }
}
