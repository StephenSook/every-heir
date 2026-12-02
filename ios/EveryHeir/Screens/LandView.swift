import EveryHeirCore
import Relate
import SwiftUI

/// The home screen: who owns the tract on the selected death's date.
struct LandView: View {
    @EnvironmentObject private var session: FamilySession
    @State private var adding = false
    @State private var reading = false
    @State private var about = false
    @State private var owning = false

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
                    if let snapshot = session.snapshot, let moment = session.moment {
                        VStack(alignment: .leading, spacing: Space.s2) {
                            MicroLabel(text: snapshot.tractName)
                            Text("As of \(moment.asOf.description), after \(moment.name) died (\(moment.died))")
                                .font(Typeface.body())
                                .foregroundStyle(Palette.ink)
                                .accessibilityIdentifier("as-of")
                        }
                        OwnersPanel(tract: snapshot.tract, asOf: moment.asOf.description)
                        stepper(count: snapshot.moments.count)
                        Text(Worksheet.limit)
                            .font(Typeface.body(14, relativeTo: .footnote))
                            .foregroundStyle(Palette.quiet)
                            .accessibilityIdentifier("limit-line")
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
            .navigationDestination(isPresented: $reading) { WorksheetView() }
            .sheet(isPresented: $adding) { AddRelativeSheet() }
            .sheet(isPresented: $about) { AboutSheet() }
            .sheet(isPresented: $owning) { OwnFamilySheet() }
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
            Button("Next death") { session.selected += 1 }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.selected >= count - 1)
                .accessibilityIdentifier("next-death")
        }
    }

    /// The web's family actions: start your own family from the court family, or from an
    /// entered family start another one or go back to the court family.
    private var familyActions: some View {
        VStack(spacing: Space.s3) {
            Button(session.isOwn ? "Start another family" : "Start your own family") { owning = true }
                .buttonStyle(EdgeButtonStyle())
                .disabled(session.busy)
                .accessibilityIdentifier("start-own-family")
            if session.isOwn {
                Button("Back to court family") { Task { await session.backToCourt() } }
                    .buttonStyle(EdgeButtonStyle())
                    .disabled(session.busy)
                    .accessibilityIdentifier("back-to-court")
            }
        }
    }

    private var actions: some View {
        HStack(spacing: Space.s3) {
            if !session.isOwn {
                Button("Add a relative") { adding = true }
                    .buttonStyle(BlockButtonStyle(fill: Palette.ink))
                    .disabled(!session.canEdit)
                    .accessibilityIdentifier("add-relative")
            }
            Button("Worksheet") { reading = true }
                .buttonStyle(BlockButtonStyle())
                .disabled(session.snapshot == nil || session.busy)
                .accessibilityIdentifier("open-worksheet")
        }
        .padding(.horizontal, Space.gutter)
        .padding(.vertical, Space.s3)
        .background(Palette.paper)
        .overlay(alignment: .top) { Rectangle().fill(Palette.ink).frame(height: 1) }
    }
}

/// The headline, the land bar and the owner list for one date. The owners are a `@LiveQuery`
/// over the shared `holdings` statement, so a committed edit redraws them with no reload call.
struct OwnersPanel: View {
    @LiveQuery private var owners: [OwnerRow]

    init(tract: String, asOf: String) {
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
                headline
                LandBar(owners: ordered)
                list
            }
        }
    }

    /// Largest share first, then by name; the order is only for reading.
    private var ordered: [OwnerRow] {
        owners.sorted { a, b in
            let x = try? Rational(wireNum: a.num, wireDen: a.den)
            let y = try? Rational(wireNum: b.num, wireDen: b.den)
            if let x, let y, x != y { return y < x }
            return a.name < b.name
        }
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

    private var list: some View {
        VStack(spacing: 0) {
            ForEach(ordered, id: \.owner) { owner in
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: Space.s1) {
                        Text(owner.name).font(Typeface.body()).foregroundStyle(Palette.ink)
                        if owner.died_unsettled {
                            Text("Died. Heirs not entered.").font(Typeface.body(13)).foregroundStyle(Palette.stop)
                        }
                    }
                    Spacer(minLength: Space.s3)
                    FractionText(num: owner.num, den: owner.den)
                }
                .padding(.vertical, Space.s3)
                .frame(minHeight: Space.target)
                .overlay(alignment: .bottom) { Rectangle().fill(Palette.rule).frame(height: 0.5) }
                .accessibilityElement(children: .combine)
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
