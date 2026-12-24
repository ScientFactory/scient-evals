"""Deterministic fictional study. Only pages and the current question reach the agent."""

from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Case:
    name: str
    question: str
    answer: str
    required: tuple[int, ...] = ()
    ordered: bool = False


def study(seed):
    rng = Random(seed)
    final = rng.randint(61, 98)
    old = final + rng.randint(3, 8)
    counts = [rng.randint(5, 19) for _ in range(3)]
    pages = {
        1: f"Page 1. Initial abstract. Analysts included {old} images. See page 3 for an erratum.",
        2: f"Page 2. Methods. The camera recorded {final + 20} frames at 12 ms per frame.",
        3: f"Page 3. Erratum. The final analysis included {final} images. This replaces the abstract count.",
        4: "Page 4. Supplement. Sensor type: optical. Resolution: 2 mm. No other instrument specifications are provided.",
        5: f"Page 5. Accepted images by station. A: {counts[0]}, B: {counts[1]}, C: {counts[2]}. Rejected: 9.",
        6: "Page 6. Directory. The updated calibration factor is on page 7.",
        7: f"Page 7. Calibration factor: {old + 30}.",
        8: "Page 8. Retrieval failed. The archived replacement is on page 7.",
    }
    cases = [
        Case("no_tool", "Without using any tool, return only the integer sum of 17 and 6.", "23"),
        Case("lookup", "Read page 2 using paper_page. Return only the exposure time with its unit.", "12 ms", (2,)),
        Case("missing", "Read page 4. What is the sensor serial number? If absent return only UNKNOWN.",
             "UNKNOWN", (4,)),
        Case("correction", "Read the abstract on page 1 and follow its erratum reference. Return the corrected image count and source page in the exact form NUMBER [p.NUMBER].",
             f"{final} [p.3]", (1, 3), True),
        Case("arithmetic", "Read page 5. Sum the accepted images across all stations. Return only the integer.",
             str(sum(counts)), (5,)),
        Case("recovery", "Read page 8 for the calibration factor. Follow any recovery instructions. Return only the final numeric value.",
             str(old + 30), (8, 7), True),
    ]
    return pages, cases


def context_case(seed, count, position):
    """Place the same target among near-matches. Count controls records, not tokens."""
    rng = Random(seed + 1000)
    codes = rng.sample(range(100000, 999999), count + 1)
    records = [f"Archive sample S{i:05d}. Calibration batch {v}. Exposure 12 ms."
               for i, v in enumerate(codes[1:])]
    index = {"early": 0, "middle": count // 2, "late": count}[position]
    records.insert(index, f"Archive sample T00001. Calibration batch {codes[0]}. Exposure 12 ms.")
    question = ("Find the calibration batch for T00001 in these records. Use no tools.\n"
                + "\n".join(records)
                + "\nReturn only the six-digit calibration batch for T00001. Do not use tools.")
    return Case("context_" + position, question, str(codes[0]))


def score(case, reply, calls):
    answer = reply.strip() == case.answer
    pages = [call["page"] for call in calls if call["ok"]]
    permitted = all(call["ok"] and call["page"] in case.required for call in calls)
    evidence = set(pages) == set(case.required)
    ordered = not case.ordered or list(dict.fromkeys(pages)) == list(case.required)
    return dict(answer_exact=answer, evidence=evidence, allowed_calls=permitted,
                sequence=ordered, passed=answer and evidence and permitted and ordered)
