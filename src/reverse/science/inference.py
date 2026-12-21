"""Finite alternatives with explicit joint evidence blocks. No automatic calibration."""

import numpy as np
from scipy.special import logsumexp, xlogy


def probabilities(values, n, distribution=False):
    if not isinstance(values, list) or any(type(x) not in (int, float) for x in values):
        raise ValueError("Supply numeric probabilities")
    p = np.asarray(values, float)
    if p.shape != (n,) or not np.isfinite(p).all() or (p < 0).any() or (p > 1).any():
        raise ValueError("One finite probability in [0,1] per alternative required")
    if distribution and abs(p.sum() - 1) > 1e-10:
        raise ValueError("Distribution must sum to one")
    return p


def entropy(p):
    return float(-xlogy(p, p).sum() / np.log(2))


def update(priors: list, blocks: list, origins: dict, independence: str = "") -> dict:
    n = len(priors)
    p = probabilities(priors, n, True)
    if n < 2 or not blocks:
        raise ValueError("Need alternatives and at least one modeled observation")
    if len(blocks) > 1 and not independence.strip():
        raise ValueError("Justify conditional independence or use one joint likelihood")
    seen = set()
    used = set()
    score = np.zeros(n)
    contributions = []
    for block in blocks:
        ids = block["evidence"]
        if not ids or not block["basis"].strip():
            raise ValueError("Document each joint likelihood and evidence")
        if len(set(ids)) != len(ids) or used.intersection(ids):
            raise ValueError("Duplicate evidence")
        sources = set()
        for key in ids:
            if key not in origins:
                raise ValueError("Unavailable evidence")
            sources.update(origins[key])
        if sources & seen:
            raise ValueError("Shared acquisition across blocks. Supply one joint likelihood.")
        seen.update(sources)
        used.update(ids)
        lik = probabilities(block["likelihood"], n)
        with np.errstate(divide="ignore"):
            logs = np.log(lik)
        score += logs
        contributions.append(
            {
                "evidence": ids,
                "log likelihood": [float(x) if np.isfinite(x) else "−∞" for x in logs],
            }
        )

    def normalize(x):
        z = logsumexp(x)
        if not np.isfinite(z):
            raise ValueError("Impossible observation under the stated priors and model")
        return np.exp(x - z).tolist()

    with np.errstate(divide="ignore"):
        post = normalize(np.log(p) + score)
    return {
        "prior": priors,
        "posterior": post,
        "uniform prior sensitivity": normalize(score),
        "contributions": contributions,
        "bits": entropy(post),
    }


def rank_candidates(p: list, candidates: list) -> list:
    p = probabilities(p, len(p), True)
    ranked = []
    for c in candidates:
        labels = c["outcomes"]
        if (
            not c["basis"].strip()
            or len(labels) < 2
            or len(set(labels)) != len(labels)
            or len(c["conditional"]) != len(p)
        ):
            raise ValueError(
                "Document distinct outcomes and P(outcome | hypothesis, existing evidence)"
            )
        matrix = np.array([probabilities(row, len(labels), True) for row in c["conditional"]])
        joint = p[:, None] * matrix
        remaining = sum(
            float(col.sum()) * entropy(col / col.sum()) for col in joint.T if col.sum() > 0
        )
        gain = max(0.0, entropy(p) - remaining)
        cost = c.get("cost")
        if cost is not None and (
            type(cost) not in (float, int) or not np.isfinite(cost) or cost <= 0
        ):
            raise ValueError("Cost must be positive")
        ranked.append(
            {
                "candidate": c["name"],
                "gain_bits": gain,
                "remaining_bits": remaining,
                "bits_per_cost": gain / cost if cost else None,
            }
        )
    return sorted(ranked, key=lambda x: -x["gain_bits"])


