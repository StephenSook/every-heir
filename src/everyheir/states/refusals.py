"""Refusals specific to the Python state worksheet."""

WORDING: dict[str, tuple[str, str]] = {
    "al_descendants_unconfirmed": (
        "The record does not establish whether the person who died has surviving issue outside"
        " the spouse's line. This decides whether Alabama uses a dollar amount or a fraction.",
        "Confirm the spouse's full list of descendants, the parent links and the survival facts.",
    ),
    "al_estate_value_required": (
        "Alabama gives the spouse a dollar amount plus part of the balance in this case."
        " The record gives no estate valuation or allocation to this land.",
        "Check the estate valuation and distribution with an Alabama probate lawyer.",
    ),
    "al_ordinary_shares_unconfirmed": (
        "The record does not establish ordinary outright shares for this Alabama land."
        " Title, a homestead or other allowance, an election, an advancement, or the cap"
        " on a spouse's share across states can change what passes.",
        "Check the title and estate records for a life estate, property classification or"
        " other right or adjustment that affects the land.",
    ),
    "al_parents_unconfirmed": (
        "Without surviving issue, an Alabama spouse's share depends on whether a parent survived.",
        "Identify every parent eligible to inherit and confirm whether each died first.",
    ),
    "fl_descendants_unconfirmed": (
        "Florida gives the spouse different shares depending on which descendants each spouse has.",
        "Confirm whether either spouse has descendants who are not the other spouse's descendants.",
    ),
    "fl_homestead": (
        "The tract was this person's Florida homestead. Special rules can give a spouse a life"
        " estate or a share as a tenant in common.",
        "Take the homestead records and any recorded election to a Florida probate lawyer.",
    ),
    "fl_homestead_unknown": (
        "The record does not say whether this Florida tract was this person's homestead.",
        "Record whether the tract was this person's homestead at death.",
    ),
    "ny_estate_value_required": (
        "A New York spouse who survives with issue takes $50,000 and one half of the residue."
        " The record gives no net estate value or allocation to this land.",
        "Take the estate valuation and distribution records to a New York probate lawyer.",
    ),
    "sc_ordinary_shares_unconfirmed": (
        "The record does not establish ordinary outright shares for this South Carolina land."
        " Title, exempt property, an election or another estate right can change what passes.",
        "Check the title and estate records for any life estate, exempt property claim,"
        " homestead right, election or other adjustment that affects the land.",
    ),
    "state_descendants_incomplete": (
        "The record does not confirm that it includes all of this person's descendants.",
        "Confirm the complete list of descendants before working out the shares.",
    ),
    "state_era_unavailable": (
        "The state's dated rules do not cover the full range of this death.",
        "Check the death date. For an uncovered date, obtain the law in force in that state.",
    ),
    "state_heir_class_unmodeled": (
        "The record calls for a class of heirs outside the rules this worksheet covers.",
        "Review this state's statute for that class of heirs.",
    ),
    "state_special_rights_unresolved": (
        "The record does not establish that the tract passes under the ordinary outright shares."
        " A statutory election, allowance or other special right may change what passes.",
        "Check the estate record for any election, life estate, allowance or other right"
        " that affects this tract.",
    ),
    "state_survivorship_unconfirmed": (
        "The record does not establish survival under this state's rules for these deaths.",
        "Check the dates and times of death and the state's survival requirement.",
    ),
    "tx_life_estate_possible": (
        "A surviving spouse and descendants can take a life estate and remainder in separate land."
        " Community land follows a different rule.",
        "Check the land's classification and any life estate and remainder in the estate record.",
    ),
    "tx_ordinary_shares_unconfirmed": (
        "The record does not establish ordinary outright shares for this Texas land."
        " A homestead right, allowance based on property value, advancement, election or other"
        " estate right can change what passes.",
        "Check the title, appraisement and estate records for rights or adjustments that affect"
        " the land.",
    ),
    "tx_property_class_required": (
        "A surviving spouse's Texas land share depends on whether the land is community or"
        " separate property and may depend on surviving relatives.",
        "Check the title and estate records for the land's classification and surviving relatives.",
    ),
    "va_descendants_unconfirmed": (
        "The record does not establish whether a qualifying descendant of the person who died"
        " is outside the surviving spouse's line. That fact changes the Virginia spouse's share.",
        "Confirm the parent links, the spouse's full descendant list and the survival dates.",
    ),
    "va_ordinary_shares_unconfirmed": (
        "The record does not establish outright intestate shares for this Virginia land."
        " Title, community property, a family residence right, a life estate, an allowance,"
        " an election or an advancement may change what passes.",
        "Check the title and estate records for rights or adjustments that affect the land.",
    ),
}
