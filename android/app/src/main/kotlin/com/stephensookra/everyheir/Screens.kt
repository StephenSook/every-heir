package com.stephensookra.everyheir

import android.content.Intent
import android.view.inputmethod.EditorInfo
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.platform.InterceptPlatformTextInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.PlatformTextInputInterceptor
import androidx.compose.ui.platform.PlatformTextInputMethodRequest
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.stephensookra.everyheir.core.LandLayout
import com.stephensookra.everyheir.core.PathArithmetic
import com.stephensookra.everyheir.engine.AsOfRefusal
import com.stephensookra.everyheir.engine.ChildEligibility
import com.stephensookra.everyheir.engine.lawCoverage
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.Holding
import com.stephensookra.everyheir.engine.Land
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.OwnerReadFailure
import com.stephensookra.everyheir.engine.OwnerStatus
import com.stephensookra.everyheir.engine.StatuteQuote
import com.stephensookra.everyheir.engine.Transfer

private const val disclaimer = "A worksheet to bring to a lawyer. Not legal advice."
internal const val legalFooter = "Georgia only. " + disclaimer
internal const val landLegal = "Georgia only. Not legal advice."
internal const val limitLine = "Owners under the facts entered here. A lawyer confirms who must sign."
internal const val willNotice = "Stop if the person who died signed a will. These shares follow Georgia's rules for a person who died without one. Ask a lawyer."
internal const val retentionLine = "What you add stays only on this phone. It's cleared the next time the app starts after being closed."

@Composable
internal fun EveryHeir(model: FamilyViewModel) {
    var adding by rememberSaveable { mutableStateOf(false) }
    var about by rememberSaveable { mutableStateOf(false) }
    var owning by rememberSaveable { mutableStateOf(false) }
    var lawSearch by rememberSaveable { mutableStateOf(false) }
    var lawWords by rememberSaveable { mutableStateOf("") }
    var stateLand by rememberSaveable { mutableStateOf(false) }
    var pathOwner by rememberSaveable { mutableStateOf<String?>(null) }
    val snapshot = model.snapshot
    val land = snapshot?.days?.getOrNull(model.selected)
    val holding = land?.holdings?.firstOrNull { it.owner.id == pathOwner }
    val worksheet = model.worksheet
    val shareContract = remember { ActivityResultContracts.StartActivityForResult() }
    val shareLauncher = rememberLauncherForActivityResult(shareContract) { model.worksheetShare.finish() }
    BackHandler(worksheet != null || holding != null || model.courtPickerOpen || lawSearch || stateLand) {
        when {
            model.courtPickerOpen -> model.closeCourtPicker()
            lawSearch -> lawSearch = false
            stateLand -> stateLand = false
            else -> {
                model.closeWorksheet()
                pathOwner = null
            }
        }
    }
    Column(Modifier.fillMaxSize().background(Palette.paper).safeDrawingPadding()) {
        if (model.courtPickerOpen) {
            CourtPicker(model)
        } else if (lawSearch) {
            LawSearchScreen(model, lawWords, { lawWords = it }) { lawSearch = false }
        } else if (stateLand) {
            // From here the form opens on the family already typed: nothing is cleared.
            StateLandScreen(model, back = { stateLand = false }, editFamily = {
                stateLand = false
                owning = true
            })
        } else if (worksheet != null) {
            WorksheetScreen(worksheet, model.worksheetShare, { shareLauncher.launch(it) }, model::closeWorksheet)
        } else if (holding != null) {
            SharePathsScreen(holding, snapshot::assumptions, snapshot::noSpouse) { pathOwner = null }
        } else {
            LandScreen(
                snapshot, land, model,
                family = {
                    model.clearReport()
                    adding = true
                },
                about = { about = true },
                sharePaths = { pathOwner = it },
                startOwn = {
                    model.ownDraft = OwnFamilyEntry()
                    owning = true
                },
                courtPicker = model::showCourts,
                lawSearch = { lawSearch = true },
                stateLand = { stateLand = true },
            )
        }
    }
    if (adding && snapshot != null) AddRelativeSheet(snapshot, model) { adding = false }
    if (owning) OwnFamilySheet(model) { owning = false }
    if (about) AboutSheet { about = false }
}

