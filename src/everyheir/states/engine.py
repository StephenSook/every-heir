"""Settle one state's tracts in an isolated graph, using exact fractions throughout."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any, Never

import relate

from everyheir.cypher import PREVIEW, query
from everyheir.engine import (
    DESCENDANTS,
    SPOUSE_ALONE,
    SPOUSE_WITH_DESCENDANTS,
    DateRange,
    Graph,
    Kin,
    LeftOut,
    PlannedShare,
    Reason,
    Refusal,
    Refused,
    Settlement,
    check_family,
    live_lines,
    plan_shares,
)
from everyheir.rules import RuleBook as GraphRules
from everyheir.rules import RuleEra
from everyheir.states.rules import RuleBook
from everyheir.states.schema import apply_state_ontology


@cache
def state_query(name: str) -> str:
    return (Path(__file__).with_name("cypher") / f"{name}.cypher").read_text(encoding="utf-8")


def child_branches(descendants: list[Kin]) -> dict[str, list[Kin]]:
    children: dict[str, list[Kin]] = {}
    for person in descendants:
        children.setdefault(person.parent or "", []).append(person)
    return children


def by_representation(decedent: str, descendants: list[Kin]) -> list[PlannedShare]:
    """Pool the shares of deceased branches before going down a generation."""
    children = child_branches(descendants)
    generation = live_lines(decedent, children)
    remainder = Fraction(1)
    plan: list[PlannedShare] = []
    while generation:
        part = remainder / len(generation)
        next_generation: list[Kin] = []
        for person in generation:
            if person.status == "survives":
                plan.append(PlannedShare(person.id, part, DESCENDANTS))
                remainder -= part
            else:
                next_generation.extend(live_lines(person.id, children))
        generation = next_generation
    return plan


def by_branch_representation(
    parent: str,
    children: dict[str, list[Kin]],
    amount: Fraction,
    *,
    nearest_each_branch: bool = True,
) -> list[PlannedShare]:
    """Split at the nearest surviving degree and keep dead heirs' shares in their branches."""
    plan: list[PlannedShare] = []

    def give(parent: str, amount: Fraction, *, start_at_nearest: bool) -> None:
        lines = live_lines(parent, children)
        while start_at_nearest and lines and not any(k.status == "survives" for k in lines):
            lines = [k for line in lines for k in live_lines(line.id, children)]
        for kin in lines:
            part = amount / len(lines)
            if kin.status == "survives":
                plan.append(PlannedShare(kin.id, part, DESCENDANTS))
            else:
                give(kin.id, part, start_at_nearest=nearest_each_branch)

    give(parent, amount, start_at_nearest=True)
    return plan


