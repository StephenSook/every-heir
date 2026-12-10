import EveryHeirCore
import SwiftUI
import UIKit

/// "Land in another state": pick the state the land is in, open the Georgia and Florida worked
/// example, or enter a family and work out its land under that state's rules, as the page's family
/// form does with its State picker. Nothing is entered until "Work out shares", and then only into
/// fresh stores on this device.
struct StateFamilySheet: View {
    @EnvironmentObject private var session: FamilySession
    @Environment(\.dismiss) private var dismiss
    @State private var entry = OwnFamilyEntry()
    @State private var land = StateLandEntry()
    /// The family as it was before the last change, for the answers a change takes away.
    @State private var previous = OwnFamilyEntry()
    @State private var shown: Shown?
    @State private var showing = false
    @State private var card: StopCard?
    @State private var message = ""
    @State private var busy = false
    @FocusState private var typing: Bool
    private static let refusals = try? Refusals.load()

    /// A worked-out worksheet to show.
    struct Shown {
        let family: StateWorksheet.Family
        let sheet: StateWorksheet.Sheet
        let worked: String?
    }

    static let title = "Land in another state"
    static let workedButton = "Georgia and Florida worked example"
    static let otherStateNotice = "Stop if someone who died signed a will. Ask a lawyer. Not legal advice."

    private var offered: [String] {
        (try? StateWorksheet.rules()).map(StateWorksheet.offered) ?? ["GA"]
    }