@Composable
private fun LandScreen(
    snapshot: FamilySnapshot?, land: Land?, model: FamilyViewModel, family: () -> Unit,
    about: () -> Unit, sharePaths: (String) -> Unit, startOwn: () -> Unit, courtPicker: () -> Unit,
    lawSearch: () -> Unit, stateLand: () -> Unit,
) {
    Column {
        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp),
        ) {
            EngineCell(snapshot, model.failure)
            Row(
                Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Title("EVERY HEIR", 24, color = Palette.green)
                TextButton(onClick = about, modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                    .testTag("open-about")) {
                    Text("About", color = Palette.green, style = mono, textDecoration = TextDecoration.Underline)
                }
            }
            when {
                model.failure != null -> Text("The store could not be read: ${model.failure}", color = Palette.stop)
                snapshot?.verificationFailure != null -> Column(
                    Modifier.testTag("did-not-verify"), verticalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    Text("This copy did not verify", color = Palette.stop, fontWeight = FontWeight.Bold)
                    Text("Edits are off. ${snapshot.verificationFailure}.", color = Palette.quiet, fontSize = 14.sp)
                }
                snapshot == null -> Text("Checking this copy of the store", color = Palette.quiet)
            }
            model.cleanupNotice?.let { notice ->
                Text(notice, Modifier.testTag("cleanup-notice"), color = Palette.stop)
            }
            if (snapshot?.own == true) Text(willNotice)
            if (land == null && snapshot?.courtStops?.isNotEmpty() == true) {
                MicroLabel(snapshot.tract)
                Title("Shares are not worked out.", 40, Modifier.testTag("headline"))
            }
            if (snapshot != null && land != null) {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    MicroLabel(snapshot.tract)
                    Text(
                        "As of ${land.day}, after ${land.moment.name} died (${land.moment.died})",
                        Modifier.testTag("as-of"),
                    )
                }
                for (line in snapshot.days.flatMap { it.moment.refusalLines() }) {
                    Text(line, color = Palette.stop)
                }
                val refusal = land.asOfRefusal
                if (refusal == null) OwnersPanel(land, sharePaths) else AsOfRefusalCard(refusal)
                val previous = snapshot.days.getOrNull(model.selected - 1)
                val next = snapshot.days.getOrNull(model.selected + 1)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                        Action("Previous death", { model.step(-1) }, Modifier.fillMaxWidth().testTag("previous-death"),
                            enabled = previous != null)
                        if (snapshot.own && previous != null) {
                            Label(previous.day.year.toString(), Modifier.testTag("previous-death-year"))
                        }
                    }
                    Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                        Action("Next death", { model.step(1) }, Modifier.fillMaxWidth().testTag("next-death"), Palette.green,
                            enabled = next != null)
                        if (snapshot.own && next != null) {
                            Label(next.day.year.toString(), Modifier.testTag("next-death-year"))
                        }
                    }
                }
                if (refusal == null) LimitLine()
                if (snapshot.own) DeedsLine()
            }
            if (snapshot != null) {
                for (death in snapshot.courtStops) {
                    StopCard(death.refusals, heading = "${death.name}'s death is not worked out", keptLine = false)
                }
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Action(
                        if (snapshot.own) "Start another family" else "Start your own family", startOwn,
                        Modifier.fillMaxWidth().testTag("start-own-family"), enabled = !model.busy, arrow = true,
                    )
                    Action("Court families", courtPicker,
                        Modifier.fillMaxWidth().testTag("court-families"), enabled = !model.busy, arrow = true)
                    Action("Search the law", lawSearch, Modifier.fillMaxWidth(), arrow = true)
                    Action("Land in other states", stateLand, Modifier.fillMaxWidth().testTag("land-in-states"), arrow = true)
                }
            }
        }
        if (model.worksheetError) {
            Text("The worksheet could not be made.", Modifier.padding(horizontal = 16.dp), color = Palette.stop)
        }
        BottomActions {
            if (snapshot?.own != true) {
                Action("Add a relative", family, Modifier.weight(1f).testTag("add-relative"), enabled = model.canEdit)
            }
            Action("Worksheet", model::requestWorksheet, Modifier.weight(1f).testTag("open-worksheet"),
                enabled = model.canOpenWorksheet, arrow = true)
        }
    }
}

