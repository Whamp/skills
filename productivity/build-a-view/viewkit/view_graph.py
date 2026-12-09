"""Dependency graph of a view package: dependents, staleness, assumptions.

Claims depend on claims through depends_on and through each defeater's
answered_by; forecasts depend on claims through forecasts.toml depends_on.
The package works like a build: a claim is stale when a dependency changed
(changed_pass) after the claim was last derived (derived_pass); a forecast is
stale when a dependency changed after the pass of its latest log entry.

CLI:
    python3 view_graph.py dependents <package> <claim-id>
    python3 view_graph.py stale <package>
    python3 view_graph.py assumptions <package>
    python3 view_graph.py interrupt <package>
    python3 view_graph.py unused <package>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from view_package import Claim, ViewPackage, load_view_package

# Returns the claim ids one claim points to along one kind of edge.
ClaimEdges = Callable[[Claim], tuple[str, ...]]


def graph_edges(claim: Claim) -> tuple[str, ...]:
    """Edges of the full dependency graph: depends_on plus answered_by."""
    return claim.graph_dependencies()


def depends_on_edges(claim: Claim) -> tuple[str, ...]:
    """Edges through depends_on only."""
    return claim.depends_on


@dataclass(frozen=True)
class ClaimDependents:
    """Everything that depends on one claim, directly or through other claims."""

    claim_ids: tuple[str, ...]
    forecast_ids: tuple[str, ...]


@dataclass(frozen=True)
class StaleItem:
    """A claim or forecast derived before one of its dependencies changed."""

    kind: str  # "claim" or "forecast"
    item_id: str
    file: str
    dependency_id: str
    dependency_changed_pass: int
    derived_pass: int  # claim derived_pass, or pass of the forecast's latest entry


@dataclass(frozen=True)
class InterruptDecision:
    """Whether the last pass must interrupt the owner, and why."""

    expected: bool
    reasons: tuple[str, ...]


def find_dependency_cycles(claims: Mapping[str, Claim]) -> list[tuple[str, ...]]:
    """Return each cycle of the full dependency graph as the claim ids along it."""
    visiting: set[str] = set()
    done: set[str] = set()
    cycles: list[tuple[str, ...]] = []
    for start in sorted(claims):
        if start in done:
            continue
        path = [start]
        stack: list[Iterator[str]] = [iter(graph_edges(claims[start]))]
        visiting.add(start)
        while stack:
            dependency = next(stack[-1], None)
            if dependency is None:
                stack.pop()
                finished = path.pop()
                visiting.discard(finished)
                done.add(finished)
            elif dependency in visiting:
                cycles.append(tuple(path[path.index(dependency) :]))
            elif dependency in claims and dependency not in done:
                visiting.add(dependency)
                path.append(dependency)
                stack.append(iter(graph_edges(claims[dependency])))
    return cycles


def reachable_claim_ids(
    claims: Mapping[str, Claim], start_ids: Iterable[str], edges: ClaimEdges
) -> set[str]:
    """Return the claims reached from start_ids along edges, start_ids excluded."""
    seen: set[str] = set()
    pending = [
        dependency
        for start in start_ids
        if start in claims
        for dependency in edges(claims[start])
    ]
    while pending:
        current = pending.pop()
        if current in seen or current not in claims:
            continue
        seen.add(current)
        pending.extend(edges(claims[current]))
    return seen


def forecast_reached_claim_ids(package: ViewPackage, edges: ClaimEdges) -> set[str]:
    """Return every claim some forecast reaches through its depends_on and edges."""
    direct = {
        claim_id
        for forecast in package.forecasts.values()
        for claim_id in forecast.depends_on
        if claim_id in package.claims
    }
    return direct | reachable_claim_ids(package.claims, direct, edges)


def is_assumption_load_bearing(package: ViewPackage, claim_id: str) -> bool:
    """True when a conclusion or a forecast reaches the claim through depends_on."""
    if claim_id in forecast_reached_claim_ids(package, depends_on_edges):
        return True
    conclusions = [c.id for c in package.claims.values() if c.kind == "conclusion"]
    return claim_id in reachable_claim_ids(
        package.claims, conclusions, depends_on_edges
    )


def find_claim_dependents(package: ViewPackage, claim_id: str) -> ClaimDependents:
    """Return the claims and forecasts that depend on a claim, transitively."""
    found: set[str] = set()
    pending = [claim_id]
    while pending:
        current = pending.pop()
        for claim in package.claims.values():
            if current in graph_edges(claim) and claim.id not in found:
                found.add(claim.id)
                pending.append(claim.id)
    found.discard(claim_id)
    reached = found | {claim_id}
    forecast_ids = [
        forecast.id
        for forecast in package.forecasts.values()
        if reached.intersection(forecast.depends_on)
    ]
    return ClaimDependents(tuple(sorted(found)), tuple(sorted(forecast_ids)))


def find_stale_items(package: ViewPackage) -> list[StaleItem]:
    """Return every stale claim and forecast with the dependency that made it so."""
    stale: list[StaleItem] = []
    for claim in package.claims.values():
        for dependency_id in graph_edges(claim):
            dependency = package.claims.get(dependency_id)
            if dependency and claim.derived_pass < dependency.changed_pass:
                stale.append(
                    StaleItem(
                        "claim",
                        claim.id,
                        claim.file,
                        dependency.id,
                        dependency.changed_pass,
                        claim.derived_pass,
                    )
                )
    for forecast in package.forecasts.values():
        latest = package.latest_log_entry(forecast.id)
        # A resolved or void forecast is finished: new evidence cannot move it.
        if latest is None or forecast.status != "open":
            continue
        for dependency_id in forecast.depends_on:
            dependency = package.claims.get(dependency_id)
            if dependency and latest.pass_number < dependency.changed_pass:
                stale.append(
                    StaleItem(
                        "forecast",
                        forecast.id,
                        "forecasts.toml",
                        dependency.id,
                        dependency.changed_pass,
                        latest.pass_number,
                    )
                )
    return stale


def describe_stale_item(item: StaleItem) -> str:
    """Return one line saying why an item is stale and how to refresh it."""
    if item.kind == "claim":
        return (
            f"claim {item.item_id} is stale: depends on {item.dependency_id}, "
            f"which changed in pass {item.dependency_changed_pass} after this claim "
            f"was derived in pass {item.derived_pass}; re-derive it and set "
            f"derived_pass = {item.dependency_changed_pass} or later."
        )
    return (
        f"forecast {item.item_id} is stale: depends on {item.dependency_id}, which "
        f"changed in pass {item.dependency_changed_pass} after the latest log "
        f"entry (pass {item.derived_pass}); append a forecast-log.jsonl entry "
        f"for pass {item.dependency_changed_pass} or later."
    )


def is_assumption_vulnerable(claim: Claim) -> bool:
    """An assumption is vulnerable when it has an open defeater."""
    return any(d.status == "open" for d in claim.defeaters)


def reading_meets_trigger(claim: Claim) -> bool:
    """Return True when an assumption's latest reading meets its trigger."""
    trigger, reading = claim.trigger, claim.reading
    if trigger is None or reading is None:
        return False
    if trigger.op == "occurs":
        return reading.value is True
    value = reading.value
    if isinstance(value, bool) or value is None or trigger.value is None:
        return False
    match trigger.op:
        case "<":
            return value < trigger.value
        case "<=":
            return value <= trigger.value
        case ">":
            return value > trigger.value
        case ">=":
            return value >= trigger.value
    return False


