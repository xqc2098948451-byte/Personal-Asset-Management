package com.personalassetmanagement.app.collector;

import com.personalassetmanagement.app.collector.parser.CaptureResult;
import com.personalassetmanagement.app.collector.parser.CaptureResult.Balance;
import com.personalassetmanagement.app.collector.parser.CaptureResult.Fund;
import com.personalassetmanagement.app.collector.parser.Source;
import java.util.ArrayList;
import java.util.Collections;
import java.util.EnumMap;
import java.util.EnumSet;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Confined to the main thread. Times are elapsed realtime, independent of wall-clock changes. */
public final class CaptureSessionStore {
    static final CaptureSessionStore INSTANCE = new CaptureSessionStore();
    static final long IDLE_MS = 5 * 60_000L;

    private final Map<Source, Balance> balances = new EnumMap<>(Source.class);
    private final Map<String, Fund> previews = new LinkedHashMap<>();
    private final Set<String> targets = new HashSet<>();
    private final Set<CaptureResult.Flag> flags = EnumSet.noneOf(CaptureResult.Flag.class);
    private boolean active;
    private long lastActivity;

    public void start(Set<String> codes, long now) {
        Set<String> validated = new HashSet<>(codes);
        for (String code : validated) {
            if (code == null || !code.matches("[0-9]{6}")) throw new IllegalArgumentException("Invalid fund code");
        }
        clear();
        targets.addAll(validated);
        active = true;
        touch(now);
    }

    public boolean active() { return active; }
    public void touch(long now) { lastActivity = now; }
    public boolean idle(long now) { return now - lastActivity >= IDLE_MS; }

    public Set<String> targets() { return Collections.unmodifiableSet(targets); }
    public List<Balance> balances() { return new ArrayList<>(balances.values()); }
    public List<Fund> previews() { return new ArrayList<>(previews.values()); }
    public Set<CaptureResult.Flag> flags() { return Collections.unmodifiableSet(flags); }

    public void accept(CaptureResult result) {
        if (!active) return;
        flags.clear();
        flags.addAll(result.flags());
        Balance balance = result.balance();
        if (balance != null) {
            Balance old = balances.get(balance.source());
            if (old == null || !old.detail() || balance.detail()) balances.put(balance.source(), balance);
        }
        for (Fund card : result.funds()) {
            if (targets.contains(card.code())) previews.put(card.source().name() + ":" + card.code(), card);
        }
    }

    public void clear() {
        active = false;
        lastActivity = 0;
        targets.clear();
        balances.clear();
        previews.clear();
        flags.clear();
    }
}