@Composable
private fun CourtPicker(model: FamilyViewModel) {
    Column {
        DocumentHeader("Court families", model::closeCourtPicker, enabled = !model.busy)
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (model.courtError) Text("The court family could not be read.", color = Palette.stop)
            if (model.busy || (model.courts == null && !model.courtError)) {
                Text("Reading the court records", color = Palette.quiet)
            }
            for (family in model.courts.orEmpty()) {
                Action(
                    family.title, { model.openCourt(family.id) },
                    Modifier.fillMaxWidth().testTag("court-family"), enabled = !model.busy, arrow = true,
                )
            }
        }
    }
}

@Composable
private fun LawSearchScreen(model: FamilyViewModel, words: String, change: (String) -> Unit, back: () -> Unit) {
    val focus = LocalFocusManager.current
    val result = model.lawResult
    val sent = result.sent
    val count = result.matches.size
    val status = when {
        model.lawSearchFailed -> "The search did not run."
        sent == null -> "Type a word of two or more letters."
        count == 0 -> "No match for $sent."
        count == 1 -> "1 match for $sent."
        else -> "$count matches for $sent."
    }
    Column {
        DocumentHeader("Search the law", back)
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            OutlinedTextField(
                words, change, Modifier.fillMaxWidth().testTag("law-words"),
                label = { Text("Words") }, singleLine = true, enabled = !model.searchingLaw,
            )
            Action(
                if (model.searchingLaw) "Searching" else "Search",
                {
                    focus.clearFocus()
                    model.searchLaw(words)
                },
                Modifier.fillMaxWidth(), Palette.green, enabled = !model.searchingLaw,
            )
            Text(status, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, color = Palette.quiet)
            for (match in result.matches) {
                key(match.era, match.quoteId) {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(lawCoverage(match.start, match.end, match.unused), fontWeight = FontWeight.Bold)
                        QuoteExcerpt(match.quote)
                    }
                }
            }
            Text(landLegal, color = Palette.quiet)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AboutSheet(close: () -> Unit) {
    ModalBottomSheet(
        onDismissRequest = close, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        shape = RectangleShape, containerColor = Palette.paper, contentColor = Palette.ink,
    ) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Title("About Every Heir", 30)
            Text(
                "Every Heir shows how Georgia law splits a family's land after each death. It covers Georgia law only.",
                Modifier.testTag("about-georgia"),
            )
            Text(
                "It opens on a real family from a 1924 Georgia court case. You can add a relative the record left out and see every share change.",
                Modifier.testTag("about-court"),
            )
            Text(retentionLine, Modifier.testTag("about-cleared"))
            Text("It leaves the phone only if you share or print the worksheet.", Modifier.testTag("about-export"))
            Text("The app collects no data. It has no account and sends nothing anywhere.", Modifier.testTag("about-no-data"))
            Text(disclaimer, Modifier.testTag("about-legal"), fontWeight = FontWeight.Bold)
            val underlined = TextLinkStyles(SpanStyle(textDecoration = TextDecoration.Underline))
            val privacy = buildAnnotatedString {
                withLink(LinkAnnotation.Url("https://every-heir-privacy.vercel.app/privacy", underlined)) {
                    append("Privacy policy")
                }
            }
            Text(
                privacy, Modifier.testTag("privacy-link").semantics { contentDescription = "Opens the privacy policy" },
                color = Palette.green, style = mono,
            )
            Action("Close", close, Modifier.fillMaxWidth().testTag("close-about"))
        }
    }
}

