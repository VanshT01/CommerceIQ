"""Render the dbt model lineage (from target/manifest.json) to docs/images/dbt_lineage.png.

    dbt docs generate --project-dir dbt_commerceiq --profiles-dir dbt_commerceiq && python -m scripts.dbt_lineage
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from commerceiq.config import PROJECT_ROOT  # noqa: E402

LAYERS = [("source", "Sources (raw)"), ("staging", "Staging"), ("intermediate", "Intermediate"),
          ("seed", "Seeds"), ("dimensions", "Dimensions"), ("facts", "Facts"), ("marts", "Marts")]
COLORS = {"source": "#AEB6C1", "staging": "#6C8EAD", "intermediate": "#8E7DBE", "seed": "#7A9E7E",
          "dimensions": "#2F7F86", "facts": "#1F3A5F", "marts": "#E0A03A"}
COLUMN = {"source": 0, "seed": 0, "staging": 1, "intermediate": 2, "dimensions": 3, "facts": 3, "marts": 4}


def layer(node: dict) -> str:
    if node["resource_type"] == "source":
        return "source"
    if node["resource_type"] == "seed":
        return "seed"
    for key in ("staging", "intermediate", "dimensions", "facts", "marts"):
        if f"/{key}/" in "/" + node["original_file_path"]:
            return key
    return "marts"


def main() -> None:
    man = json.loads((PROJECT_ROOT / "dbt_commerceiq" / "target" / "manifest.json").read_text())
    nodes = {k: v for k, v in {**man["nodes"], **man["sources"]}.items() if v["resource_type"] in ("model", "seed", "source")}
    for v in nodes.values():
        v["_layer"] = layer(v)
    cols: dict[int, list[str]] = {}
    for k, v in sorted(nodes.items(), key=lambda kv: (kv[1]["_layer"] != "seed", kv[1]["name"])):
        cols.setdefault(COLUMN[v["_layer"]], []).append(k)
    pos = {}
    for c, keys in cols.items():
        for i, k in enumerate(keys):
            pos[k] = (c, -(i - (len(keys) - 1) / 2))
    fig, ax = plt.subplots(figsize=(20, 13))
    for k, v in nodes.items():
        for parent in v.get("depends_on", {}).get("nodes", []):
            if parent in pos:
                (x0, y0), (x1, y1) = pos[parent], pos[k]
                ax.plot([x0 + 0.16, x1 - 0.16], [y0, y1], color="#C9CED6", lw=0.6, zorder=1)
    for k, (x, y) in pos.items():
        v = nodes[k]
        ax.text(x, y, v["name"], ha="center", va="center", fontsize=7.2, color="white", zorder=3,
                bbox=dict(boxstyle="round,pad=0.25", fc=COLORS[v["_layer"]], ec="none"))
    for key, label in LAYERS:
        ax.scatter([], [], color=COLORS[key], label=label, s=80)
    ax.legend(loc="upper center", ncol=7, frameon=False, bbox_to_anchor=(0.5, 1.03))
    ax.set_title("CommerceIQ dbt lineage (generated from manifest.json)", fontsize=14, loc="left", pad=28)
    ax.axis("off")
    out = PROJECT_ROOT / "docs" / "images" / "dbt_lineage.png"
    fig.savefig(out, dpi=130, bbox_inches="tight")
    print(out, len(nodes), "nodes")


if __name__ == "__main__":
    main()
