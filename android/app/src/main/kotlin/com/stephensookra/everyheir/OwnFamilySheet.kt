package com.stephensookra.everyheir

import androidx.compose.foundation.border
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.stephensookra.everyheir.engine.CourtExample
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.OwnFamilyEntry

/**
 * "Start your own family": the web's own-family form on the phone. The same sections, fields,
 * choices and words, in the same order, in one scrolling form. Nothing is entered until "Work out
 * shares", and then only into a fresh copy of the rules-only store.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun OwnFamilySheet(model: FamilyViewModel, close: () -> Unit) {
    val entry = model.ownDraft
    val busy = model.busy
    var stop by remember { mutableStateOf<FamilyStore.Stop?>(null) }
    var message by remember { mutableStateOf("") }
    // "Work out shares" pressed with a marriage entered twice: the line under the fields shows the
    // form's current duplicate until there is none, as the page's does.
    var duplicateShown by remember { mutableStateOf(false) }
    val feedback = remember { BringIntoViewRequester() }
    val eras = model.electionEras
    val assets = LocalContext.current.assets
    // The court family's export, read once and only when the manifest pins the bundled copy.
    val example = remember { CourtExample.read(assets) }
    var exampleLoads by rememberSaveable { mutableIntStateOf(0) }
    val election = remember { FocusRequester() }
    LaunchedEffect(Unit) { model.readElectionEras() }
    var focusedLoad by rememberSaveable { mutableIntStateOf(0) }
    val electionShown = eras != null && entry.electionNeeded(eras)
    // Each load of the example leaves the widow's election for the person: focus it once it shows,
    // once per load, as the page does.
    LaunchedEffect(exampleLoads, electionShown) {
        if (exampleLoads > 0 && electionShown && focusedLoad != exampleLoads) {
            withFrameNanos { }
            if (runCatching { election.requestFocus() }.isSuccess) focusedLoad = exampleLoads
        }
    }
    // The card or line appears under the fields, often below the fold: bring it into view.
    LaunchedEffect(stop, message, duplicateShown) {
        if (stop != null || message.isNotEmpty() || duplicateShown) {
            withFrameNanos { }
            feedback.bringIntoView()
        }
    }
    fun edit(change: (OwnFamilyEntry) -> OwnFamilyEntry) {
        model.ownDraft = change(model.ownDraft)
        // Any change to the form takes a stop card away: it described the facts as they were, and
        // the page clears it on a marriage, sex, name or date change.
        stop = null
        if (model.ownDraft.duplicateMarriage == null) duplicateShown = false
    }

    ModalBottomSheet(
        onDismissRequest = { if (!model.busy) close() },
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true, confirmValueChange = { !model.busy }),
        shape = RectangleShape, containerColor = Palette.paper, contentColor = Palette.ink, dragHandle = null,
    ) {
        val focus = LocalFocusManager.current
        Column(
            // The tag is on the viewport, so a test can tell what is wholly in view.
            Modifier.fillMaxWidth().fillMaxHeight(0.94f).testTag("own-form").verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp),
        ) {
            Title("Start your own family", 30)
            Text(willNotice)
            OwnFamilyPrivacyNotice()
            if (exampleLoads > 0) {
                Text(OwnFamilyEntry.courtExampleLine, Modifier.testTag("own-court-example-line"), color = Palette.quiet)
            }
            Action(
                OwnFamilyEntry.courtExample,
                {
                    focus.clearFocus()
                    stop = null
                    message = ""
                    duplicateShown = false
                    example?.let { model.ownDraft = model.ownDraft.filled(it) }
                    exampleLoads += 1
                },
                Modifier.fillMaxWidth().testTag("court-example"), enabled = !busy && example != null,
            )

            Section("Land and first holder") {
                EditField(entry.holder, { v -> edit { it.rename(OwnFamilyEntry.holderId, v) } },
                    "First holder", "", "own-holder", !busy, privateInput = true)
                EditField(entry.tract, { v -> edit { it.copy(tract = v) } },
                    "Tract name", "", "own-tract", !busy, privateInput = true)
                EditField(entry.share, { v -> edit { it.copy(share = v) } }, "First holder share", "1/1", "own-share", !busy)
                EditField(entry.death, { v -> edit { it.copy(death = v) } }, "Date of death or range",
                    "YYYY-MM-DD or two dates", "own-death", !busy)
            }

            Section("Heirs") {
                for ((index, heir) in entry.heirs.withIndex()) {
                    val n = index + 1
                    Row("Heir $n") {
                        EditField(heir.name, { v -> edit { it.rename(heir.id, v) } }, "Name or role", "",
                            "heir-$n-name", !busy, privateInput = true)
                        Choice(
                            "Survival evidence", "heir-$n-evidence", heir.evidence?.wire.orEmpty(),
                            listOf("" to "Choose evidence", "alive" to "Known alive on", "died" to "Died on"), !busy,
                        ) { v ->
                            val evidence = OwnFamilyEntry.Evidence.entries.firstOrNull { it.wire == v }
                            edit { e ->
                                e.heir(heir.id) {
                                    it.copy(
                                        evidence = evidence,
                                        diedTo = it.diedTo.takeIf { evidence == OwnFamilyEntry.Evidence.Died },
                                    )
                                }
                            }
                        }
                        EditField(heir.dateText, { v -> edit { e -> e.heir(heir.id) { it.withDay(v) } } }, "Evidence date",
                            "YYYY-MM-DD", "heir-$n-day", !busy)
                        Action("Remove heir", { edit { it.removeHeir(heir.id) } },
                            Modifier.fillMaxWidth().testTag("heir-$n-remove"), enabled = !busy)
                    }
                }
                Action("Add an heir", { edit { it.addHeir() } }, Modifier.fillMaxWidth().testTag("add-heir"), enabled = !busy)
            }

            val linked = !busy && entry.heirs.isNotEmpty()
            Section("Marriage links") {
                for ((index, marriage) in entry.marriages.withIndex()) {
                    val n = index + 1
                    Row("Marriage $n") {
                        Choice(
                            "Married to", "marriage-$n-partner", marriage.partner, partners(entry), linked,
                        ) { v -> edit { it.partner(marriage.id, v) } }
                        Choice(
                            "Surviving spouse", "marriage-$n-spouse", marriage.spouse,
                            listOf("" to "Choose a person") + people(entry, includeHolder = false), linked,
                        ) { v -> edit { it.marry(marriage.id, v) } }
                        Choice(
                            "Spouse's sex", "marriage-$n-sex", marriage.sex,
                            listOf("" to "Choose sex", "F" to "Female", "M" to "Male"), linked,
                        ) { v -> edit { it.sex(marriage.id, v) } }
                        Action("Remove marriage", { edit { it.removeMarriage(marriage.id) } },
                            Modifier.fillMaxWidth().testTag("marriage-$n-remove"), enabled = linked)
                    }
                }
                entry.duplicateMarriage?.let {
                    Text(
                        it, Modifier.semantics { liveRegion = LiveRegionMode.Polite }.testTag("marriage-duplicate"),
                        color = Palette.stop,
                    )
                }
                Action("Add a marriage", { edit { it.addMarriage() } },
                    Modifier.fillMaxWidth().testTag("add-marriage"), enabled = linked)
            }

            Section("Child links") {
                for ((index, link) in entry.children.withIndex()) {
                    val n = index + 1
                    Row("Child link $n") {
                        Choice(
                            "Child", "link-$n-child", link.child,
                            listOf("" to "Choose a person") + people(entry, includeHolder = false), linked,
                        ) { v -> edit { it.relink(link.id, child = v) } }
                        Choice(
                            "Parent", "link-$n-parent", link.parent,
                            listOf("" to "Choose a person") + people(entry, includeHolder = true), linked,
                        ) { v -> edit { it.relink(link.id, parent = v) } }
                        if (link.child.isNotEmpty() && link.parent.isNotEmpty()) {
                            Choice(
                                entry.question(link), "link-$n-eligible",
                                link.eligible?.let { if (it) "yes" else "no" }.orEmpty(),
                                listOf("" to "Choose yes or no", "yes" to "Yes", "no" to "No"), linked, plainLabel = true,
                            ) { v -> edit { it.answer(link.id, if (v.isEmpty()) null else v == "yes") } }
                        }
                        Action("Remove child link", { edit { it.removeChildLink(link.id) } },
                            Modifier.fillMaxWidth().testTag("link-$n-remove"), enabled = linked)
                    }
                }
                Action("Add a child link", { edit { it.addChildLink() } },
                    Modifier.fillMaxWidth().testTag("add-link"), enabled = linked)
            }

            if (electionShown) {
                Section("Election") {
                    Choice(
                        "Widow's election", "own-election", entry.election,
                        listOf(
                            "" to "Unknown", "child_part" to "Child's part", "dower" to "Dower",
                            "none" to "No election of a child's part",
                        ),
                        // A clickable takes focus only from a keyboard; focusable() lets the example focus it on touch too.
                        !busy, modifier = Modifier.focusRequester(election).focusable(),
                    ) { v -> edit { it.elect(v) } }
                }
            }

            model.cleanupNotice?.let { notice ->
                Text(notice, Modifier.testTag("own-cleanup-notice").semantics { liveRegion = LiveRegionMode.Polite },
                    color = Palette.stop)
            }
            stop?.let {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    StopCard(it, Modifier.bringIntoViewRequester(feedback), heading = "Shares stopped", keptLine = false)
                    Action("Dismiss", { stop = null }, Modifier.fillMaxWidth().testTag("dismiss-stop"))
                }
            }
            val shownMessage = if (duplicateShown) entry.duplicateMarriage.orEmpty() else message
            if (shownMessage.isNotEmpty()) {
                Text(shownMessage, Modifier.bringIntoViewRequester(feedback).testTag("own-message"), color = Palette.stop)
            }
            if (model.electionErasFailed) {
                Text(OwnFamilyEntry.failedMessage, Modifier.testTag("eras-failed"), color = Palette.stop)
            }

            Action(
                if (busy) "Working out shares" else "Work out shares",
                {
                    focus.clearFocus()
                    stop = null
                    message = ""
                    // A marriage entered twice stops here, before anything reaches the engine.
                    if (model.ownDraft.duplicateMarriage != null) {
                        duplicateShown = true
                    } else {
                        model.startOwn(model.ownDraft) { attempt ->
                            when (attempt) {
                                is FamilyStore.OwnAttempt.Shown -> close()
                                is FamilyStore.OwnAttempt.Refused -> stop = attempt.stop
                                is FamilyStore.OwnAttempt.Message -> message = attempt.text
                            }
                        }
                    }
                },
                Modifier.fillMaxWidth().testTag("work-out-shares"), Palette.green, !busy && eras != null && entry.submittable,
            )
            Action(
                "Back to court family",
                {
                    model.backToCourt()
                    close()
                },
                Modifier.fillMaxWidth().testTag("own-back-to-court"), enabled = !busy, arrow = true,
            )
        }
    }
}

@Composable
private fun OwnFamilyPrivacyNotice() {
    var expanded by remember { mutableStateOf(false) }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Title("Your family stays on this device", 20, Modifier.testTag("own-privacy-title"))
        Text(
            "Nothing you type is sent anywhere. Every Heir has no account and stores nothing on a server. $retentionLine",
            Modifier.testTag("own-privacy"), color = Palette.quiet,
        )
        Action(
            "Why this matters", { expanded = !expanded },
            Modifier.testTag("own-privacy-why").semantics { stateDescription = if (expanded) "Expanded" else "Collapsed" },
        )
        if (expanded) {
            Text(
                "Some buyers look for heirs who don't know they own a share, buy it cheaply, and then ask a court to divide or sell the whole property. " +
                    "A list of your family's owners can help them. Keep your worksheet private, and share it only with your lawyer.",
                Modifier.testTag("own-privacy-details"), color = Palette.quiet,
            )
        }
    }
}

private fun people(entry: OwnFamilyEntry, includeHolder: Boolean) =
    entry.options(includeHolder).map { it.id to it.label }

/**
 * "Married to": the first holder, the default, then every heir. Before the first holder's name is
 * typed the page offers "First holder"; a holder and an heir who share a name are numbered, as in
 * the parent picker.
 */