@Composable
private fun EngineCell(snapshot: FamilySnapshot?, failure: String?) {
    val line = when {
        failure != null -> "RELATE / THE STORE COULD NOT BE READ"
        snapshot == null -> "RELATE / CHECKING THIS COPY"
        snapshot.verificationFailure != null -> "RELATE ${snapshot.version} / THIS COPY DID NOT VERIFY"
        snapshot.own -> "RELATE ${snapshot.version} / RULES VERIFIED ON THIS PHONE"
        else -> "RELATE ${snapshot.version} / VERIFIED ON THIS PHONE"
    }
    val verified = snapshot != null && snapshot.verificationFailure == null && failure == null
    Label(
        line,
        Modifier.fillMaxWidth().background(Palette.panel).padding(horizontal = 12.dp, vertical = 6.dp)
            .testTag("engine-cell"),
        if (verified) Palette.lime else Palette.quietOnPanel,
    )
}

@Composable
private fun OwnersPanel(land: Land, sharePaths: (String) -> Unit) {
    when (val failure = land.readFailure) {
        is OwnerReadFailure.OutOfRange -> {
            StopCard(failure.stop)
            return
        }
        is OwnerReadFailure.Other -> {
            Text("The owners could not be read: ${failure.error}", color = Palette.stop)
            return
        }
        null -> Unit
    }
    if (land.holdings.isEmpty()) {
        Text("No owners on this date", color = Palette.quiet)
        return
    }

    // Largest share first. The sort is stable, so equal shares keep the `holdings` statement's
    // order (by owner id), as the land bar and the web page do: each row sits where its pattern
    // sits on the bar.
    val owners = land.holdings.sortedWith(compareByDescending<Holding> { it.share })
    val measurer = rememberTextMeasurer()
    val density = LocalDensity.current
    var barWidth by remember { mutableStateOf(0.0) }
    val plan = remember(land.holdings, barWidth, density) {
        LandBarPlan.of(land.holdings, barWidth) { text ->
            with(density) { measurer.measure(text, mono).size.width.toDp().value.toDouble() }
        }
    }
    val smallest = owners.last().share
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        val count = owners.size
        Title(if (count == 1) "1 owner" else "$count owners", 40, Modifier.testTag("headline"), caps = true)
        Row(
            Modifier.testTag("smallest-share").clearAndSetSemantics {
                contentDescription = "Smallest share ${smallest.spoken()}"
                stateDescription = smallest.toString()
            },
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text("Smallest share", color = Palette.quiet)
            Label("$smallest", color = Palette.ink, size = 24)
        }
    }
    LandBar(plan, owners.size, measurer, open = sharePaths) { barWidth = it }
    Text(landLegal, Modifier.testTag("land-legal-line"), fontWeight = FontWeight.Bold)
    Column(Modifier.testTag("owner-list")) {
        for (holding in owners) OwnerRow(holding, plan.patterns[holding.owner.id]) { sharePaths(holding.owner.id) }
    }
}

