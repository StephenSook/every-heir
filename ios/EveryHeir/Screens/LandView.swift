import EveryHeirCore
import Relate
import SwiftUI

/// The home screen: who owns the tract on the selected death's date.
struct LandView: View {
    @EnvironmentObject private var session: FamilySession
    @State private var adding = false
    @State private var reading = false
    /// The owner the worksheet opens at, from a tap on the bar or the owner list.
    @State private var focusOwner: String?
    @State private var about = false
    @State private var owning = false
    @State private var searching = false
    @State private var choosing = false
    @State private var states = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Space.s4) {
                    EngineCell(line: session.engineLine, verified: session.verified)
                    HStack(alignment: .firstTextBaseline) {
                        Text("EVERY HEIR")
                            .font(Typeface.display(TypeSize.d3, relativeTo: .title2))
                            .foregroundStyle(Palette.green)
                        Spacer(minLength: Space.s3)
                        Button("About") { about = true }
                            .font(Typeface.mono(TypeSize.label))
                            .foregroundStyle(Palette.ink)
                            .underline()
                            .frame(minWidth: Space.target, minHeight: Space.target)
                            .accessibilityIdentifier("open-about")
                    }
                    status
                    if let title = session.familyTitle {
                        Text(title)
                            .font(Typeface.mono(TypeSize.label))
                            .foregroundStyle(Palette.ink)
                            .accessibilityIdentifier("family-title")
                    }
                    let snapshot = session.snapshot
                    let moment = session.moment
                    if let snapshot, let moment {
                        VStack(alignment: .leading, spacing: Space.s2) {
                            MicroLabel(text: snapshot.tractName)
                            Text("As of \(moment.asOf.description), after \(moment.name) died (\(moment.died))")
                                .font(Typeface.body())
                                .foregroundStyle(Palette.ink)
                                .accessibilityIdentifier("as-of")
                        }
                    }
                    if let notice = session.cleanupNotice {
                        Text(notice).font(Typeface.body()).foregroundStyle(Palette.stop)
                            .accessibilityIdentifier("cleanup-notice")
                    }
                    if let snapshot, let moment {
                        if session.isOwn {
                            WillNotice()
                            let notes = snapshot.moments.flatMap {
                                $0.refusalNotes(refusals: session.refusals, typedIn: true)
                            }
                            ForEach(notes, id: \.self) { note in
                                Text(note).font(Typeface.body()).foregroundStyle(Palette.stop)
                            }
                        }
                        let refusal = AsOfRefusal(ranges: moment.unclearRanges, refusals: session.refusals)
                        if !moment.settled && !session.isOwn {
                            // A court family whose deaths the engine did not work out, as the web
                            // shows it: no shares, and each stopped death's card below. An entered
                            // family's stopped death keeps its owners, with the estate unsettled.
                            Text("Shares are not worked out.")
                                .font(Typeface.display(TypeSize.d1))
                                .foregroundStyle(Palette.ink)
                                .accessibilityIdentifier("headline")
                        } else if let refusal {
                            AsOfRefusalView(refusal: refusal)
                        } else {
                            OwnersPanel(tract: snapshot.tract, asOf: moment.asOf.description) { owner in
                                focusOwner = owner
                                reading = true
                            }
                        }
                        if !session.isOwn {
                            ForEach(snapshot.moments.filter { !$0.settled }) { stopped in
                                StoppedDeathView(moment: stopped, refusals: session.refusals)
                            }
                        }
                        stepper(count: snapshot.moments.count)
                        if refusal == nil && (moment.settled || session.isOwn) {
                            Text(Worksheet.limit)
                                .font(Typeface.body(14, relativeTo: .footnote))
                                .foregroundStyle(Palette.quiet)
                                .accessibilityIdentifier("limit-line")
                        }
                        if session.isOwn {
                            Text(Worksheet.deeds)
                                .font(Typeface.body(14, relativeTo: .footnote))
                                .foregroundStyle(Palette.quiet)
                                .accessibilityIdentifier("deeds-line")
                        }
                    }
                    familyActions
                }
                .padding(Space.gutter)
            }
            .background(Palette.paper.ignoresSafeArea())
            .safeAreaInset(edge: .bottom) { actions }
            .toolbar(.hidden, for: .navigationBar)
            .navigationDestination(isPresented: $reading) { WorksheetView(focus: focusOwner) }
            .sheet(isPresented: $adding) { AddRelativeSheet() }
            .sheet(isPresented: $about) { AboutSheet() }
            .sheet(isPresented: $owning) { OwnFamilySheet() }
            .sheet(isPresented: $searching) { LawSearchSheet() }
            .sheet(isPresented: $choosing) { CourtFamiliesSheet() }
            .sheet(isPresented: $states) { StateFamilySheet() }
        }
    }

    @ViewBuilder private var status: some View {
        switch session.stage {
        case .opening:
            Text("Checking this copy of the store").font(Typeface.body()).foregroundStyle(Palette.quiet)
        case .ready(.notVerified(let why)):
            VStack(alignment: .leading, spacing: Space.s1) {
                Text("This copy did not verify").font(Typeface.body()).bold().foregroundStyle(Palette.stop)
                Text("Edits are off. \(why).").font(Typeface.body(14)).foregroundStyle(Palette.quiet)
            }
            .accessibilityIdentifier("did-not-verify")
        case .failed(let why):
            Text("The store did not open: \(why)").font(Typeface.body()).foregroundStyle(Palette.stop)
        case .ready(.verified):
            EmptyView()
        }
    }

    private func stepper(count: Int) -> some View {
        HStack(spacing: Space.s3) {
            Button("Previous death") { session.selected -= 1 }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.selected <= 0)
                .accessibilityIdentifier("previous-death")
            // Stepping death by death is the land screen's main job: its one primary action, as
            // Replay is the page's (web f5339e8).
            Button("Next death") { session.selected += 1 }
                .buttonStyle(BlockButtonStyle(fill: Palette.green))
                .disabled(session.selected >= count - 1)
                .accessibilityIdentifier("next-death")
        }
    }

    /// The web's family actions: start your own family, or from an entered family start another
    /// one; choose any of the nine court families; search the law.
    private var familyActions: some View {
        VStack(spacing: Space.s3) {
            Button { owning = true } label: { ArrowLabel(session.isOwn ? "Start another family" : "Start your own family") }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.busy)
                .accessibilityIdentifier("start-own-family")
            Button { choosing = true } label: { ArrowLabel("Court families") }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.busy)
                .accessibilityIdentifier("court-families")
            Button { searching = true } label: { ArrowLabel("Search the law") }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("search-the-law")
            Button { states = true } label: { ArrowLabel(StateFamilySheet.title) }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.busy)
                .accessibilityIdentifier("land-in-other-states")
        }
    }

    private var actions: some View {
        HStack(spacing: Space.s3) {
            // Edits are for Reed, the family the app opens on: Undo rebuilds from its shipped store.
            if session.courtID == CourtFamilies.reed {
                Button("Add a relative") { adding = true }
                    .buttonStyle(EdgeButtonStyle())
                    .disabled(!session.canEdit)
                    .accessibilityIdentifier("add-relative")
            }
            Button {
                focusOwner = nil
                reading = true
            } label: { ArrowLabel("Worksheet") }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.snapshot == nil || session.busy || (!session.isOwn && session.moment?.settled == false))
                .accessibilityIdentifier("open-worksheet")
        }
        .padding(.horizontal, Space.gutter)
        .padding(.vertical, Space.s3)
        .background(Palette.paper)
        .overlay(alignment: .top) { Rectangle().fill(Palette.ink).frame(height: 1) }
    }
}