def evaluate(model: dict, context: dict) -> dict:
    cases = model["hypotheses"]
    if model.get("mode") == "bayesian" and len(cases) < 2:
        raise ValueError("At least two alternatives required")
    if not cases or len({h["title"].strip() for h in cases}) != len(cases):
        raise ValueError("Supply distinct hypotheses")
    valid = context["origins"]
    excluded = set(model.get("exclude", []))
    if excluded - context["names"].keys():
        raise ValueError("Unknown exclusion")
    result = {
        "alternatives": [],
        "qualitative gaps": context["gaps"],
        "dependencies": context["dependencies"],
    }
    for h in cases:
        if not h["title"].strip() or not h["justification"].strip():
            raise ValueError("Title and justification required")
        for key in (*h["support"], *h["against"], *h["links"]):
            if key not in context["names"]:
                raise ValueError("Unknown case reference")
        yes, no = [
            set(h[k]) & ((valid.keys() | set(context.get("documents", []))) - excluded)
            for k in ("support", "against")
        ]

        def names(keys):
            return [context["names"][k] for k in sorted(keys)]

        result["alternatives"].append(
            {
                "title": h["title"],
                "assumptions": h["assumptions"],
                "description": h["description"],
                "justification": h["justification"],
                "links": names(h["links"]),
                "support": names(yes),
                "against": names(no),
                "withheld": names((set(h["support"]) | set(h["against"])) - yes - no),
                "missing": h["missing"],
                "compatibility": "Conflicting indications"
                if yes and no
                else "Challenged"
                if no
                else "Consistent with cited support"
                if yes
                else "Undetermined",
            }
        )
    if model.get("mode", "qualitative") == "qualitative":
        return result
    try:
        if (
            model["mode"] != "bayesian"
            or not model["exclusive_exhaustive"].strip()
            or not model["prior_basis"].strip()
        ):
            raise ValueError(
                "Document prior basis and mutually exclusive, exhaustive alternatives"
            )
        if len(cases) < 2:
            raise ValueError("Need competing alternatives")
        blocks = []
        for b in model["blocks"]:
            ids = set(b["evidence"])
            if ids <= excluded and ids:
                continue
            if ids & excluded:
                raise ValueError("Partial joint block exclusion requires new likelihoods")
            blocks.append(b)
        stats = update(
            [h["prior"] for h in cases], blocks, valid, model.get("independence", "")
        )
        result["bayesian"] = stats
        result["rankings"] = rank_candidates(stats["posterior"], model.get("candidates", []))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        result["withheld"] = str(exc)
    return result


def feasibility(first: dict, second: dict, spec: dict) -> dict:
    result = {
        "status": "Insufficient information",
        "evidence": sorted(set(first["links"] + second["links"])),
    }

    def finish(status, reason):
        result.update(status=status, reason=reason)
        return result

    if any(
        e["lo"] is None or e["kind"] == "unknown period" for e in (first, second)
    ) or not all(spec.get(k) for k in ("from_location", "to_location", "assumptions")):
        return finish(
            "Insufficient information",
            "Need two timed occurrences, locations and an explicit travel assumption. A gap is not an occurrence.",
        )
    cutoff = spec.get("cutoff")
    if cutoff is not None and any(
        e["available"] is None or e["available"] > cutoff for e in (first, second)
    ):
        return finish(
            "Insufficient information", "Account availability unknown or after cutoff"
        )
    distance = spec.get("distance_m")
    low, high = spec.get("minimum_s"), spec.get("maximum_s")
    if None in (low, high, distance):
        return finish("Insufficient information", "Provide distance and travel bounds")
    if not np.isfinite([distance, low, high]).all() or distance < 0 or not 0 <= low <= high:
        raise ValueError("Check distance and travel limits")
    if spec.get("max_speed_mps") is not None:
        speed = spec["max_speed_mps"]
        if not np.isfinite(speed) or speed <= 0:
            raise ValueError("Invalid maximum speed")
        low = max(low, distance / speed)
    a, b = second["lo"] - first["hi"], second["hi"] - first["lo"]
    reason = f"Possible time difference [{a:g}, {b:g}] s. Allowed [{low:g}, {high:g}] s over {distance:g} m."
    if low > high:
        return finish("Indeterminate", "Travel constraints conflict with each other. " + reason)
    if b < low or a > high:
        return finish("Incompatible under stated assumptions", reason)
    return finish("Compatible" if low <= a and b <= high else "Indeterminate", reason)