@Composable
private fun OwnerRow(holding: Holding, pattern: LandLayout.Pattern?, sharePaths: () -> Unit) {
    val status = holding.status
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("owner-${holding.owner.id}")
            .clickable(role = Role.Button, onClickLabel = "Show share paths", onClick = sharePaths)
            .clearAndSetSemantics {
                contentDescription = buildString {
                    append("${holding.owner.name}, ${holding.share.spoken()}")
                    append(", ${status.label}")
                    status.missing?.let { append(", $it") }
                }
            }.padding(vertical = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.Top,
    ) {
        if (pattern != null) PatternSwatch(pattern, Modifier.padding(top = 5.dp))
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(holding.owner.name)
            Text(
                status.label, color = if (status == OwnerStatus.EstateUnsettled) Palette.stop else Palette.quiet,
                fontSize = 13.sp,
            )
            status.missing?.let { Text(it, color = Palette.quiet, fontSize = 13.sp) }
        }
        Label(holding.share.toString(), color = Palette.ink, size = 15)
        Text("›", color = Palette.quiet)
    }
    HorizontalDivider(thickness = 0.5.dp, color = Palette.rule)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AddRelativeSheet(snapshot: FamilySnapshot, model: FamilyViewModel, close: () -> Unit) {
    val latest = snapshot.days.lastOrNull()?.moment
    var name by remember { mutableStateOf("") }
    var born by remember { mutableStateOf("") }
    var alive by remember { mutableStateOf(snapshot.recordDate?.toString().orEmpty()) }
    var parent by remember { mutableStateOf(latest?.id ?: snapshot.people.firstOrNull()?.id.orEmpty()) }
    var eligibility by remember { mutableStateOf<ChildEligibility?>(null) }
    // True once a child was added while this sheet is open: the button is then Close, through Undo too.
    var changed by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(model.before) { if (model.before != null) changed = true }
    var picking by remember { mutableStateOf(false) }
    val parentName = snapshot.people.firstOrNull { it.id == parent }?.name
    val canEdit = model.canEdit
    val scroll = rememberScrollState()
    val report = remember { BringIntoViewRequester() }
    LaunchedEffect(model.stop, model.before) {
        if (model.stop != null || model.before != null) {
            withFrameNanos { }
            report.bringIntoView()
        }
    }

    ModalBottomSheet(
        onDismissRequest = close, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        shape = RectangleShape, containerColor = Palette.paper, contentColor = Palette.ink, dragHandle = null,
    ) {
        val focus = LocalFocusManager.current
        Column(Modifier.fillMaxWidth().fillMaxHeight(0.94f)) {
            // Cancel until a child is added: closing then saves nothing. After an add, the change is
            // already applied and has its own Undo, so the button only closes.
            Action(
                if (changed) "Close" else "Cancel", close,
                Modifier.padding(horizontal = 16.dp, vertical = 6.dp).testTag("close-sheet"),
            )
            Column(
                Modifier.fillMaxWidth().weight(1f).verticalScroll(scroll).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(18.dp),
            ) {
                Title("Add a relative", 30)
                Text("A child of someone in this family. Every death settles again.", color = Palette.quiet)
                Action(
                    "A child nobody listed",
                    {
                        focus.clearFocus()
                        name = "a child nobody listed"
                        parent = latest?.id ?: parent
                        eligibility = null
                        born = ""
                        alive = snapshot.recordDate?.toString().orEmpty()
                    },
                    Modifier.fillMaxWidth().testTag("preset-child"), enabled = canEdit,
                )
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    EditField(name, { name = it }, "Name or role", "a child nobody listed", "field-name", canEdit,
                        privateInput = true)
                    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        MicroLabel("Child of")
                        Box {
                            val label = parentName ?: "Child of"
                            Action(label, { picking = true }, Modifier.fillMaxWidth().testTag("picker-parent")
                                .semantics { contentDescription = "Child of $label" }, enabled = canEdit)
                            DropdownMenu(expanded = picking, onDismissRequest = { picking = false }) {
                                for (person in snapshot.people.sortedBy { it.name }) {
                                    DropdownMenuItem(
                                        text = { Text(person.name) },
                                        onClick = {
                                            if (parent != person.id) eligibility = null
                                            parent = person.id
                                            picking = false
                                        },
                                        modifier = Modifier.heightIn(min = 48.dp),
                                    )
                                }
                            }
                        }
                    }
                    if (parentName != null) {
                        Text(
                            OwnFamilyEntry.eligibilityQuestion(name.trim().ifEmpty { "this person" }, parentName),
                            Modifier.testTag("eligibility-question"),
                        )
                        Row(Modifier.fillMaxWidth().selectableGroup()) {
                            for (answer in ChildEligibility.entries) {
                                val selected = eligibility == answer
                                Row(
                                    Modifier.weight(1f).heightIn(min = 48.dp)
                                        .testTag("eligible-${answer.name.lowercase()}")
                                        .selectable(selected = selected, enabled = canEdit, role = Role.RadioButton) {
                                            focus.clearFocus()
                                            eligibility = answer
                                        },
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    RadioButton(selected = selected, onClick = null, enabled = canEdit)
                                    Text(answer.name)
                                }
                            }
                        }
                    }
                    EditField(born, { born = it }, "Born (year, if known)", "1905", "field-born", canEdit, KeyboardType.Number)
                    EditField(alive, { alive = it }, "Alive on (year-month-day)", "1923-01-27", "field-alive", canEdit)
                }
                Action(
                    if (model.busy) "Settling" else "Add",
                    {
                        focus.clearFocus()
                        model.add(name, parent, born, alive, eligibility)
                    },
                    Modifier.fillMaxWidth().testTag("add-button"), Palette.green, canEdit,
                )
                model.stop?.let { StopCard(it, Modifier.bringIntoViewRequester(report)) }
                val before = model.before
                val after = snapshot.days.lastOrNull()?.holdings
                if (before != null && after != null) {
                    ChangeList(before, after, Modifier.bringIntoViewRequester(report))
                    Action("Undo", model::undo, Modifier.fillMaxWidth().testTag("undo-button"),
                        enabled = canEdit && snapshot.canUndo)
                }
            }
        }
    }
}

