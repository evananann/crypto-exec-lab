# Maker decision-mode attribution

A reproducible **synthetic** accounting example, not an empirical trading result.

The fast-cancel scenario's +4.4 bps versus always-keep contains +2.2 bps from
fallback behavior shared with local. The total increment versus local is only
+0.1 bps; it turns negative under late cancellation. Each mode's contribution
uses all five opportunities and reconciles to both original comparisons.

[Report](run/report.md) · [Machine-readable trace](run/result.json) ·
[Methods and limits](../../docs/MAKER_MODE_ATTRIBUTION.md).

```bash
uv run --frozen python -m research.bot.maker_attribution --published
```

The evidence remains synthetic and the disposition remains do not advance.