def find_fired_triggers(package: ViewPackage, pass_number: int) -> set[str]:
    """Assumptions whose trigger fired in pass N (fired_pass equals N)."""
    return {
        claim.id
        for claim in package.claims.values()
        if claim.kind == "assumption" and claim.fired_pass == pass_number
    }


def scenario_probabilities_at_end_of_pass(
    package: ViewPackage, pass_number: int
) -> dict[str, float] | None:
    """Return the scenario forecast's last logged p with pass <= pass_number."""
    forecast = package.scenario_forecast()
    if forecast is None:
        return None
    entries = [
        entry
        for entry in package.forecast_log
        if entry.forecast == forecast.id and entry.pass_number <= pass_number
    ]
    if not entries or not isinstance(entries[-1].p, dict):
        return None
    return entries[-1].p


def compute_interrupt(package: ViewPackage) -> InterruptDecision | None:
    """Decide whether the last pass must interrupt the owner; None without passes.

    True when it is pass 1; or [interrupt].triggers is true and fired_triggers
    is not empty; or some scenario moved by at least probability_move since the
    end of the last earlier pass whose interrupt was true; or the scenario
    forecast was replaced since that pass.
    """
    if not package.passes or package.view is None:
        return None
    last = package.passes[-1]
    reasons: list[str] = []
    if last.pass_number == 1:
        reasons.append("it is pass 1")
    if package.view.triggers and last.fired_triggers:
        reasons.append(f"triggers fired: {', '.join(last.fired_triggers)}")
    earlier = [p for p in package.passes[:-1] if p.interrupt]
    current = scenario_probabilities_at_end_of_pass(package, last.pass_number)
    if earlier and current is not None:
        reference_pass = earlier[-1].pass_number
        reference = scenario_probabilities_at_end_of_pass(package, reference_pass)
        move = package.view.probability_move
        if reference is None:
            # No earlier entry to compare with: the scenarios were redefined.
            reasons.append(
                f"the scenario forecast was replaced after pass {reference_pass}"
            )
        for scenario, probability in sorted(current.items()):
            before = (reference or {}).get(scenario)
            if before is not None and abs(probability - before) >= move - 1e-9:
                reasons.append(
                    f"scenario {scenario} moved from {before:g} at the end of "
                    f"pass {reference_pass} to {probability:g}"
                )
    return InterruptDecision(bool(reasons), tuple(reasons))