@OptIn(ExperimentalComposeUiApi::class)
private val noKeyboardLearning = PlatformTextInputInterceptor { request, next ->
    next.startInputMethod(PlatformTextInputMethodRequest { info ->
        request.createInputConnection(info).also {
            info.imeOptions = info.imeOptions or EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
        }
    })
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
internal fun EditField(
    value: String, change: (String) -> Unit, label: String, placeholder: String, tag: String, enabled: Boolean,
    keyboard: KeyboardType = KeyboardType.Text, privateInput: Boolean = false,
) {
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        MicroLabel(label)
        val field: @Composable () -> Unit = {
            OutlinedTextField(
                value, change,
                Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag(tag).semantics { contentDescription = label },
                enabled = enabled, placeholder = { Text(placeholder) }, singleLine = true,
                shape = RectangleShape, keyboardOptions = KeyboardOptions(keyboardType = keyboard),
            )
        }
        if (privateInput) InterceptPlatformTextInput(noKeyboardLearning, field) else field()
    }
}

@Composable
private fun ChangeList(before: List<Holding>, after: List<Holding>, summaryModifier: Modifier) {
    val old = before.associateBy { it.owner.id }
    val rows = after.mapNotNull { row ->
        val prior = old[row.owner.id]?.share
        if (prior == null || row.share < prior) row to prior else null
    }
    val added = rows.count { it.second == null }
    val smaller = rows.size - added
    val summary = if (smaller == 1) "1 owner got smaller" else "$smaller owners got smaller"
    Column(
        Modifier.fillMaxWidth().testTag("change-list").background(Palette.soft).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Title(if (added == 0) summary else "$summary. $added new.", 24, summaryModifier.testTag("change-summary"))
        for ((row, prior) in rows) {
            val share = row.share
            val spoken = if (prior == null) "new, ${share.spoken()}" else "${prior.spoken()} to ${share.spoken()}"
            Row(
                Modifier.fillMaxWidth().heightIn(min = 48.dp).clearAndSetSemantics {
                    contentDescription = "${row.owner.name}, $spoken"
                },
                horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(row.owner.name, Modifier.weight(1f))
                if (prior == null) Label("new", color = Palette.green) else {
                    Label(prior.toString(), size = 15)
                    Label("to")
                }
                Label(share.toString(), color = Palette.ink, size = 15)
            }
        }
    }
}

/**
 * A refusal: its code, the catalog's reason and fix, and the engine's detail. The own-family form,
 * like the web's, adds the "Shares stopped" [heading] and has no closing line.
 */
@Composable
internal fun StopCard(
    stop: FamilyStore.Stop, modifier: Modifier = Modifier, heading: String? = null, keptLine: Boolean = true,
) = StopCard(listOf(stop), modifier, heading, keptLine)

@Composable
private fun StopCard(
    stops: List<FamilyStore.Stop>, modifier: Modifier = Modifier, heading: String? = null, keptLine: Boolean = true,
) {
    Column(
        modifier.fillMaxWidth().border(2.dp, Palette.stop).padding(12.dp)
            .semantics { liveRegion = LiveRegionMode.Polite }.testTag("stop-card"),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        if (heading != null) Text(heading, color = Palette.stop, fontWeight = FontWeight.Bold)
        for (stop in stops.distinctBy { it.code }) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(18.dp).background(Palette.stop), contentAlignment = Alignment.Center) {
                    Box(Modifier.size(10.dp, 2.5.dp).background(Palette.paper))
                }
                Label(stop.code, color = Palette.stop, size = 15)
            }
            Text(stop.reason)
            if (stop.fix.isNotEmpty()) Text(stop.fix)
            if (stop.detail != stop.reason) Text(stop.detail, color = Palette.quiet, fontSize = 13.sp)
        }
        if (keptLine) Text("Nothing was saved. The last good result stays.", color = Palette.quiet, fontSize = 14.sp)
    }
}

