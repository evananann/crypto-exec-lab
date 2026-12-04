"""Bounded comparisons of verified ledgers in declared clock coordinates."""

MAX_POINTS = 250_000
MAX_COMPARISONS = 5_000_000


def compare(series):
    """Return counts only; never export target values or per-row fingerprints."""
    if sum(len(s["points"]) for s in series) > MAX_POINTS:
        raise ValueError("History overlap point budget exceeded; no truncated audit.")
    pairs, work = [], 0
    for i, left in enumerate(series):
        for right in series[i + 1 :]:
            if (
                left["study_id"] == right["study_id"]
                or left["context"] != right["context"]
                or left["outcome_fingerprint"] == right["outcome_fingerprint"]
            ):
                continue
            a, b = left["points"], right["points"]
            if len(a) > len(b):
                a, b = b, a
            work += len(a)
            if work > MAX_COMPARISONS:
                raise ValueError("History overlap work budget exceeded; no truncated audit.")
            shared = eligible = matched = different = masks = 0
            for stamp, value in a.items():
                if stamp not in b:
                    continue
                shared += 1
                other = b[stamp]
                masks += value[0] != other[0]
                if value[0] and other[0]:
                    eligible += 1
                    matched += value[1] == other[1]
                    different += value[1] != other[1]
            if shared:
                pairs.append(
                    dict(
                        study_ids=[left["study_id"], right["study_id"]],
                        outcome_fingerprints=[
                            left["outcome_fingerprint"], right["outcome_fingerprint"]
                        ],
                        scope="DECLARED_COORDINATE_OVERLAP",
                        shared_calendar_points=shared,
                        jointly_eligible_points=eligible,
                        matching_eligible_targets=matched,
                        differing_eligible_targets=different,
                        eligibility_disagreements=masks,
                        calendar_points=[len(left["points"]), len(right["points"])],
                    )
                )
    return pairs
