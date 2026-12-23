"""Small offline SVG panels. Empty observations remain gaps."""

from html import escape

from .analysis import eligible
from .plan import STAGES
from .score import mean


def panel(path, title, ylabel, labels, series, low=0, high=100):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 420">',
        '<rect width="920" height="420" fill="#fafafa"/>',
        '<g font-family="Helvetica, sans-serif" fill="#173649">',
        f'<text x="55" y="38" font-size="22">{escape(title)}</text>',
        f'<text x="55" y="67" font-size="15">{escape(ylabel)}</text>',
    ]

    def x(i):
        return 105 + 740 * i / max(1, len(labels) - 1)

    def y(v):
        return 348 - 225 * (v - low) / (high - low)

    for i in range(5):
        v = low + i * (high - low) / 4
        svg += [
            f'<path d="M80 {y(v)} h790" stroke="#cbd5db"/>',
            f'<text x="24" y="{y(v) + 5}">{v:g}</text>',
        ]
    for i, label in enumerate(labels):
        svg.append(
            f'<text x="{x(i)}" y="384" text-anchor="middle">{label}</text>'
        )
    for j, (name, values) in enumerate(series.items()):
        colour = ("#006b69", "#ab4220", "#4c52a5")[j]
        svg.append(
            f'<text x="{80 + 265 * j}" y="97" fill="{colour}">{name}</text>'
        )
        shift = 7 * (j - (len(series) - 1) / 2)
        previous = None
        for i, value in enumerate(values):
            if value is None:
                previous = None
                continue
            point = f"{x(i) + shift} {y(value)}"
            if previous:
                svg.append(
                    f'<path d="M{previous} L{point}" stroke="{colour}" stroke-width="3"/>'
                )
            svg.append(
                f'<circle cx="{x(i) + shift}" cy="{y(value)}" r="3.5" fill="{colour}"/>'
            )
            previous = point
    path.write_text("\n".join(svg + ["</g></svg>"]))


def draw(out, arm, rows, summary):
    prefix = "Synthetic · " if rows[0]["synthetic"] else ""

    def plot(name, title, *args):
        panel(out / f"{arm}-{name}.svg", prefix + title + " · " + arm, *args)

    valid = [r for r in rows if eligible(r)]
    main = [r for r in valid if r["template"] == "FLEX2"]
    plot(
        "learning",
        "Matched unchanged segments",
        "Goal reached (%)",
        STAGES,
        {
            load: [
                mean(
                    100 * r["success"]
                    for r in main
                    if r["stage"] == t
                    and r["human_load"] == load
                    and r["probe_id"] == "FLEX0"
                )
                for t in STAGES
            ]
            for load in ("NAV", "DUAL_LOW", "DUAL_HIGH")
        },
    )
    stages = ("early", "late")
    plot(
        "cost",
        "Divided attention",
        "Cost (percentage points)",
        stages,
        {
            "Navigation": [summary["primary_pp"][t]["D_R"][0] for t in stages],
            "Serial recall": [
                summary["memory"][t + "/HIGH"]["accuracy_cost_pp"]
                for t in stages
            ],
        },
        -100,
        100,
    )
    probes = list(summary["probes"])
    plot(
        "flexibility",
        "Change penalty under high load",
        "Matched control minus changed (percentage points)",
        probes,
        {
            t: [
                summary["probes"][p]["contrasts"][t]["D_F"]["H"] for p in probes
            ]
            for t in stages
        },
        -100,
        100,
    )
    plot(
        "anchor",
        "Exploration around the matched anchor",
        "Trials with a scan (%)",
        ["Before", "After"],
        {
            p: [
                mean(
                    100 * (r["windows"][w]["scans"] > 0)
                    for r in main
                    if r["probe_id"] == p and w in r["windows"]
                )
                for w in ("pre", "post")
            ]
            for p in ("FLEX0", "FLEX2")
        },
    )