@Composable
private fun AsOfRefusalCard(refusal: AsOfRefusal) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        for (range in refusal.ranges) Text(range)
        StopCard(refusal.stop, keptLine = false)
    }
}

@Composable
private fun WorksheetScreen(worksheet: OpenWorksheet, share: WorksheetShare, launchShare: (Intent) -> Unit, back: () -> Unit) {
    val context = LocalContext.current
    val (snapshot, land, made, text) = worksheet
    var exportError by rememberSaveable { mutableStateOf(false) }
    Column {
        DocumentHeader("Worksheet", back)
        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp),
        ) {
            if (snapshot.own) Text(worksheetPrivacyLine, Modifier.testTag("worksheet-privacy"), fontWeight = FontWeight.Bold)
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Title(snapshot.worksheetTitle, 24)
                Text("As of ${land.day}")
            }
            val refusal = land.asOfRefusal
            if (refusal == null) {
                MicroLabel("Owners")
                for (holding in land.holdings) {
                    HoldingPaths(
                        holding, "sheet-owner-${holding.owner.id}", snapshot::assumptions, snapshot::noSpouse, worksheet = true,
                    )
                }
                LimitLine()
            } else {
                AsOfRefusalCard(refusal)
            }
            if (snapshot.own) DeedsLine()
            val questions = LawyerQuestions.forWorksheet(snapshot, land)
            if (questions.isNotEmpty()) {
                Column(Modifier.testTag("lawyer-questions"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    MicroLabel(questionsHeading)
                    for (question in questions) Text(question, Modifier.testTag("lawyer-question"))
                }
            }
            Column(Modifier.testTag("store-hash"), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Label("Made $made on Relate ${snapshot.version}")
                Label("Store SHA-256 ${snapshot.storeHash}")
            }
            Text(legalFooter, Modifier.testTag("legal-line"), fontWeight = FontWeight.Bold)
        }
        val problem = when {
            share.cleanupFailed -> "The worksheet PDF could not be cleared from this phone."
            exportError -> "The worksheet could not be made."
            else -> null
        }
        if (problem != null) Text(problem, Modifier.padding(horizontal = 16.dp), color = Palette.stop)
        BottomActions {
            Action("Share", { exportError = !share.start(WorksheetPdf(context, text), launchShare) },
                Modifier.weight(1f).testTag("share-pdf"), Palette.ink, enabled = !share.active)
            Action("Print", { exportError = !printWorksheet(context, WorksheetPdf(context, text)) },
                Modifier.weight(1f).testTag("print-pdf"), Palette.slate)
        }
    }
}

@Composable
private fun SharePathsScreen(
    holding: Holding, assumptions: (Transfer) -> List<String>, noSpouse: (Transfer) -> String?, back: () -> Unit,
) {
    Column {
        DocumentHeader("Share paths", back)
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp)) {
            HoldingPaths(holding, "share-paths", assumptions, noSpouse)
        }
    }
}