struct AsOfRefusalView: View {
    let refusal: AsOfRefusal

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            ForEach(Array(refusal.ranges.enumerated()), id: \.offset) { _, range in
                Text(range).font(Typeface.body()).foregroundStyle(Palette.ink)
            }
            StopCardView(card: refusal.card, keptLine: false)
        }
    }
}

/// The headline, the land bar and the owner list for one date. The owners are a `@LiveQuery`
/// over the shared `holdings` statement, so a committed edit redraws them with no reload call.
struct OwnersPanel: View {
    @LiveQuery private var owners: [OwnerRow]
    @EnvironmentObject private var session: FamilySession
    private let asOf: CivilDate?
    /// Opens an owner's lines: the worksheet at that owner.
    private let open: (String) -> Void
    /// The land bar's width, which decides which owners fold into its tail.
    @State private var barWidth = 0.0
    /// Read so a Dynamic Type change re-measures the bar's labels.
    @Environment(\.dynamicTypeSize) private var typeSize

    init(tract: String, asOf: String, open: @escaping (String) -> Void = { _ in }) {
        self.asOf = CivilDate(iso: asOf)
        self.open = open
        _owners = LiveQuery(
            try BundledCypher.statement(named: "holdings", ["tract": .string(tract), "as_of": .string(asOf)]))
    }

    /// What the panel shows for where its query stands. A changed query (another date, or
    /// another family's store) keeps the rows it read last while its first read runs, so loading
    /// comes before the rows: the family shown before must never lend its owners to this one.
    enum Shown: Equatable {
        case failed
        case loading
        case none
        case rows
    }

