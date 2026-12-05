import EveryHeirCore
import SwiftUI
import UIKit

/// "Start your own family": the web's own-family form on the phone. The same sections, fields,
/// choices and words, in the same order, in one scrolling form. Nothing is entered until
/// "Work out shares", and then only into a fresh copy of the rules-only store.
struct OwnFamilySheet: View {
    @EnvironmentObject private var session: FamilySession
    @Environment(\.dismiss) private var dismiss
    @State private var entry = OwnFamilyEntry()
    @State private var card: StopCard?
    @State private var message = ""
    @State private var privacyExpanded = false
    /// "Work out shares" pressed with a marriage entered twice: the line under the fields shows
    /// the form's current duplicate until there is none, as the page's does.
    @State private var duplicateShown = false
    @FocusState private var typing: Bool
    /// How many times the court example was loaded, and the load the election was last brought
    /// into view for: each load brings it into view once, as the page focuses it.
    @State private var exampleLoads = 0
    @State private var focusedLoad = 0
    @AccessibilityFocusState private var electionFocused: Bool

    private static let feedback = "own-feedback"
    private static let electionAnchor = "own-election-section"
    /// The court family's export, read once and only when the manifest pins the bundled copy.
    private static let example = CourtExample.read()

    static let courtExample = "Try the 1899 court death"
    /// The line shown once the court example is loaded, in the web's words.
    static let courtExampleLine = "Filled from the 1899 court record. Answer the widow's election, then work out shares."

