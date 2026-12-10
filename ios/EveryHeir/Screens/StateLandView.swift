import EveryHeirCore
import SwiftUI

/// The land in each state on a date, as the page's StateLand shows it: each tract under its
/// state, each owner with the share and the statute line it rests on, the lines that say how a
/// descendants' share divides, and a stop card naming the missing fact where a state's shares
/// stop. "Check date" works the family out again on another date.
struct StateLandView: View {
    let family: StateWorksheet.Family
    /// The worked example's reason for each state's shares; nil for a family the person entered.
    let worked: String?
    @State var sheet: StateWorksheet.Sheet
    @State private var asOf: String
    @State private var error = ""
    @State private var busy = false
    @FocusState private var typing: Bool
    private static let refusals = try? Refusals.load()

    init(family: StateWorksheet.Family, sheet: StateWorksheet.Sheet, worked: String? = nil) {
        self.family = family
        self.worked = worked
        _sheet = State(initialValue: sheet)
        _asOf = State(initialValue: sheet.asOf)
    }

    static let workedTitle = "Georgia and Florida worked example"
    static let ownTitle = "Your land shares"
    static let workedLine = "This worked example uses a family made for the calculation. It has no court case."
    static let lawLine = "Land follows the law of its state. Not legal advice."

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Space.s4) {
                Text(worked == nil ? Self.ownTitle : Self.workedTitle)
                    .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                    .foregroundStyle(Palette.ink)
                    .accessibilityAddTraits(.isHeader)
                    .accessibilityIdentifier("state-land-title")
                if let worked {
                    Text(Self.workedLine).font(Typeface.body()).foregroundStyle(Palette.quiet)
                    Text(worked).font(Typeface.body()).foregroundStyle(Palette.quiet)
                        .accessibilityIdentifier("state-worked-basis")
                }
                Text(Self.lawLine).font(Typeface.body()).foregroundStyle(Palette.quiet)
                dateRow
                if !error.isEmpty {
                    Text(error).font(Typeface.body()).foregroundStyle(Palette.stop)
                        .accessibilityIdentifier("state-date-error")
                }
                Text("Shares on \(sheet.asOf)")
                    .font(Typeface.mono(TypeSize.label))
                    .foregroundStyle(Palette.ink)
                    .accessibilityIdentifier("state-as-of")
                ForEach(sheet.tracts) { tract in tractView(tract) }
            }
            .padding(Space.gutter)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(Palette.paper.ignoresSafeArea())
        .navigationTitle(worked == nil ? "Your land" : "Worked example")
        .navigationBarTitleDisplayMode(.inline)
    }

    private var dateRow: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            MicroLabel(text: "Date to check")
            HStack(spacing: Space.s3) {
                TextField("YYYY-MM-DD", text: $asOf)
                    .keyboardType(.numbersAndPunctuation)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .focused($typing)
                    .font(Typeface.body())
                    .padding(.horizontal, Space.s3)
                    .frame(maxWidth: .infinity, minHeight: Space.target, alignment: .leading)
                    .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
                    .accessibilityLabel("Date to check")
                    .accessibilityIdentifier("state-date")
                Button(busy ? "Checking" : "Check date") { check() }
                    .buttonStyle(BlockButtonStyle(fill: Palette.green))
                    .frame(width: 140)
                    .disabled(busy || asOf.isEmpty)
                    .accessibilityIdentifier("state-check-date")
            }
        }
    }

    private func check() {
        typing = false
        busy = true
        error = ""
        let family = family
        let day = asOf.trimmingCharacters(in: .whitespaces)
        Task {
            defer { busy = false }
            do {
                sheet = try await StateWorksheet.read(family, asOf: day)
            } catch let refused as StateWorksheet.Refused {
                error = refused.message
            } catch {
                self.error = "The shares could not be read for that date."
            }
        }
    }

    // MARK: - One tract

    private func tractView(_ tract: StateWorksheet.Tract) -> some View {
        VStack(alignment: .leading, spacing: Space.s3) {
            MicroLabel(text: StateWorksheet.name(of: tract.state))
            Text(tract.name)
                .font(Typeface.display(TypeSize.d3, relativeTo: .title2))
                .foregroundStyle(Palette.ink)
                .accessibilityAddTraits(.isHeader)
            Text(tract.state == "GA" ? "Georgia engine court checks: see Court families." : "Statute-checked. No court cases yet.")
                .font(Typeface.body(14, relativeTo: .footnote))
                .foregroundStyle(Palette.quiet)
            switch tract.result {
            case .stopped(let stop, let entry):
                stopped(stop, state: tract.state, heading: "Shares stopped", entry: entry)
            case .owners(let owners, let methods, let later):
                if owners.isEmpty {
                    Text("No recorded owners.").font(Typeface.body()).foregroundStyle(Palette.ink)
                }
                ForEach(owners) { owner in ownerView(owner, tract: tract.id) }
                if !methods.isEmpty {
                    Text("How the shares divide").font(Typeface.body()).bold().foregroundStyle(Palette.ink)
                        .accessibilityAddTraits(.isHeader)
                    ForEach(methods, id: \.key) { statuteView($0) }
                }
                if let later {
                    stopped(later, state: tract.state, heading: "A later death is not worked out", entry: false)
                }
            }
        }
        .padding(Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
        // A container's identifier would replace its children's, so it keeps them as its own.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("state-tract-\(tract.id)")
    }

    private func ownerView(_ owner: StateWorksheet.Owner, tract: String) -> some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            HStack(alignment: .firstTextBaseline) {
                Text(sheet.name(owner.id)).font(Typeface.body()).bold().foregroundStyle(Palette.ink)
                Spacer()
                FractionText(num: owner.num, den: owner.den, size: TypeSize.body)
            }
            .accessibilityElement(children: .combine)
            .accessibilityValue(owner.share)
            .accessibilityIdentifier("state-owner-\(tract)-\(owner.id)")
            if owner.statutes.isEmpty {
                Text("Original holding.").font(Typeface.body(14, relativeTo: .footnote)).foregroundStyle(Palette.quiet)
            }
            ForEach(owner.statutes, id: \.key) { statuteView($0) }
        }
        .padding(.vertical, Space.s1)
    }

    private func statuteView(_ statute: StateWorksheet.Statute) -> some View {
        VStack(alignment: .leading, spacing: Space.s1) {
            if let url = URL(string: statute.url) {
                Link(statute.cite, destination: url)
                    .font(Typeface.mono(TypeSize.micro))
                    .foregroundStyle(Palette.forest)
                    .accessibilityIdentifier("state-cite-\(statute.key)")
            } else {
                Text(statute.cite).font(Typeface.mono(TypeSize.micro)).foregroundStyle(Palette.forest)
            }
            Text(statute.text)
                .font(Typeface.body(14, relativeTo: .footnote))
                .foregroundStyle(Palette.ink)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(.leading, Space.s3)
        .overlay(alignment: .leading) { Rectangle().fill(Palette.rule).frame(width: 2) }
    }

    private func stopped(_ stop: StateWorksheet.Stop, state: String, heading: String, entry: Bool) -> some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            Text(heading).font(Typeface.body()).bold().foregroundStyle(Palette.stop)
            if entry {
                Text(stop.about.map { "A fact about \($0) could not be entered." } ?? "A fact for this state could not be entered.")
                    .font(Typeface.body()).foregroundStyle(Palette.ink)
            } else if let about = stop.about {
                Text("At \(about)'s death.").font(Typeface.body()).foregroundStyle(Palette.ink)
            }
            ForEach(Array(stop.codes.enumerated()), id: \.offset) { _, code in
                VStack(alignment: .leading, spacing: Space.s1) {
                    Text(Self.reason(code, state: state)).font(Typeface.body()).foregroundStyle(Palette.ink)
                    HStack(spacing: Space.s2) {
                        StopMark()
                        Text(code).font(Typeface.mono(TypeSize.label)).foregroundStyle(Palette.stop)
                    }
                }
            }
        }
        .padding(Space.s3)
        .frame(maxWidth: .infinity, alignment: .leading)
        .overlay(Rectangle().stroke(Palette.stop, lineWidth: 2))
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("state-stop")
    }

    // MARK: - The missing fact, in the page's words (StateLand.tsx `stateReasons`)

    static let usualShares =
        "Check the estate record for rights that could change the shares. Answer the question about the usual land shares on the family form."
    static let reasons: [String: String] = [
        "fl_homestead": "Florida has separate rules for a homestead. Ask a Florida probate lawyer.",
        "fl_homestead_unknown": "Record whether this tract was the person's homestead at death.",
        "fl_descendants_unconfirmed": "Check which children and later generations each spouse has.",
        "ny_estate_value_required":
            "New York uses the value of the estate to find the spouse's share. Ask a New York probate lawyer.",
        "state_descendants_incomplete":
            "Check that the list includes all their children, grandchildren and later generations.",
        "state_era_unavailable": "The state rules here do not cover those death dates.",
        "state_heir_class_unmodeled": "The state rules here do not cover these heirs.",
        "state_survivorship_unconfirmed": "The dates do not show whether a person lived long enough to inherit.",
        "state_special_rights_unresolved": usualShares,
        "sc_ordinary_shares_unconfirmed": usualShares,
        "tx_ordinary_shares_unconfirmed": usualShares,
        "va_ordinary_shares_unconfirmed": usualShares,
        "al_ordinary_shares_unconfirmed": usualShares,
        "al_parents_unconfirmed":
            "Add each parent who could inherit. Enter their dates and link them in Children. Answer the question about the parents on the family form.",
        "birth_unclear": "Check the birth date for each child who could receive a share.",
        "as_of_unclear": "Choose a date before the first possible day of death or on or after the last day.",
    ]

    static func reason(_ code: String, state: String) -> String {
        if state == "AL" && code == "state_survivorship_unconfirmed" {
            return "Check the dates for each surviving heir. Answer the question about living at least five days after the death on the family form."
        }
        if let line = reasons[code] { return line }
        if let reason = refusals?.entry(code)?.reason, !reason.isEmpty { return reason }
        return "The record does not give enough facts to show shares."
    }
}