    var body: some View {
        NavigationStack {
            ScrollViewReader { scroller in
                ScrollView {
                    VStack(alignment: .leading, spacing: Space.s4) {
                        Text(Self.title)
                            .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                            .foregroundStyle(Palette.ink)
                            .accessibilityAddTraits(.isHeader)
                            .accessibilityIdentifier("state-sheet-title")
                        Text(StateLandView.lawLine).font(Typeface.body()).foregroundStyle(Palette.quiet)
                        Text("Your family stays on this device. Nothing you type is sent anywhere.")
                            .font(Typeface.body()).foregroundStyle(Palette.quiet)
                        Button { openWorkedExample() } label: { ArrowLabel(Self.workedButton) }
                            .buttonStyle(EdgeButtonStyle())
                            .disabled(busy)
                            .accessibilityIdentifier("state-worked-example")
                        if land.otherState {
                            Text(Self.otherStateNotice).font(Typeface.body()).bold().foregroundStyle(Palette.stop)
                                .accessibilityIdentifier("state-will-notice")
                        } else {
                            WillNotice()
                        }
                        Group {
                            landSection
                            heirs
                            marriages.disabled(entry.heirs.isEmpty)
                            links.disabled(entry.heirs.isEmpty)
                            if electionShown { election }
                        }
                        .disabled(busy)
                        if let card {
                            StopCardView(card: card, heading: "Shares stopped", keptLine: false).id("state-feedback")
                        }
                        if !message.isEmpty {
                            Text(message).font(Typeface.body()).foregroundStyle(Palette.stop)
                                .id("state-feedback")
                                .accessibilityIdentifier("state-message")
                        }
                        Button(busy ? "Working out shares" : "Work out shares") { workOut() }
                            .buttonStyle(BlockButtonStyle(fill: Palette.green))
                            .disabled(busy || !entry.submittable || (land.state == "GA" && session.electionEras == nil))
                            .accessibilityIdentifier("state-work-out")
                        Button("Close") { dismiss() }
                            .buttonStyle(EdgeButtonStyle())
                            .disabled(busy)
                            .accessibilityIdentifier("state-close")
                    }
                    .padding(Space.gutter)
                }
                .onChange(of: card) { now in
                    if now != nil { withAnimation { scroller.scrollTo("state-feedback", anchor: .center) } }
                }
                .onChange(of: message) { now in
                    if !now.isEmpty { withAnimation { scroller.scrollTo("state-feedback", anchor: .center) } }
                }
                .onChange(of: entry) { now in
                    land.follow(from: previous, to: now)
                    previous = now
                    card = nil
                }
                .onChange(of: land) { _ in card = nil }
            }
            .scrollDismissesKeyboard(.interactively)
            .background(Palette.paper.ignoresSafeArea())
            .navigationDestination(isPresented: $showing) {
                if let shown {
                    StateLandView(family: shown.family, sheet: shown.sheet, worked: shown.worked)
                }
            }
            .toolbar {
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Done") { typing = false }
                        .font(Typeface.mono(TypeSize.label))
                        .foregroundStyle(Palette.ink)
                }
            }
        }
        .task { await session.readElectionEras() }
        .interactiveDismissDisabled(busy)
    }

    // MARK: - The worked example

    private func openWorkedExample() {
        typing = false
        busy = true
        card = nil
        message = ""
        Task {
            defer { busy = false }
            do {
                guard let url = Bundle.main.url(forResource: "state-worked-example", withExtension: "json"),
                    let object = try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any],
                    let asOf = object["as_of"] as? String, let basis = object["basis"] as? String,
                    let raw = object["family"]
                else { throw StateWorksheet.Failure.missing("state-worked-example.json") }
                let family = try StateWorksheet.Family(vector: raw)
                let sheet = try await StateWorksheet.read(family, asOf: asOf)
                shown = Shown(family: family, sheet: sheet, worked: basis)
                showing = true
            } catch {
                message = "The worked example could not be read."
            }
        }
    }

    // MARK: - Working out the entered family

    private var electionShown: Bool {
        land.state == "GA" && (session.electionEras.map { entry.electionNeeded(eras: $0) } ?? false)
    }

    private func workOut() {
        typing = false
        card = nil
        message = ""
        let eras = land.state == "GA" ? (session.electionEras ?? []) : []
        switch entry.check(electionEras: eras) {
        case .incomplete: return
        case .message(let text):
            message = text
            return
        case .refused(let code):
            card = StopCard(catalogued: code, refusals: Self.refusals)
            return
        case .ready(let calls):
            switch land.family(entry, calls: calls) {
            case .message(let text): message = text
            case .refused(let code): card = StopCard(catalogued: code, refusals: Self.refusals)
            case .family(let family, let asOf):
                busy = true
                Task {
                    defer { busy = false }
                    do {
                        let sheet = try await StateWorksheet.read(family, asOf: asOf)
                        shown = Shown(family: family, sheet: sheet, worked: nil)
                        showing = true
                    } catch let refused as StateWorksheet.Refused {
                        message = refused.message
                    } catch {
                        message = OwnFamilyEntry.failedMessage
                    }
                }
            }
        }
    }

    // MARK: - Sections

    private var landSection: some View {
        section("Land and first holder") {
            choice(
                "State", "state-picker",
                Binding(get: { land.state }, set: { land.setState($0, entry: entry) }),
                offered.map { ($0, StateWorksheet.name(of: $0)) })
            text("First holder", "state-holder", Binding(get: { entry.holder }, set: { entry.rename(OwnFamilyEntry.holderID, to: $0) }))
            text("Tract name", "state-tract", $entry.tract)
            text("First holder share", "state-share", $entry.share, placeholder: "1/1", keyboard: .numbersAndPunctuation)
            text(
                "Date of death or range", "state-death",
                Binding(get: { entry.death }, set: { land.setDeath($0, in: &entry) }), placeholder: "YYYY-MM-DD or two dates",
                keyboard: .numbersAndPunctuation)
            if land.otherState {
                stateQuestions(id: OwnFamilyEntry.holderID, prefix: "state-holder", died: true)
            }
            if land.state == "FL" {
                ForEach(StateLandEntry.deceased(entry), id: \.id) { person in
                    yesNo(
                        "Was this tract \(label(person.name))'s homestead at death?", "state-homestead-\(person.id)",
                        $land.homestead, person.id)
                }
            }
        }
    }

    /// The birth, the complete-list question, and where the state reads them, the estate
    /// questions, for one person.
    @ViewBuilder
    private func stateQuestions(id: String, prefix: String, died: Bool) -> some View {
        let name = label(entry.name(id) ?? "")
        text(
            "Birth year or date", "\(prefix)-born",
            Binding(get: { land.born[id] ?? "" }, set: { land.born[id] = $0.isEmpty ? nil : $0 }),
            placeholder: "1950 or YYYY-MM-DD", keyboard: .numbersAndPunctuation)
        yesNo("Are all of \(name)'s children, grandchildren and later generations listed?", "\(prefix)-complete", $land.complete, id)
        if died && land.asksUsualShares {
            yesNo(
                "Does \(name)'s estate record show that nothing changes the usual land shares?", "\(prefix)-rights",
                $land.rights, id)
            if land.state == "NY" {
                Text(StateLandEntry.newYorkNote)
                    .font(Typeface.body(14, relativeTo: .footnote))
                    .foregroundStyle(Palette.quiet)
                    .accessibilityIdentifier("\(prefix)-new-york-note")
            }
        }
        if died && land.state == "AL" {
            yesNo(
                "Are all of \(name)'s parents who could inherit entered, each with a child link to \(name)?",
                "\(prefix)-parents", $land.parents, id)
            yesNo(
                "Does \(name)'s estate record show that each surviving heir lived at least five days after the death, counted as Ala. Code § 43-8-1(4) says?",
                "\(prefix)-survival", $land.survival, id)
        }
    }

    private func label(_ name: String) -> String { name.isEmpty ? "this person" : name }

    private var heirs: some View {
        section("Heirs") {
            ForEach(Array(entry.heirs.enumerated()), id: \.element.id) { index, heir in
                row("Heir \(index + 1)") {
                    text(
                        "Name or role", "state-heir-\(index + 1)-name",
                        Binding(get: { heir.name }, set: { entry.rename(heir.id, to: $0) }))
                    choice(
                        "Survival evidence", "state-heir-\(index + 1)-evidence",
                        Binding(
                            get: { heir.evidence?.rawValue ?? "" },
                            set: { value in
                                land.updateHeir(heir.id, in: &entry) { $0.evidence = OwnFamilyEntry.Evidence(rawValue: value) }
                            }),
                        [("", "Choose evidence"), ("alive", "Known alive on"), ("died", "Died on")])
                    text(
                        "Evidence date", "state-heir-\(index + 1)-day",
                        Binding(get: { heir.dateText }, set: { value in land.updateHeir(heir.id, in: &entry) { $0.day = value } }),
                        placeholder: "YYYY-MM-DD", keyboard: .numbersAndPunctuation)
                    if land.otherState {
                        stateQuestions(id: heir.id, prefix: "state-heir-\(index + 1)", died: heir.evidence == .died)
                    }
                    Button("Remove heir") { land.removeHeir(heir.id, in: &entry) }
                        .buttonStyle(EdgeButtonStyle())
                        .accessibilityIdentifier("state-heir-\(index + 1)-remove")
                }
            }
            Button("Add an heir") { entry.addHeir() }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("state-add-heir")
        }
    }

    private var marriages: some View {
        section("Marriage links") {
            ForEach(Array(entry.marriages.enumerated()), id: \.element.id) { index, marriage in
                row("Marriage \(index + 1)") {
                    choice(
                        "Married to", "state-marriage-\(index + 1)-partner",
                        Binding(get: { marriage.partner }, set: { entry.marry(marriage.id, partner: $0) }), partners)
                    choice(
                        "Surviving spouse", "state-marriage-\(index + 1)-spouse",
                        Binding(get: { marriage.spouse }, set: { entry.marry(marriage.id, spouse: $0) }),
                        [("", "Choose a person")] + people(includeHolder: false))
                    choice(
                        "Spouse's sex", "state-marriage-\(index + 1)-sex",
                        Binding(
                            get: { marriage.sex },
                            set: { value in
                                if let i = entry.marriages.firstIndex(where: { $0.id == marriage.id }) {
                                    entry.marriages[i].sex = value
                                }
                            }),
                        [("", "Choose sex"), ("F", "Female"), ("M", "Male")])
                    Button("Remove marriage") { entry.removeMarriage(marriage.id) }
                        .buttonStyle(EdgeButtonStyle())
                        .accessibilityIdentifier("state-marriage-\(index + 1)-remove")
                }
            }
            if let duplicate = entry.duplicateMarriage {
                Text(duplicate).font(Typeface.body()).foregroundStyle(Palette.stop)
            }
            Button("Add a marriage") { entry.addMarriage() }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("state-add-marriage")
        }
    }

    private var links: some View {
        section("Child links") {
            ForEach(Array(entry.children.enumerated()), id: \.element.id) { index, link in
                row("Child link \(index + 1)") {
                    choice(
                        "Child", "state-link-\(index + 1)-child",
                        Binding(get: { link.child }, set: { land.relink(link.id, child: $0, in: &entry) }),
                        [("", "Choose a person")] + Self.childOptions(entry))
                    choice(
                        "Parent", "state-link-\(index + 1)-parent",
                        Binding(get: { link.parent }, set: { land.relink(link.id, parent: $0, in: &entry) }),
                        [("", "Choose a person")] + people(includeHolder: true))
                    if !link.child.isEmpty, !link.parent.isEmpty {
                        choice(
                            entry.question(link), "state-link-\(index + 1)-eligible",
                            Binding(
                                get: { link.eligible.map { $0 ? "yes" : "no" } ?? "" },
                                set: { entry.answer(link.id, eligible: $0.isEmpty ? nil : $0 == "yes") }),
                            [("", "Choose yes or no"), ("yes", "Yes"), ("no", "No")], plainLabel: true)
                    }
                    Button("Remove child link") { land.removeChildLink(link.id, in: &entry) }
                        .buttonStyle(EdgeButtonStyle())
                        .accessibilityIdentifier("state-link-\(index + 1)-remove")
                }
            }
            Button("Add a child link") { entry.addChildLink() }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("state-add-link")
        }
    }

    private var election: some View {
        section("Election") {
            choice(
                "Widow's election", "state-election", $entry.election,
                [("", "Unknown"), ("child_part", "Child's part"), ("dower", "Dower"), ("none", "No election of a child's part")])
        }
    }

    private var partners: [(String, String)] {
        entry.holder.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? [(OwnFamilyEntry.holderID, "First holder")] + people(includeHolder: false)
            : people(includeHolder: true)
    }

    // MARK: - Pieces, as on "Start your own family"

    /// The Child picker offers the first holder too, as the page's does (`options(true)`): the
    /// holder can be a child of a parent entered as an heir, which Alabama's parent rule reads.
    static func childOptions(_ entry: OwnFamilyEntry) -> [(String, String)] {
        entry.options(includeHolder: true).map { ($0.id, $0.label) }
    }

    private func people(includeHolder: Bool) -> [(String, String)] {
        entry.options(includeHolder: includeHolder).map { ($0.id, $0.label) }
    }

    private func section<Content: View>(_ title: String, @ViewBuilder _ content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: Space.s3) {
            Text(title).font(Typeface.body()).bold().foregroundStyle(Palette.ink).accessibilityAddTraits(.isHeader)
            content()
        }
    }

    private func row<Content: View>(_ title: String, @ViewBuilder _ content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: Space.s3) {
            MicroLabel(text: title)
            content()
        }
        .padding(Space.s3)
        .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
    }

    private func yesNo(_ question: String, _ id: String, _ answers: Binding<[String: Bool]>, _ person: String) -> some View {
        choice(
            question, id,
            Binding(
                get: { answers.wrappedValue[person].map { $0 ? "yes" : "no" } ?? "" },
                set: { answers.wrappedValue[person] = $0.isEmpty ? nil : $0 == "yes" }),
            [("", "Not sure"), ("yes", "Yes"), ("no", "No")], plainLabel: true)
    }

    private func text(
        _ label: String, _ id: String, _ value: Binding<String>, placeholder: String = "",
        keyboard: UIKeyboardType = .default
    ) -> some View {
        labelled(label) {
            TextField(placeholder, text: value)
                .keyboardType(keyboard)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .focused($typing)
                .accessibilityLabel(label)
                .accessibilityIdentifier(id)
        }
    }

    private func choice(
        _ label: String, _ id: String, _ value: Binding<String>, _ options: [(String, String)], plainLabel: Bool = false
    ) -> some View {
        labelled(label, plain: plainLabel) {
            Picker(label, selection: value) {
                ForEach(options, id: \.0) { Text($0.1).tag($0.0) }
            }
            .pickerStyle(.menu)
            .tint(Palette.ink)
            .accessibilityIdentifier(id)
        }
    }

    private func labelled<Content: View>(_ label: String, plain: Bool = false, @ViewBuilder _ content: () -> Content)
        -> some View
    {
        VStack(alignment: .leading, spacing: Space.s1) {
            if plain {
                Text(label).font(Typeface.body()).foregroundStyle(Palette.ink)
            } else {
                MicroLabel(text: label)
            }
            content()
                .font(Typeface.body())
                .foregroundStyle(Palette.ink)
                .padding(.horizontal, Space.s3)
                .frame(maxWidth: .infinity, minHeight: Space.target, alignment: .leading)
                .background(Palette.paper)
                .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
        }
    }
}