    static func shown(_ state: LiveQueryState, rows: Int) -> Shown {
        if state.error != nil { return .failed }
        if state.isLoading { return .loading }
        return rows == 0 ? .none : .rows
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s4) {
            switch Self.shown($owners, rows: owners.count) {
            case .failed:
                if let error = $owners.error {
                    if let card = Self.outOfRange(error) {
                        StopCardView(card: card)
                    } else {
                        Text("The owners could not be read: \(String(describing: error))")
                            .font(Typeface.body())
                            .foregroundStyle(Palette.stop)
                    }
                }
            case .loading:
                Text("Reading the store")
                    .font(Typeface.body())
                    .foregroundStyle(Palette.quiet)
            case .none:
                Text("No owners on this date")
                    .font(Typeface.body())
                    .foregroundStyle(Palette.quiet)
            case .rows:
                let plan = LandBarPlan(owners: owners, width: barWidth)
                headline
                LandBar(plan: plan, owners: owners.count, width: $barWidth, open: open)
                Text(Worksheet.landLegal)
                    .font(Typeface.body())
                    .bold()
                    .foregroundStyle(Palette.ink)
                    .accessibilityIdentifier("land-legal-line")
                list(patterns: plan.patterns)
            }
        }
    }

    /// Largest share first. Equal shares keep the `holdings` statement's order (by owner id), as
    /// the land bar and the web page do, so each row sits where its pattern sits on the bar.
    private var ordered: [OwnerRow] {
        owners.enumerated().sorted { a, b in
            let x = try? Rational(wireNum: a.element.num, wireDen: a.element.den)
            let y = try? Rational(wireNum: b.element.num, wireDen: b.element.den)
            if let x, let y, x != y { return y < x }
            return a.offset < b.offset
        }.map(\.element)
    }

    private var smallest: OwnerRow? { ordered.last }

    private var headline: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            Text(owners.count == 1 ? "1 owner" : "\(owners.count) owners")
                .font(Typeface.display(TypeSize.d1))
                .foregroundStyle(Palette.ink)
                .accessibilityIdentifier("headline")
            if let smallest {
                HStack(spacing: Space.s2) {
                    Text("Smallest share").font(Typeface.body()).foregroundStyle(Palette.quiet)
                    FractionText(num: smallest.num, den: smallest.den, size: TypeSize.d3)
                }
                .accessibilityElement(children: .combine)
                .accessibilityValue("\(smallest.num)/\(smallest.den)")
                .accessibilityIdentifier("smallest-share")
            }
        }
    }

    private func list(patterns: [String: LandLayout.Pattern]) -> some View {
        VStack(spacing: 0) {
            ForEach(ordered, id: \.owner) { owner in
                let person = session.snapshot?.people.first { $0.id == owner.owner }
                let status = OwnerStatus(owner, aliveOn: person?.alive_on?.civil, bornTo: person?.born_to?.civil, asOf: asOf)
                HStack(alignment: .firstTextBaseline) {
                    if let pattern = patterns[owner.owner] {
                        PatternSwatch(pattern: pattern).alignmentGuide(.firstTextBaseline) { $0[.bottom] - 1 }
                    }
                    VStack(alignment: .leading, spacing: Space.s1) {
                        Text(owner.name).font(Typeface.body()).foregroundStyle(Palette.ink)
                        Text(status.rawValue).font(Typeface.body(13))
                            .foregroundStyle(status == .estateUnsettled ? Palette.stop : Palette.quiet)
                        if let missing = status.missing {
                            Text(missing).font(Typeface.body(13)).foregroundStyle(Palette.quiet)
                        }
                    }
                    Spacer(minLength: Space.s3)
                    FractionText(num: owner.num, den: owner.den)
                }
                .padding(.vertical, Space.s3)
                .frame(minHeight: Space.target)
                .overlay(alignment: .bottom) { Rectangle().fill(Palette.rule).frame(height: 0.5) }
                .contentShape(Rectangle())
                .onTapGesture { open(owner.owner) }
                .accessibilityElement(children: .combine)
                .accessibilityAddTraits(.isButton)
                .accessibilityHint("Opens the worksheet at this owner")
                .accessibilityIdentifier("owner-\(owner.owner)")
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("owner-list")
    }

    /// The engine's refusal for a share too large for the store, as a stop card; nil for any
    /// other read error.
    static func outOfRange(_ error: any Error) -> StopCard? {
        guard let relate = error as? RelateError, StoreSettle.isOutOfRange(relate) else { return nil }
        return StopCard(
            code: "share_arithmetic_out_of_range", detail: "a share on this date does not fit 64 bits",
            refusals: try? Refusals.load())
    }
}
