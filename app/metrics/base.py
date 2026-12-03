from dataclasses import dataclass, field, asdict

PASS, WARN, FAIL, UNKNOWN = "pass", "warn", "fail", "unknown"


@dataclass
class MetricResult:
    id: str
    name: str
    why_it_matters: str          # business reason, written for a marketer
    how_measured: str            # exact method, so anyone can reproduce the number
    good_vs_bad: str             # what counts as pass / warn / fail
    status: str = UNKNOWN
    score: int | None = None     # 0-100, or None when the metric could not be measured
    weight: int = 0
    summary: str = ""            # one plain sentence
    top_issues: list = field(default_factory=list)   # at most 5 short strings, for the action list
    fix_hint: str = ""           # generic remedy, used by the rule-based action list
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def rate_status(rate: float, warn_floor: float = 60.0, pass_floor: float = 100.0) -> str:
    """Shared rule: 'pass' only at/above pass_floor, 'warn' above warn_floor, else 'fail'."""
    if rate >= pass_floor:
        return PASS
    return WARN if rate >= warn_floor else FAIL


def half_up(value: float) -> int:
    """Round .5 upwards (Python's round() goes to the even number: round(62.5) == 62)."""
    return int(value + 0.5)


def pct(part: int, whole: int) -> int:
    return half_up(100 * part / whole) if whole else 0