def describe_assumption(package: ViewPackage, claim: Claim) -> str:
    """Return one line: assumption id, vulnerable mark, trigger and reading."""
    trigger = "none"
    if claim.trigger is not None:
        trigger = claim.trigger.op
        if claim.trigger.value is not None:
            trigger += f" {claim.trigger.value:g}"
    reading = "none"
    if claim.reading is not None:
        reading = f"{claim.reading.value} (from {claim.reading.claim})"
    vulnerable = "yes" if is_assumption_vulnerable(claim) else "no"
    load_bearing = "yes" if is_assumption_load_bearing(package, claim.id) else "no"
    met = "yes" if reading_meets_trigger(claim) else "no"
    return (
        f"{claim.id}  vulnerable={vulnerable}  load-bearing={load_bearing}"
        f"  trigger={trigger}  reading={reading}  met={met}"
        f"  fired_pass={claim.fired_pass}  status={claim.status}"
        f"  next_reading={claim.next_reading}"
    )


def find_unused_evidence(package: ViewPackage) -> list[str]:
    """Return evidence claims that nothing in the view rests on, sorted by id.

    Used means: reached from a conclusion or a forecast through depends_on or
    answered_by, named by the base rate, or named as an assumption's reading.
    An unused claim was read and recorded but cannot move any conclusion or
    forecast, so a contradiction of it would change nothing.
    """
    conclusions = [c.id for c in package.claims.values() if c.kind == "conclusion"]
    used = reachable_claim_ids(package.claims, conclusions, graph_edges)
    used |= forecast_reached_claim_ids(package, graph_edges)
    if package.view is not None:
        used |= set(package.view.base_rate.claims)
    used |= {
        claim.reading.claim
        for claim in package.claims.values()
        if claim.kind == "assumption" and claim.reading is not None
    }
    return sorted(
        claim.id
        for claim in package.claims.values()
        if claim.kind == "evidence" and claim.id not in used
    )


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Show dependents, stale items, assumptions and the interrupt "
        "decision of a view package."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    dependents_parser = commands.add_parser(
        "dependents", help="list claims and forecasts that depend on a claim"
    )
    dependents_parser.add_argument("package", type=Path)
    dependents_parser.add_argument("claim_id")
    for name, help_text in (
        ("stale", "list stale claims and forecasts; exit 1 when any"),
        ("assumptions", "list assumptions with vulnerable mark, trigger, reading"),
        ("interrupt", "print whether the last pass must interrupt the owner"),
        ("unused", "list evidence claims that no conclusion or forecast rests on"),
    ):
        commands.add_parser(name, help=help_text).add_argument("package", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the view_graph CLI; return the process exit code."""
    args = _build_argument_parser().parse_args(argv)
    package = load_view_package(args.package)
    if args.command == "dependents":
        if args.claim_id not in package.claims:
            print(f"Unknown claim id: {args.claim_id}", file=sys.stderr)
            return 2
        dependents = find_claim_dependents(package, args.claim_id)
        for claim_id in dependents.claim_ids:
            print(f"claim {claim_id}")
        for forecast_id in dependents.forecast_ids:
            print(f"forecast {forecast_id}")
        return 0
    if args.command == "assumptions":
        for claim in package.claims.values():
            if claim.kind == "assumption":
                print(describe_assumption(package, claim))
        return 0
    if args.command == "interrupt":
        decision = compute_interrupt(package)
        if decision is None:
            print("Cannot decide: passes.jsonl or view.toml is missing or empty.")
            return 2
        print("interrupt: true" if decision.expected else "interrupt: false")
        for reason in decision.reasons:
            print(f"  because {reason}")
        return 0
    if args.command == "unused":
        for claim_id in find_unused_evidence(package):
            print(claim_id)
        return 0
    stale = find_stale_items(package)
    for item in stale:
        print(describe_stale_item(item))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
