import EveryHeirCore
import SwiftUI

/// One fact added, and what it changed. The edit is one write transaction on the phone: every
/// death is settled again inside it, and a refusal rolls it back whole.
struct AddRelativeSheet: View {
    @EnvironmentObject private var session: FamilySession
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @State private var form = Relative(name: "", parent: "", bornYear: "", aliveOn: "")
    /// True once a child was added while this sheet is open. Until then the sheet's button is
    /// Cancel and closing saves nothing. After an add the change is applied and has its own Undo,
    /// so the button only closes.
    @State private var changed = false
    /// The field being typed in. Born uses a number pad, which has no return key, so Add, a
    /// scroll and the keyboard's Done each put the keyboard away; the result shows under it.
    @FocusState private var typing: Field?

    private enum Field: Hashable { case name, born, alive }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Space.s4) {
                    Text("Add a relative")
                        .font(Typeface.display(TypeSize.d2, relativeTo: .title1))
                        .foregroundStyle(Palette.ink)
                        .accessibilityAddTraits(.isHeader)
                    Text("A child of someone in this family. Every death settles again.")
                        .font(Typeface.body())
                        .foregroundStyle(Palette.quiet)
                    Button("A child nobody listed") { preset() }
                        .buttonStyle(EdgeButtonStyle())
                        .accessibilityIdentifier("preset-child")
                    fields
                    Button(session.busy ? "Settling" : "Add") {
                        typing = nil
                        Task { [form] in
                            await session.add(form)
                            if case .added? = session.report { changed = true }
                        }
                    }
                    .buttonStyle(BlockButtonStyle(fill: Palette.green))
                    .disabled(!session.canEdit)
                    .accessibilityIdentifier("add-button")
                    report
                }
                .padding(Space.gutter)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(Palette.paper.ignoresSafeArea())
            // A solid bar behind Cancel and Close, so scrolled text never shows under the button.
            .toolbarBackground(Palette.paper, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbar {
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Done") { typing = nil }
                        .font(Typeface.mono(TypeSize.label))
                        .foregroundStyle(Palette.ink)
                        .accessibilityIdentifier("keyboard-done")
                }
                ToolbarItem(placement: .cancellationAction) {
                    Button(changed ? "Close" : "Cancel") { dismiss() }
                        .font(Typeface.mono(TypeSize.label))
                        .foregroundStyle(Palette.ink)
                        .accessibilityIdentifier("close-sheet")
                }
            }
        }
        .onAppear(perform: start)
    }

    private var people: [FamilyRow.PersonRow] {
        (session.snapshot?.people ?? []).sorted { $0.name < $1.name }
    }

    private var fields: some View {
        VStack(alignment: .leading, spacing: Space.s3) {
            field("Name or role") {
                TextField("a child nobody listed", text: $form.name)
                    .textInputAutocapitalization(.never)
                    .focused($typing, equals: .name)
                    .accessibilityIdentifier("field-name")
            }
            field("Child of") {
                Picker("Child of", selection: $form.parent) {
                    ForEach(people, id: \.id) { Text($0.name).tag($0.id) }
                }
                .pickerStyle(.menu)
                .tint(Palette.ink)
                .accessibilityIdentifier("picker-parent")
            }
            if let parent = people.first(where: { $0.id == form.parent }) {
                eligibilityQuestion(parent: parent.name)
            }
            field("Born (year, if known)") {
                TextField("1905", text: $form.bornYear)
                    .keyboardType(.numberPad)
                    .focused($typing, equals: .born)
                    .accessibilityIdentifier("field-born")
            }
            field("Alive on (year-month-day)") {
                TextField("1923-01-27", text: $form.aliveOn)
                    .keyboardType(.numbersAndPunctuation)
                    .textInputAutocapitalization(.never)
                    .focused($typing, equals: .alive)
                    .accessibilityIdentifier("field-alive")
            }
        }
    }

    private func eligibilityQuestion(parent: String) -> some View {
        let name = form.name.trimmingCharacters(in: .whitespacesAndNewlines)
        let choices = dynamicTypeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(spacing: Space.s2))
            : AnyLayout(HStackLayout(spacing: Space.s2))
        return VStack(alignment: .leading, spacing: Space.s2) {
            Text(OwnFamilyEntry.eligibilityQuestion(child: name.isEmpty ? "this person" : name, parent: parent))
                .font(Typeface.body())
                .foregroundStyle(Palette.ink)
                .accessibilityIdentifier("eligibility-question")
            choices {
                ForEach(Relative.Eligibility.allCases, id: \.self) { answer in
                    let selected = form.eligibility == answer
                    Button(answer.rawValue) { form.eligibility = answer }
                        .buttonStyle(EdgeButtonStyle())
                        .overlay {
                            if selected {
                                Rectangle().strokeBorder(Palette.ink, lineWidth: 2).allowsHitTesting(false)
                            }
                        }
                        .accessibilityAddTraits(selected ? .isSelected : [])
                        .accessibilityIdentifier("eligible-\(answer.rawValue.lowercased())")
                }
            }
        }
    }

    private func field<Content: View>(_ label: String, @ViewBuilder _ content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: Space.s1) {
            MicroLabel(text: label)
            content()
                .font(Typeface.body())
                .foregroundStyle(Palette.ink)
                .padding(.horizontal, Space.s3)
                .frame(maxWidth: .infinity, minHeight: Space.target, alignment: .leading)
                .background(Palette.paper)
                .overlay(Rectangle().stroke(Palette.rule, lineWidth: 1))
        }
    }

    @ViewBuilder private var report: some View {
        switch session.report {
        case .refused(let card)?:
            StopCardView(card: card)
        case .added(let change)?:
            ChangeList(change: change)
            Button("Undo") { Task { await session.undo() } }
                .buttonStyle(EdgeButtonStyle())
                .disabled(!session.canUndo)
                .accessibilityIdentifier("undo-button")
        case nil:
            EmptyView()
        }
    }

    /// The preset: a child of the last person whose death settled, alive on the record's date.
    private func preset() {
        form.name = "a child nobody listed"
        form.parent = session.snapshot?.moments.last?.id ?? form.parent
        form.bornYear = ""
        form.aliveOn = session.snapshot?.recordDate?.description ?? ""
        form.eligibility = nil
    }

    private func start() {
        session.dismissReport()
        if form.parent.isEmpty {
            form.parent = session.snapshot?.moments.last?.id ?? people.first?.id ?? ""
        }
        if form.aliveOn.isEmpty { form.aliveOn = session.snapshot?.recordDate?.description ?? "" }
    }
}