@Composable
internal fun DocumentHeader(title: String, back: () -> Unit, enabled: Boolean = true) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically,
    ) {
        Action("Back", back, enabled = enabled)
        Text(title, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun HoldingPaths(
    holding: Holding, tag: String, assumptions: (Transfer) -> List<String>, noSpouse: (Transfer) -> String?,
    worksheet: Boolean = false,
) {
    Column(
        Modifier.fillMaxWidth().testTag(tag).border(1.dp, Palette.rule).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(holding.owner.name, Modifier.weight(1f), fontWeight = FontWeight.Bold)
            Label(holding.share.toString(),
                Modifier.clearAndSetSemantics { contentDescription = holding.share.spoken() }, Palette.ink, 15)
        }
        if (!worksheet && holding.owner.diedUnsettled) Text(holding.status.label, color = Palette.stop, fontSize = 13.sp)
        if (holding.paths.size > 1) {
            // The total first, as the page's lime bar: each line's share adding to the owner's.
            val products = holding.paths.map { it.share }
            Label(
                PathArithmetic.sum(products, holding.share),
                Modifier.fillMaxWidth().background(Palette.lime).padding(8.dp).testTag("path-sum").clearAndSetSemantics {
                    contentDescription = PathArithmetic.sum(products, holding.share, { it.spoken() }, "plus", "equals")
                },
                Palette.ink, 13,
            )
        }
        for ((index, path) in holding.paths.withIndex()) {
            val arithmetic = path.arithmetic
            val shown = arithmetic.transfers()
            val said = arithmetic.transfers({ it.spoken() }, "times")
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                if (holding.paths.size > 1) Label("Line ${index + 1} of ${holding.paths.size}")
                for ((step, transfer) in path.transfers.withIndex()) {
                    Text(transfer.passage(transfer.share.toString()), Modifier.clearAndSetSemantics {
                        contentDescription = transfer.passage(transfer.share.spoken())
                    }, fontSize = 14.sp)
                    Label(shown[step], Modifier.testTag("path-step-arithmetic").clearAndSetSemantics {
                        contentDescription = said[step]
                    }, Palette.ink, 13)
                    Text(transfer.deathText(), color = Palette.quiet, fontSize = 13.sp)
                    QuoteExcerpt(transfer.quote)
                    val assumed = assumptions(transfer)
                    if (noSpouse(transfer) != null || assumed.isNotEmpty()) {
                        Label(assumptionsHeading.uppercase(), Modifier.testTag("assumptions-heading"))
                    }
                    noSpouse(transfer)?.let {
                        Text(it, Modifier.testTag("link-no-spouse"), color = Palette.quiet, fontSize = 13.sp)
                    }
                    for (line in assumed) {
                        Text(line, Modifier.testTag("link-assumption"), color = Palette.quiet, fontSize = 13.sp)
                    }
                }
                Label(arithmetic.equation(), Modifier.testTag("path-equation").clearAndSetSemantics {
                    contentDescription = arithmetic.equation({ it.spoken() }, "times", "equals")
                }, Palette.ink, 13)
            }
        }
        val missing = holding.missing
        if (worksheet && missing.isNotEmpty()) {
            MicroLabel("Facts still missing")
            for (line in missing) Text(line)
        }
    }
}

@Composable
private fun QuoteExcerpt(quote: StatuteQuote) {
    var showVerbatim by rememberSaveable { mutableStateOf(false) }
    Column(Modifier.testTag("quote-excerpt"), verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text("\"${quote.readingText}\"", color = Palette.quiet, fontSize = 13.sp, fontStyle = FontStyle.Italic)
        Row(
            Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            val citation = buildAnnotatedString {
                withLink(LinkAnnotation.Url(quote.url, TextLinkStyles(SpanStyle(textDecoration = TextDecoration.Underline)))) {
                    append(quote.cite)
                }
            }
            Text(citation, Modifier.weight(1f), color = Palette.green, style = mono)
            TextButton(onClick = { showVerbatim = true }) { Text("Text as scanned") }
        }
    }
    if (showVerbatim) {
        AlertDialog(
            onDismissRequest = { showVerbatim = false },
            containerColor = Palette.paper,
            title = { Text(quote.cite) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) { Text(quote.text) }
            },
            confirmButton = { TextButton(onClick = { showVerbatim = false }) { Text("Close") } },
        )
    }
}

@Composable
private fun BottomActions(content: @Composable RowScope.() -> Unit) {
    HorizontalDivider(color = Palette.ink)
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp), content = content,
    )
}

@Composable
internal fun MicroLabel(text: String) = Label(text.uppercase())

@Composable
private fun LimitLine() = Text(limitLine, Modifier.testTag("limit-line"), color = Palette.quiet, fontSize = 14.sp)

@Composable
private fun DeedsLine() = Text(deedsLine, Modifier.testTag("deeds-line"), color = Palette.quiet, fontSize = 14.sp)