    var body: some View {
        NavigationStack {
            ScrollViewReader { scroller in
                ScrollView {
                    VStack(alignment: .leading, spacing: Space.s4) {
                        Text("Start your own family")
                            .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                            .foregroundStyle(Palette.ink)
                            .accessibilityAddTraits(.isHeader)
                        WillNotice()
                        privacyNotice
                        if exampleLoads > 0 {
                            Text(Self.courtExampleLine)
                                .font(Typeface.body())
                                .foregroundStyle(Palette.quiet)
                        }
                        Button(Self.courtExample) { loadExample() }
                            .buttonStyle(EdgeButtonStyle())
                            .disabled(session.busy || Self.example == nil)
                            .accessibilityIdentifier("court-example")
                        Group {
                            land
                            heirs
                            marriages.disabled(entry.heirs.isEmpty)
                            links.disabled(entry.heirs.isEmpty)
                            if electionShown { election }
                        }
                        .disabled(session.busy)
                        if let notice = session.cleanupNotice {
                            Text(notice)
                                .font(Typeface.body())
                                .foregroundStyle(Palette.stop)
                                .accessibilityIdentifier("own-cleanup-notice")
                        }
                        if let card {
                            StopCardView(card: card, heading: "Shares stopped", keptLine: false)
                                .id(Self.feedback)
                            Button("Dismiss") { self.card = nil }
                                .buttonStyle(EdgeButtonStyle())
                                .accessibilityIdentifier("dismiss-stop")
                        }
                        if !shownMessage.isEmpty {
                            Text(shownMessage)
                                .font(Typeface.body())
                                .foregroundStyle(Palette.stop)
                                .id(Self.feedback)
                                .accessibilityIdentifier("own-message")
                        }
                        if session.electionErasFailed {
                            Text(OwnFamilyEntry.failedMessage)
                                .font(Typeface.body())
                                .foregroundStyle(Palette.stop)
                                .accessibilityIdentifier("eras-failed")
                        }
                        actions
                    }
                    .padding(Space.gutter)
                }
                // The card or line appears under the fields, often below the fold: bring it into view.
                .onChange(of: card) { now in
                    if now != nil { withAnimation { scroller.scrollTo(Self.feedback, anchor: .center) } }
                }
                .onChange(of: message) { now in
                    if !now.isEmpty { withAnimation { scroller.scrollTo(Self.feedback, anchor: .center) } }
                }
                .onChange(of: session.cleanupNotice) { notice in
                    if let notice { UIAccessibility.post(notification: .announcement, argument: notice) }
                }
                .onChange(of: duplicateShown) { now in
                    if now { withAnimation { scroller.scrollTo(Self.feedback, anchor: .center) } }
                }
                // The page shows the line as an alert, so VoiceOver reads it as it appears.
                .onChange(of: entry.duplicateMarriage) { now in
                    if let now {
                        UIAccessibility.post(notification: .announcement, argument: now)
                    } else {
                        duplicateShown = false
                    }
                }
                // Any change to the form takes a stop card away: it described the facts as they
                // were, and the page clears it on a marriage, sex, name or date change.
                .onChange(of: entry) { _ in card = nil }
                .onChange(of: exampleLoads) { _ in showElection(scroller) }
                .onChange(of: electionShown) { _ in showElection(scroller) }
            }
            .scrollDismissesKeyboard(.interactively)
            .background(Palette.paper.ignoresSafeArea())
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
        .interactiveDismissDisabled(session.busy)
    }

    private var privacyExpansionStatus: String { privacyExpanded ? "Expanded" : "Collapsed" }

    private var privacyNotice: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            Text("Your family stays on this device")
                .font(Typeface.display(TypeSize.d3, relativeTo: .title2))
                .foregroundStyle(Palette.ink)
                .accessibilityAddTraits(.isHeader)
                .accessibilityIdentifier("own-privacy-title")
            Text("Nothing you type is sent anywhere. Every Heir has no account and stores nothing on a server. " + AboutSheet.retention)
                .font(Typeface.body())
                .foregroundStyle(Palette.quiet)
                .accessibilityIdentifier("own-privacy")
            Button {
                privacyExpanded.toggle()
                UIAccessibility.post(notification: .announcement, argument: privacyExpansionStatus)
            } label: {
                Label("Why this matters", systemImage: privacyExpanded ? "chevron.up" : "chevron.down")
            }
            .buttonStyle(EdgeButtonStyle())
            .accessibilityLabel("Why this matters")
            .accessibilityValue(privacyExpansionStatus)
            .accessibilityIdentifier("own-privacy-why")
            if privacyExpanded {
                Text("Some buyers look for heirs who don't know they own a share, buy it cheaply, and then ask a court to divide or sell the whole property. A list of your family's owners can help them. Keep your worksheet private, and share it only with your lawyer.")
                    .font(Typeface.body())
                    .foregroundStyle(Palette.quiet)
                    .accessibilityIdentifier("own-privacy-details")
            }
        }
    }

    // MARK: - Sections, in the web's order

    private var land: some View {
        section("Land and first holder") {
            text("First holder", "own-holder", Binding(get: { entry.holder }, set: { entry.rename(OwnFamilyEntry.holderID, to: $0) }))
            text("Tract name", "own-tract", $entry.tract)
            text("First holder share", "own-share", $entry.share, placeholder: "1/1", keyboard: .numbersAndPunctuation)
            text(
                "Date of death or range", "own-death", $entry.death, placeholder: "YYYY-MM-DD or two dates",
                keyboard: .numbersAndPunctuation)
        }
    }

    private var heirs: some View {
        section("Heirs") {
            ForEach(Array(entry.heirs.enumerated()), id: \.element.id) { index, heir in
                row("Heir \(index + 1)") {
                    text(
                        "Name or role", "heir-\(index + 1)-name",
                        Binding(get: { heir.name }, set: { entry.rename(heir.id, to: $0) }))
                    choice(
                        "Survival evidence", "heir-\(index + 1)-evidence",
                        Binding(
                            get: { heir.evidence?.rawValue ?? "" },
                            set: { value in
                                update(heir.id) { $0.evidence = OwnFamilyEntry.Evidence(rawValue: value) }
                            }),
                        [("", "Choose evidence"), ("alive", "Known alive on"), ("died", "Died on")])
                    text(
                        "Evidence date", "heir-\(index + 1)-day",
                        Binding(get: { heir.dateText }, set: { value in update(heir.id) { $0.day = value } }),
                        placeholder: "YYYY-MM-DD", keyboard: .numbersAndPunctuation)
                    Button("Remove heir") { entry.removeHeir(heir.id) }
                        .buttonStyle(EdgeButtonStyle())
                        .accessibilityIdentifier("heir-\(index + 1)-remove")
                }
            }
            Button("Add an heir") { entry.addHeir() }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("add-heir")
        }
    }

    private var marriages: some View {
        section("Marriage links") {
            ForEach(Array(entry.marriages.enumerated()), id: \.element.id) { index, marriage in
                row("Marriage \(index + 1)") {
                    choice(
                        "Married to", "marriage-\(index + 1)-partner",
                        Binding(get: { marriage.partner }, set: { entry.marry(marriage.id, partner: $0) }), partners)
                    choice(
                        "Surviving spouse", "marriage-\(index + 1)-spouse",
                        Binding(get: { marriage.spouse }, set: { entry.marry(marriage.id, spouse: $0) }),
                        [("", "Choose a person")] + people(includeHolder: false))
                    choice(
                        "Spouse's sex", "marriage-\(index + 1)-sex",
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
                        .accessibilityIdentifier("marriage-\(index + 1)-remove")
                }
            }
            if let duplicate = entry.duplicateMarriage {
                Text(duplicate)
                    .font(Typeface.body())
                    .foregroundStyle(Palette.stop)
                    .accessibilityIdentifier("marriage-duplicate")
            }
            Button("Add a marriage") { entry.addMarriage() }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("add-marriage")
        }
    }

    private var links: some View {
        section("Child links") {
            ForEach(Array(entry.children.enumerated()), id: \.element.id) { index, link in
                row("Child link \(index + 1)") {
                    choice(
                        "Child", "link-\(index + 1)-child",
                        Binding(get: { link.child }, set: { entry.relink(link.id, child: $0) }),
                        [("", "Choose a person")] + people(includeHolder: false))
                    choice(
                        "Parent", "link-\(index + 1)-parent",
                        Binding(get: { link.parent }, set: { entry.relink(link.id, parent: $0) }),
                        [("", "Choose a person")] + people(includeHolder: true))
                    if !link.child.isEmpty, !link.parent.isEmpty {
                        choice(
                            entry.question(link), "link-\(index + 1)-eligible",
                            Binding(
                                get: { link.eligible.map { $0 ? "yes" : "no" } ?? "" },
                                set: { entry.answer(link.id, eligible: $0.isEmpty ? nil : $0 == "yes") }),
                            [("", "Choose yes or no"), ("yes", "Yes"), ("no", "No")], plainLabel: true)
                    }
                    Button("Remove child link") { entry.removeChildLink(link.id) }
                        .buttonStyle(EdgeButtonStyle())
                        .accessibilityIdentifier("link-\(index + 1)-remove")
                }
            }
            Button("Add a child link") { entry.addChildLink() }
                .buttonStyle(EdgeButtonStyle())
                .accessibilityIdentifier("add-link")
        }
    }

    /// "Married to": the first holder, the default, then every heir. Before the first holder's name
    /// is typed the page offers "First holder"; a holder and an heir who share a name are numbered,
    /// as in the parent picker.
    private var partners: [(String, String)] {
        entry.holder.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? [(OwnFamilyEntry.holderID, "First holder")] + people(includeHolder: false)
            : people(includeHolder: true)
    }

    private var electionShown: Bool {
        session.electionEras.map { entry.electionNeeded(eras: $0) } ?? false
    }

    private var election: some View {
        section("Election") {
            labelled("Widow's election") {
                Picker("Widow's election", selection: $entry.election) {
                    ForEach(Self.elections, id: \.0) { Text($0.1).tag($0.0) }
                }
                .pickerStyle(.menu)
                .tint(Palette.ink)
                .accessibilityFocused($electionFocused)
                .accessibilityIdentifier("own-election")
            }
        }
        .id(Self.electionAnchor)
    }

    private static let elections = [
        ("", "Unknown"), ("child_part", "Child's part"), ("dower", "Dower"), ("none", "No election of a child's part"),
    ]

    /// Fills the form from the court family's export, replacing what was entered.
    private func loadExample() {
        guard let example = Self.example else { return }
        typing = false
        card = nil
        message = ""
        duplicateShown = false
        entry.fill(from: example)
        exampleLoads += 1
    }

    /// After a load, once the election shows, brings it into view and gives it VoiceOver's focus.
    private func showElection(_ scroller: ScrollViewProxy) {
        guard exampleLoads > 0, electionShown, focusedLoad != exampleLoads else { return }
        focusedLoad = exampleLoads
        DispatchQueue.main.async {
            withAnimation { scroller.scrollTo(Self.electionAnchor, anchor: .center) }
            electionFocused = true
        }
    }

    private var actions: some View {
        VStack(spacing: Space.s3) {
            Button(session.busy ? "Working out shares" : "Work out shares") { workOut() }
                .buttonStyle(BlockButtonStyle(fill: Palette.green))
                .disabled(session.busy || session.electionEras == nil || !entry.submittable)
                .accessibilityIdentifier("work-out-shares")
            Button {
                Task {
                    if session.isOwn { await session.backToCourt() }
                    dismiss()
                }
            } label: {
                ArrowLabel("Back to court family")
            }
            .buttonStyle(EdgeButtonStyle())
            .disabled(session.busy)
            .accessibilityIdentifier("own-back-to-court")
        }
    }

    private func workOut() {
        typing = false
        card = nil
        message = ""
        // A marriage entered twice stops here, before anything reaches the engine.
        if entry.duplicateMarriage != nil {
            duplicateShown = true
            return
        }
        guard let eras = session.electionEras else { return }
        Task {
            switch await session.startOwn(entry, eras: eras) {
            case .shown?: dismiss()
            case .refused(let stop)?: card = stop
            case .message(let text)?: message = text
            case nil: break
            }
        }
    }

    private var shownMessage: String { duplicateShown ? entry.duplicateMarriage ?? "" : message }

    // MARK: - Pieces

    private func people(includeHolder: Bool) -> [(String, String)] {
        entry.options(includeHolder: includeHolder).map { ($0.id, $0.label) }
    }

    private func update(_ id: String, _ change: (inout OwnFamilyEntry.Heir) -> Void) {
        guard let i = entry.heirs.firstIndex(where: { $0.id == id }) else { return }
        change(&entry.heirs[i])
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