/// Before and after the commit: who got smaller, and who is new.
struct ChangeList: View {
    let change: EditReport.Change

    private struct Row: Identifiable {
        let id: String
        let name: String
        let before: OwnerRow?
        let after: OwnerRow
        let smaller: Bool
    }

    private var rows: [Row] {
        let before = Dictionary(change.before.map { ($0.owner, $0) }, uniquingKeysWith: { a, _ in a })
        return change.after.map { after in
            let was = before[after.owner]
            var smaller = false
            if let was, let x = try? Rational(wireNum: was.num, wireDen: was.den),
                let y = try? Rational(wireNum: after.num, wireDen: after.den)
            {
                smaller = y < x
            }
            return Row(id: after.owner, name: after.name, before: was, after: after, smaller: smaller)
        }
        .filter { $0.before == nil || $0.smaller }
    }

    private var summary: String {
        let n = rows.filter(\.smaller).count
        let added = rows.filter { $0.before == nil }.count
        let got = n == 1 ? "1 owner got smaller" : "\(n) owners got smaller"
        return added == 0 ? got : "\(got). \(added) new."
    }

    private func spoken(_ row: Row) -> String {
        let after = FractionWords.say(num: row.after.num, den: row.after.den)
        guard let before = row.before else { return "\(row.name), new, \(after)" }
        return "\(row.name), \(FractionWords.say(num: before.num, den: before.den)) to \(after)"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.s2) {
            Text(summary)
                .font(Typeface.display(TypeSize.d3, relativeTo: .title2))
                .foregroundStyle(Palette.ink)
                .accessibilityIdentifier("change-summary")
            ForEach(rows) { row in
                HStack {
                    Text(row.name).font(Typeface.body()).foregroundStyle(Palette.ink)
                    Spacer(minLength: Space.s3)
                    if let before = row.before {
                        FractionText(num: before.num, den: before.den).foregroundStyle(Palette.quiet)
                        Text("to").font(Typeface.mono()).foregroundStyle(Palette.quiet).accessibilityHidden(true)
                    } else {
                        Text("new").font(Typeface.mono()).foregroundStyle(Palette.green)
                    }
                    FractionText(num: row.after.num, den: row.after.den)
                }
                .frame(minHeight: Space.target)
                .accessibilityElement(children: .ignore)
                .accessibilityLabel(spoken(row))
            }
        }
        .padding(Space.s3)
        .background(Palette.soft)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("change-list")
    }
}