class StateGraph(Graph):
    """One family, with every tract and every settlement in the same jurisdiction."""

    def __init__(
        self, db: Any, book: GraphRules, development: bool = False, *, jurisdiction: str
    ) -> None:
        super().__init__(db, book, development)
        self.jurisdiction = jurisdiction

    @classmethod
    def new_for_state(
        cls, jurisdiction: str, book: RuleBook, development: bool = False
    ) -> StateGraph:
        if jurisdiction != "GA" and jurisdiction not in book.state_eras:
            raise ValueError(f"no state graph for {jurisdiction!r}")
        # A Georgia survivorship rule can only match a Georgia tract.
        local_rules = GraphRules(
            eras=book.eras_for(jurisdiction),
            sha256=book.sha256_for(jurisdiction),
            survivorship=book.survivorship if jurisdiction == "GA" else (),
        )
        db = relate.Database(":memory:", preview=PREVIEW)
        try:
            graph = cls(db, local_rules, development, jurisdiction=jurisdiction)
            graph.applied = apply_state_ontology(db, jurisdiction)
            for era in local_rules.eras:
                graph._load_era(era)
                graph.query(state_query("set_rule_state"), id=era.id, state=jurisdiction)
            for rule in local_rules.survivorship:
                graph._load_survivorship(rule)
            graph.query(query("quote_text_index"))
            return graph
        except BaseException:
            db.close()
            raise

    def settle_baseline(self, decedent: str) -> Never:
        raise NotImplementedError("the comparison baseline uses the Georgia court records")

    def what_if(self, **options: Any) -> Never:
        raise NotImplementedError("what-if scenarios are available only on the Georgia graph")

    def left_out(self, decedent: str) -> list[LeftOut]:
        if self.jurisdiction == "GA":
            return super().left_out(decedent)
        raise NotImplementedError("the left-out explanation query describes Georgia rules")

    def edit(self, change: dict[str, Any]) -> Never:
        raise NotImplementedError("rebuild the state graph from the edited family record")

    @contextmanager
    def _fact_transaction(self) -> Iterator[None]:
        """A fact and its state-specific evidence enter the graph together."""
        if self.db.transaction_active():
            yield
            return
        self.db.begin_transaction()
        try:
            yield
            self.db.commit_transaction()
        except BaseException:
            if self.db.transaction_active():
                self.db.rollback_transaction()
            raise

    def add_person(
        self,
        id: str,
        name: str,
        *,
        born: DateRange | None = None,
        died: DateRange | None = None,
        alive_on: date | None = None,
        sex: str | None = None,
        spouse_election: str | None = None,
        descendants_complete: bool | None = None,
        special_rights_resolved: bool | None = None,
        alabama_parents_complete: bool | None = None,
        alabama_survival_confirmed: bool | None = None,
    ) -> None:
        if descendants_complete is not None and not isinstance(descendants_complete, bool):
            raise Refused("bad_value", "descendants_complete must be true or false when given")
        if special_rights_resolved is not None and not isinstance(special_rights_resolved, bool):
            raise Refused("bad_value", "special_rights_resolved must be true or false when given")
        alabama_facts = (alabama_parents_complete, alabama_survival_confirmed)
        if any(fact is not None for fact in alabama_facts) and (
            self.jurisdiction != "AL"
            or any(fact is not None and not isinstance(fact, bool) for fact in alabama_facts)
        ):
            raise Refused("bad_value", "Alabama parent and survival facts must be booleans")
        with self._fact_transaction():
            super().add_person(
                id,
                name,
                born=born,
                died=died,
                alive_on=alive_on,
                sex=sex,
                spouse_election=spouse_election,
            )
            if descendants_complete is not None:
                self.query(
                    state_query("set_descendants_complete"),
                    person=id,
                    complete=descendants_complete,
                )
            if special_rights_resolved is not None:
                self.query(
                    state_query("set_special_rights_resolved"),
                    person=id,
                    resolved=special_rights_resolved,
                )
            if alabama_parents_complete is not None or alabama_survival_confirmed is not None:
                self.query(
                    state_query("set_alabama_person_evidence"),
                    person=id,
                    parents_complete=alabama_parents_complete,
                    survival_confirmed=alabama_survival_confirmed,
                )

    def add_holding(
        self,
        person: str,
        tract: str,
        tract_name: str,
        num: int,
        den: int,
        *,
        homestead: dict[str, bool] | None = None,
    ) -> None:
        facts = {} if homestead is None else homestead
        if not isinstance(facts, dict) or any(
            not isinstance(k, str) or not isinstance(v, bool) for k, v in facts.items()
        ):
            raise Refused("bad_value", "homestead must map each person's id to true or false")
        if facts and self.jurisdiction != "FL":
            raise Refused("bad_value", "homestead evidence is only supported for Florida")
        if self.query(query("count_people"), ids=list(facts))[0]["n"] != len(facts):
            raise Refused("unknown_person", "the homestead evidence names an unknown person")
        yes = sorted(k for k, v in facts.items() if v)
        no = sorted(k for k, v in facts.items() if not v)
        with self._fact_transaction():
            existing = self.query(state_query("tract_facts"), tract=tract)
            if existing and (yes, no) != (existing[0]["yes"] or [], existing[0]["no"] or []):
                raise Refused("bad_value", f"holdings on {tract} give different homestead evidence")
            super().add_holding(person, tract, tract_name, num, den)
            self.query(
                state_query("set_tract_facts"), tract=tract, state=self.jurisdiction, yes=yes, no=no
            )

    @staticmethod
    def _homestead(person: str, row: dict[str, Any]) -> Reason | None:
        if person in (row["yes"] or []):
            return Reason("fl_homestead", f"{row['tract']} was {person}'s homestead")
        if person not in (row["no"] or []):
            return Reason(
                "fl_homestead_unknown",
                f"the record does not say if {row['tract']} was {person}'s homestead",
            )
        return None

    def _survival(
        self, context: dict[str, Any], spouses: list[Kin], descendants: list[Kin]
    ) -> Reason | None:
        for person in spouses + descendants:
            if person.parent and person.status == "born_after":
                return Reason(
                    "state_heir_class_unmodeled",
                    f"{person.name} was born after {context['name']} died; "
                    f"this worksheet has no {self.jurisdiction} rule for that case",
                )
            if person.status == "simultaneous":
                return Reason(
                    "state_survivorship_unconfirmed",
                    f"the record cannot order the deaths of {person.name} and {context['name']}",
                )
            if person.status != "survives":
                continue
            (dates,) = self.query(query("person_dates"), id=person.id)
            if person.parent and not dates["born_to"]:
                return Reason("birth_unclear", f"{person.name}'s birth date is unrecorded")
            if self.jurisdiction == "AL" and not self._al_survival_confirmed(context, dates):
                return Reason(
                    "state_survivorship_unconfirmed",
                    f"the record does not establish five days of survival under Ala. Code"
                    f" § 43-8-43 for {person.name} after {context['name']}'s death",
                )
            if self.jurisdiction in {"NY", "NC", "SC", "TX", "VA"}:
                last_alive = max(d for d in (dates["alive_on"], dates["died_from"]) if d)
                # Dates lack times and a local day can lose an hour. Seven calendar dates
                # apart establishes at least 120 hours. Refuse a closer call without
                # attempting to adjudicate each state's exceptions.
                if (last_alive - context["died_to"]).days < 7:
                    return Reason(
                        "state_survivorship_unconfirmed",
                        f"the recorded dates do not establish 120 hours of survival for"
                        f" {person.name} after {context['name']}'s death",
                    )
        return None

    @staticmethod
    def _al_survival_confirmed(context: dict[str, Any], dates: dict[str, Any]) -> bool:
        # The estate confirmation covers the legal holiday count. The dates must also
        # span five weekdays at a minimum, starting on the day after the latest death date.
        last_alive: date | None = max(
            (day for day in (dates["alive_on"], dates["died_from"]) if day is not None),
            default=None,
        )
        if context["alabama_survival_confirmed"] is not True or last_alive is None:
            return False
        death: date = context["died_to"]
        if last_alive <= death:
            return False
        weeks, days = divmod((last_alive - death).days, 7)
        weekdays = weeks * 5 + sum((death.weekday() + i) % 7 < 5 for i in range(1, days + 1))
        return weekdays >= 5

    def _fl_spouse_quote(self, context: dict[str, Any], spouse: Kin) -> str | Reason:
        if reason := self._descent_too_deep(spouse.id, spouse.name):
            return reason
        rows = self.query(state_query("fl_descendants"), decedent=context["id"], spouse=spouse.id)
        unknown = Reason(
            "fl_descendants_unconfirmed",
            "the record does not establish the descendant facts needed for Fla. Stat. 732.102",
        )
        if not rows or not rows[0]["spouse_complete"]:
            return unknown
        first, last = context["died_from"], context["died_to"]
        nonshared_spouse = False
        uncertain = False
        spouse_line_uncertain = False
        for row in rows:
            if row["of_decedent"] and row["of_spouse"]:
                continue
            born = row["born_to"] is not None and row["born_to"] < first
            survives = born and any(
                d is not None and d > last for d in (row["alive_on"], row["died_from"])
            )
            if row["of_decedent"]:
                if survives:
                    return "spouse-nonshared-decedent"
                if row["died_to"] is None or row["died_to"] >= first:
                    uncertain = True
            elif survives:
                nonshared_spouse = True
            else:
                # Do not choose between subsections (2) and (4) on the strength of a
                # spouse-only descendant whose status at this death has not been established.
                spouse_line_uncertain = True
        if uncertain or not rows[0]["decedent_complete"]:
            return unknown
        if nonshared_spouse:
            # One surviving descendant of the spouse alone meets subsection (4). Other
            # spouse-only descendants, such as that descendant's deceased parent, cannot undo it.
            return "spouse-nonshared-spouse"
        return unknown if spouse_line_uncertain else SPOUSE_WITH_DESCENDANTS

    def _plan(
        self, context: dict[str, Any], era: RuleEra, spouse: Kin | None, descendants: list[Kin]
    ) -> list[PlannedShare] | Reason:
        person = context["id"]
        if self.jurisdiction == "NC":
            return self._nc_plan(context, spouse, descendants)
        if self.jurisdiction == "SC":
            return self._sc_plan(context, spouse, descendants)
        if self.jurisdiction == "TX":
            return self._tx_plan(context, spouse, descendants)
        if self.jurisdiction == "VA":
            return self._va_plan(context, spouse, descendants)
        if self.jurisdiction == "AL":
            return self._al_plan(context, spouse, descendants)
        if self.jurisdiction == "NY" and spouse is not None:
            # EPTL 5-1.2 can bar a spouse, for example after a divorce, a final separation
            # judgment against them, abandonment or a failure to support. Unanswered, the record
            # doesn't say who takes. A No (something changes the usual shares) leaves no surviving
            # spouse under 4-1.1, so the estate passes as if none survived.
            if context["special_rights_resolved"] is None:
                return Reason(
                    "state_special_rights_unresolved",
                    "New York spousal disqualification (EPTL 5-1.2)",
                )
            if context["special_rights_resolved"] is False:
                spouse = None
        if not any(k.status == "survives" for k in descendants):
            if spouse is None:
                return Reason("state_heir_class_unmodeled", "no spouse or descendant survived")
            return [PlannedShare(spouse.id, Fraction(1), SPOUSE_ALONE)]
        if self.jurisdiction == "NY":
            if spouse:
                return Reason(
                    "ny_estate_value_required",
                    "the spouse's dollar entitlement cannot be divided into land shares",
                )
            return by_representation(person, descendants)
        # Without a spouse this is the per-stirpes portion of the existing exact planner.
        descendants_only = plan_shares(era, person, None, descendants)
        if spouse is None:
            return descendants_only
        clause = self._fl_spouse_quote(context, spouse)
        if isinstance(clause, Reason):
            return clause
        if clause == SPOUSE_WITH_DESCENDANTS:
            return [PlannedShare(spouse.id, Fraction(1), clause)]
        return [PlannedShare(spouse.id, Fraction(1, 2), clause)] + [
            PlannedShare(p.heir, p.share / 2, p.quote_id) for p in descendants_only
        ]

    @staticmethod
    def _nc_plan(
        context: dict[str, Any], spouse: Kin | None, descendants: list[Kin]
    ) -> list[PlannedShare] | Reason:
        if spouse and context["special_rights_resolved"] is not True:
            return Reason("state_special_rights_unresolved", "North Carolina spousal rights")
        decedent = context["id"]
        lines = live_lines(decedent, child_branches(descendants))
        if not lines:
            return Reason("state_heir_class_unmodeled", "North Carolina requires parent facts")
        multiple = len(lines) > 1
        quote = "descendants-multiple-lines" if multiple else DESCENDANTS
        plan = []
        balance = Fraction(1)
        if spouse:
            part = Fraction(1, 3) if multiple else Fraction(1, 2)
            clause = "spouse-multiple-lines" if multiple else SPOUSE_WITH_DESCENDANTS
            plan.append(PlannedShare(spouse.id, part, clause))
            balance -= part
        return plan + [
            replace(p, share=p.share * balance, quote_id=quote)
            for p in by_representation(decedent, descendants)
        ]

    @staticmethod
    def _sc_plan(
        context: dict[str, Any], spouse: Kin | None, descendants: list[Kin]
    ) -> list[PlannedShare] | Reason:
        if not spouse and not any(k.status == "survives" for k in descendants):
            return Reason("state_heir_class_unmodeled", "South Carolina requires parent facts")
        if context["special_rights_resolved"] is not True or context["election"] in {
            "child_part",
            "dower",
        }:
            return Reason(
                "sc_ordinary_shares_unconfirmed",
                f"the estate record does not establish ordinary outright shares for"
                f" {context['name']}'s South Carolina land",
            )
        children = child_branches(descendants)
        if spouse is None:
            return by_branch_representation(context["id"], children, Fraction(1))
        plan = by_branch_representation(context["id"], children, Fraction(1, 2))
        if not plan:
            return [PlannedShare(spouse.id, Fraction(1), SPOUSE_ALONE)]
        return [PlannedShare(spouse.id, Fraction(1, 2), SPOUSE_WITH_DESCENDANTS), *plan]

    @staticmethod
    def _tx_plan(
        context: dict[str, Any], spouse: Kin | None, descendants: list[Kin]
    ) -> list[PlannedShare] | Reason:
        has_descendants = any(k.status == "survives" for k in descendants)
        if not spouse and not has_descendants:
            return Reason("state_heir_class_unmodeled", "Tex. Est. Code § 201.001(c)-(h)")
        if context["special_rights_resolved"] is not True or context["election"] in {
            "child_part",
            "dower",
        }:
            return Reason(
                "tx_ordinary_shares_unconfirmed",
                f"the estate record does not establish ordinary outright shares for"
                f" {context['name']}'s Texas land",
            )
        if spouse and has_descendants:
            return Reason(
                "tx_life_estate_possible",
                "Tex. Est. Code § 201.002(b)(3) may give the spouse a life estate in separate land."
                " Community land follows § 201.003.",
            )
        if spouse:
            return Reason(
                "tx_property_class_required",
                "Tex. Est. Code §§ 201.002(c)-(d) and 201.003(b)(1) can give different shares",
            )
        return by_branch_representation(context["id"], child_branches(descendants), Fraction(1))

    def _has_nonshared_descendant(
        self, context: dict[str, Any], spouse: Kin, unconfirmed: Reason
    ) -> bool | Reason:
        if reason := self._descent_too_deep(spouse.id, spouse.name):
            return reason
        rows = self.query(
            state_query("va_nonshared_descendants"), decedent=context["id"], spouse=spouse.id
        )
        if not rows:
            return False
        if rows[0]["spouse_complete"] is True:
            for row in rows:
                if row["born_to"] is None or row["born_to"] >= context["died_from"]:
                    continue
                if self.jurisdiction == "AL":
                    if self._al_survival_confirmed(context, row):
                        return True
                    continue
                last_alive = max(
                    (d for d in (row["alive_on"], row["died_from"]) if d is not None),
                    default=None,
                )
                if last_alive is not None and (last_alive - context["died_to"]).days >= 7:
                    return True
        return unconfirmed

    def _va_plan(
        self, context: dict[str, Any], spouse: Kin | None, descendants: list[Kin]
    ) -> list[PlannedShare] | Reason:
        if not spouse and not any(k.status == "survives" for k in descendants):
            return Reason("state_heir_class_unmodeled", "Va. Code § 64.2-200(A)(3)-(5), (B)-(C)")
        if context["special_rights_resolved"] is not True or context["election"] in {
            "child_part",
            "dower",
        }:
            return Reason(
                "va_ordinary_shares_unconfirmed",
                f"the estate record does not establish ordinary outright shares for"
                f" {context['name']}'s Virginia land",
            )
        children = child_branches(descendants)
        decedent = context["id"]
        if spouse is None:
            return by_branch_representation(
                decedent, children, Fraction(1), nearest_each_branch=False
            )
        nonshared = self._has_nonshared_descendant(
            context,
            spouse,
            Reason(
                "va_descendants_unconfirmed",
                "the record does not establish whether a qualifying descendant of"
                f" {context['name']} is outside {spouse.name}'s line under"
                " Va. Code § 64.2-200(A)(1)",
            ),
        )
        if isinstance(nonshared, Reason):
            return nonshared
        if not nonshared:
            return [PlannedShare(spouse.id, Fraction(1), SPOUSE_ALONE)]
        plan = by_branch_representation(
            decedent, children, Fraction(2, 3), nearest_each_branch=False
        )
        return [PlannedShare(spouse.id, Fraction(1, 3), SPOUSE_WITH_DESCENDANTS)] + [
            replace(share, quote_id="descendants-with-spouse") for share in plan
        ]

    def _al_plan(
        self, context: dict[str, Any], spouse: Kin | None, descendants: list[Kin]
    ) -> list[PlannedShare] | Reason:
        has_descendants = any(k.status == "survives" for k in descendants)
        if not spouse and not has_descendants:
            return Reason("state_heir_class_unmodeled", "Ala. Code § 43-8-42(2)-(4)")
        if context["special_rights_resolved"] is not True or context["election"] in {
            "child_part",
            "dower",
        }:
            return Reason(
                "al_ordinary_shares_unconfirmed",
                f"the estate record does not establish ordinary outright shares for"
                f" {context['name']}'s Alabama land",
            )
        decedent = context["id"]
        if spouse is None:
            return by_branch_representation(decedent, child_branches(descendants), Fraction(1))
        if not has_descendants:
            return self._al_spouse_without_descendants(context, spouse)
        nonshared = self._has_nonshared_descendant(
            context,
            spouse,
            Reason(
                "al_descendants_unconfirmed",
                f"the record does not establish whether {context['name']} has surviving issue"
                f" outside {spouse.name}'s line under Ala. Code § 43-8-41(3)-(4)",
            ),
        )
        if isinstance(nonshared, Reason):
            return nonshared
        if not nonshared:
            return Reason(
                "al_estate_value_required",
                "Ala. Code § 43-8-41(3) gives the spouse a dollar amount plus a fraction",
            )
        return [
            PlannedShare(spouse.id, Fraction(1, 2), SPOUSE_WITH_DESCENDANTS),
            *by_branch_representation(decedent, child_branches(descendants), Fraction(1, 2)),
        ]

    def _al_spouse_without_descendants(
        self, context: dict[str, Any], spouse: Kin
    ) -> list[PlannedShare] | Reason:
        parents = self.query(state_query("alabama_parents"), person=context["id"])
        possible_survivors = [
            parent
            for parent in parents
            if parent["died_to"] is None or parent["died_to"] >= context["died_from"]
        ]
        for parent in possible_survivors:
            if self._al_survival_confirmed(context, parent):
                return Reason(
                    "al_estate_value_required",
                    "Ala. Code § 43-8-41(2) gives the spouse a dollar amount plus a fraction",
                )
        if possible_survivors:
            return Reason(
                "state_survivorship_unconfirmed",
                f"the record does not establish whether a parent of {context['name']}"
                " survived for five days under Ala. Code § 43-8-43",
            )
        if context["alabama_parents_complete"] is not True:
            return Reason(
                "al_parents_unconfirmed",
                f"the record does not account for every eligible parent of {context['name']}"
                " under Ala. Code § 43-8-41(1)-(2)",
            )
        return [PlannedShare(spouse.id, Fraction(1), SPOUSE_ALONE)]

    def _settle(self, x: str) -> Settlement | Refusal:
        if self.jurisdiction == "GA":
            result = super()._settle(x)
            if isinstance(result, Settlement):
                self.query(state_query("set_share_state"), person=x, state="GA")
            return result
        rows = self.query(query("death_context"), x=x)
        if not rows:
            raise KeyError(x)
        ctx = rows[0]
        if ctx["died_from"] is None:
            return Refusal(x, (Reason("no_death_date", f"{ctx['name']} has no death date"),))
        if ctx["settled"]:
            return Refusal(x, (Reason("already_settled", f"{ctx['name']}'s death is settled"),))
        if not self.book.covering(ctx["died_from"], ctx["died_to"]):
            return Refusal(
                x,
                (
                    Reason(
                        "state_era_unavailable",
                        f"no dated {self.jurisdiction} rule covers the full"
                        f" death interval {ctx['died_from']} to {ctx['died_to']}",
                    ),
                ),
            )
        era = self._era_for(ctx)
        if isinstance(era, Reason):
            return Refusal(x, (era,))
        tracts = self.query(state_query("held_tracts"), person=x)
        if not tracts:
            return Refusal(x, (Reason("bad_value", f"{ctx['name']} holds no tract in this state"),))
        if self.jurisdiction == "FL":
            for row in tracts:
                if reason := self._homestead(x, row):
                    return Refusal(x, (reason,))
        (evidence,) = self.query(state_query("person_evidence"), person=x)
        ctx["special_rights_resolved"] = evidence["special_rights_resolved"]
        if self.jurisdiction == "AL":
            (alabama_evidence,) = self.query(state_query("alabama_person_evidence"), person=x)
            ctx.update(alabama_evidence)
        if evidence["complete"] is not True:
            return Refusal(
                x,
                (
                    Reason(
                        "state_descendants_incomplete",
                        f"the record does not confirm a complete list of"
                        f" {ctx['name']}'s descendants",
                    ),
                ),
            )
        if reason := self._descent_too_deep(x, ctx["name"]):
            return Refusal(x, (reason,))
        spouses = [
            Kin(
                r["id"],
                r["name"],
                r["status"],
                born=(r["born_from"], r["born_to"]) if r["born_from"] else None,
            )
            for r in self.query(query("spouses"), x=x)
        ]
        descendants = [
            Kin(r["id"], r["name"], r["status"], parent=r["parent"], depth=r["depth"])
            for r in self.query(query("descendants"), x=x)
        ]
        if reason := self._survival(ctx, spouses, descendants):
            return Refusal(x, (reason,))
        spouse, reasons = check_family(era, ctx["name"], None, spouses, descendants, x)
        # Georgia's nearest-degree limitation is jurisdiction-specific. The state planner
        # below handles both an empty line and a line with no living first-generation child.
        problems = tuple(
            r for r in reasons if r.code not in {"no_heirs_in_scope", "all_children_predeceased"}
        )
        if problems:
            return Refusal(x, problems)
        planned = self._plan(ctx, era, spouse, descendants)
        if isinstance(planned, Reason):
            return Refusal(x, (planned,))
        names = {k.id: k.name for k in spouses + descendants}
        quotes = {q.id: q for q in era.quotes}
        if any(p.quote_id not in quotes for p in planned):
            return Refusal(x, (Reason("unverified_era", f"{era.id} lacks a required quote"),))
        assumptions = ["The surviving family and marriages are taken as entered."]
        if any(
            p.quote_id in {DESCENDANTS, "descendants-multiple-lines", "descendants-with-spouse"}
            for p in planned
        ):
            if self.jurisdiction == "TX":
                method = quotes["per-capita"]
                assumptions.append(f'{method.cite}: "{method.text}" ({method.url})')
            method = quotes["representation"]
            assumptions.append(f'{method.cite}: "{method.text}" ({method.url})')
        result = self._finish(x, ctx["name"], era, planned, names, assumptions, era.person_checked)
        if isinstance(result, Settlement):
            self.query(state_query("set_share_state"), person=x, state=self.jurisdiction)
            if self.jurisdiction == "FL":
                for row in self.query(state_query("fl_settled_homesteads"), person=x):
                    if reason := self._homestead(row["person"], row):
                        return Refusal(x, (reason,))
        return result