private fun partners(entry: OwnFamilyEntry) =
    if (entry.holder.isBlank()) listOf(OwnFamilyEntry.holderId to "First holder") + people(entry, includeHolder = false)
    else people(entry, includeHolder = true)

@Composable
private fun Section(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(title, Modifier.semantics { heading() }, fontWeight = FontWeight.Bold)
        content()
    }
}

@Composable
private fun Row(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxWidth().border(1.dp, Palette.rule).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        MicroLabel(title)
        content()
    }
}

/**
 * A menu of [options], value to words. Each choice carries the tag "[tag]=value", so a test can
 * pick one even when the button already shows the same words.
 */
@Composable
internal fun Choice(
    label: String, tag: String, value: String, options: List<Pair<String, String>>, enabled: Boolean,
    plainLabel: Boolean = false, modifier: Modifier = Modifier, change: (String) -> Unit,
) {
    var open by remember { mutableStateOf(false) }
    val focus = LocalFocusManager.current
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        if (plainLabel) Text(label) else MicroLabel(label)
        Box {
            val shown = options.firstOrNull { it.first == value }?.second ?: options.first().second
            // Opening a menu ends typing, so the keyboard does not hide the menu or the form.
            Action(
                shown,
                {
                    focus.clearFocus()
                    open = true
                },
                modifier.fillMaxWidth().testTag(tag).semantics { contentDescription = "$label, $shown" }, enabled = enabled,
            )
            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                for ((choice, words) in options) {
                    DropdownMenuItem(
                        text = { Text(words) },
                        onClick = {
                            open = false
                            change(choice)
                        },
                        modifier = Modifier.heightIn(min = 48.dp).testTag("$tag=$choice"),
                    )
                }
            }
        }
    }
}
