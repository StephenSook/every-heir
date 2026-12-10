package com.stephensookra.everyheir

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.stephensookra.everyheir.core.StateFamily
import com.stephensookra.everyheir.core.StateTract
import com.stephensookra.everyheir.core.StateWorksheet
import com.stephensookra.everyheir.core.States
import com.stephensookra.everyheir.core.Statute
import com.stephensookra.everyheir.engine.OwnFamilyEntry
import com.stephensookra.everyheir.engine.RefusalCopy
import com.stephensookra.everyheir.engine.StateLand
import java.time.LocalDate
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

internal const val stateLegal = "Land follows the law of the state it is in. Not legal advice."
private const val workedTitle = "Georgia and Florida worked example"
private const val ownTitle = "Your land shares"
private val usualShareStates = setOf("NC", "SC", "TX", "VA", "AL")

/**
 * "Land in other states": the web's state land page on the phone. The worked example, and a family
 * entered on "Start your own family" with its land in any of the eight states. The core's state
 * engine works the shares out on the phone, from the bundled rule files.
 */
@Composable
internal fun StateLandScreen(model: FamilyViewModel, back: () -> Unit, startOwn: () -> Unit) {
    var view by rememberSaveable { mutableStateOf("menu") }
    BackHandler(view != "menu") { view = "menu" }
    val assets = LocalContext.current.assets
    val catalog = remember { runCatching { RefusalCopy.load(assets) }.getOrDefault(emptyMap()) }
    when (view) {
        "worked" -> {
            val worked = remember { StateLand.worked(assets) }
            Column {
                DocumentHeader(workedTitle, { view = "menu" })
                StateWorksheetView(
                    workedTitle, worked.family, worked.asOf, catalog,
                    intro = listOf("This worked example uses a family made for the calculation. It has no court case.", worked.basis),
                )
            }
        }
        "own" -> Column {
            DocumentHeader(ownTitle, { view = "menu" })
            OwnStateLand(model, catalog, startOwn)
        }
        else -> Column {
            DocumentHeader("Land in other states", back)
            StateMenu(open = { view = it })
        }
    }
}

@Composable
private fun StateMenu(open: (String) -> Unit) {
    val assets = LocalContext.current.assets
    val states = remember { runCatching { StateLand.book(assets).worksheetStates }.getOrNull() }
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Title("Land in eight states", 32, Modifier.testTag("state-menu-title"))
        Text(stateLegal)
        Text("Each state has its own rules for who inherits land when there is no will.")
        if (states == null) {
            Text("The state rules could not be read.", color = Palette.stop)
        } else {
            Column(Modifier.testTag("state-list"), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                for (state in states) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text(States.names.getValue(state), Modifier.weight(1f), fontWeight = FontWeight.Bold)
                        Label(if (state == States.georgia) "Court-checked" else "Statute-checked")
                    }
                }
            }
        }
        Action(workedTitle, { open("worked") }, Modifier.fillMaxWidth().testTag("state-worked"), arrow = true, enabled = states != null)
        Action("Your family's land in a state", { open("own") }, Modifier.fillMaxWidth().testTag("state-own"), arrow = true,
            enabled = states != null)
    }
}

/** The worksheet for one family: a date to check, then each tract's owners or the reason it shows none. */
@Composable
private fun StateWorksheetView(
    title: String, family: StateFamily, initialDate: String, catalog: Map<String, RefusalCopy>,
    intro: List<String> = emptyList(), modifier: Modifier = Modifier,
) {
    val assets = LocalContext.current.assets
    val focus = LocalFocusManager.current
    val scope = rememberCoroutineScope()
    var date by rememberSaveable(family) { mutableStateOf(initialDate) }
    var sheet by remember(family) { mutableStateOf<StateWorksheet?>(null) }
    var error by remember(family) { mutableStateOf<String?>(null) }
    var busy by remember(family) { mutableStateOf(false) }
    fun check(asOf: String) {
        busy = true
        error = null
        scope.launch {
            val result = withContext(Dispatchers.Default) { runCatching { StateLand.read(assets, family, asOf) } }
            busy = false
            when (val read = result.getOrNull()) {
                is StateLand.Read.Shares -> sheet = read.worksheet
                is StateLand.Read.Refused -> error = read.messages.firstOrNull()
                    ?: read.codes.firstOrNull()?.let { "The shares could not be read for that date ($it)." }
                null -> error = "The shares could not be read for that date."
            }
        }
    }
    LaunchedEffect(family) { check(initialDate) }
    Column(
        modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Title(title, 28, Modifier.testTag("state-sheet-title"))
        for (line in intro) Text(line)
        Text(stateLegal, fontWeight = FontWeight.Bold)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            OutlinedTextField(
                date, { date = it }, Modifier.weight(1f).testTag("state-date"), label = { Text("Date to check") },
                singleLine = true, enabled = !busy, placeholder = { Text("YYYY-MM-DD") },
            )
            Action("Check date", {
                focus.clearFocus()
                check(date.trim())
            }, Modifier.testTag("state-check-date"), Palette.green, enabled = !busy && date.isNotBlank())
        }
        error?.let { Text(it, Modifier.testTag("state-error"), color = Palette.stop) }
        val shown = sheet
        if (shown == null) {
            if (error == null) Text("Working out the shares", color = Palette.quiet)
        } else {
            Text(
                "Shares on ${shown.asOf}", Modifier.testTag("state-as-of").semantics { liveRegion = LiveRegionMode.Polite },
                fontWeight = FontWeight.Bold,
            )
            for (tract in shown.tracts) key(tract.id) { TractCard(tract, shown, catalog) }
        }
    }
}

@Composable
private fun TractCard(tract: StateTract, sheet: StateWorksheet, catalog: Map<String, RefusalCopy>) {
    Column(
        Modifier.fillMaxWidth().border(1.dp, Palette.rule).padding(12.dp).testTag("state-tract-${tract.id}"),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        MicroLabel(States.names[tract.state] ?: tract.state)
        Title(tract.name, 22)
        Text(
            if (tract.state == States.georgia) "Georgia engine, checked against court cases." else "Statute-checked. No court cases yet.",
            color = Palette.quiet, fontSize = 14.sp,
        )
        when (tract) {
            is StateTract.Stopped -> {
                Text("Shares stopped", color = Palette.stop, fontWeight = FontWeight.Bold)
                if (tract.entry) {
                    Text(tract.stop.about?.let { "A fact about $it could not be entered." } ?: "A fact for this state could not be entered.")
                } else {
                    tract.stop.about?.let { Text("At $it's death.") }
                }
                StopReasons(tract.stop.codes, tract.state, catalog)
            }
            is StateTract.Shares -> {
                if (tract.owners.isEmpty()) Text("No recorded owners.")
                for (owner in tract.owners) {
                    Column(Modifier.testTag("state-owner-${tract.id}-${owner.owner}"), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(sheet.name(owner.owner), Modifier.weight(1f), fontWeight = FontWeight.Bold)
                            Text(
                                "${owner.share.num}/${owner.share.den}", Modifier.testTag("state-share-${tract.id}-${owner.owner}"),
                                fontWeight = FontWeight.Bold, fontSize = 18.sp,
                            )
                        }
                        val statutes = owner.lines.flatMap { it.steps }.map { it.statute }.distinctBy { it.key }
                        if (statutes.isEmpty()) Text("Original holding.", color = Palette.quiet)
                        for (statute in statutes) StatuteLine(statute)
                    }
                }
                if (tract.methodQuotes.isNotEmpty()) {
                    MicroLabel("How the shares divide")
                    for (quote in tract.methodQuotes) StatuteLine(quote)
                }
                tract.later?.let { later ->
                    Text("A later death is not worked out", color = Palette.stop, fontWeight = FontWeight.Bold)
                    later.about?.let { Text("At $it's death.") }
                    StopReasons(later.codes, tract.state, catalog)
                }
            }
        }
    }
}

/** A statute line: its cite, linked to its source, and the line itself. */
@Composable
private fun StatuteLine(statute: Statute) {
    Column(Modifier.testTag("state-statute"), verticalArrangement = Arrangement.spacedBy(3.dp)) {
        val citation = buildAnnotatedString {
            withLink(LinkAnnotation.Url(statute.url, TextLinkStyles(SpanStyle(textDecoration = TextDecoration.Underline)))) {
                append(statute.cite)
            }
        }
        Text(citation, color = Palette.green, style = mono)
        Text("\"${statute.readingText}\"", color = Palette.quiet, fontSize = 13.sp, fontStyle = FontStyle.Italic)
    }
}

@Composable
private fun StopReasons(codes: List<String>, state: String, catalog: Map<String, RefusalCopy>) {
    for (code in codes.distinct()) {
        Column(Modifier.fillMaxWidth().border(2.dp, Palette.stop).padding(10.dp).testTag("state-stop"),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(StateLand.reason(code, state, catalog))
            Label(code, color = Palette.stop, size = 14)
        }
    }
}

/**
 * A family entered on "Start your own family", with its land in a chosen state. The state rules ask
 * more than the Georgia form does: each person's birth, and for each person who died, whether the
 * family list is complete and what the estate record shows.
 */
@Composable
private fun OwnStateLand(model: FamilyViewModel, catalog: Map<String, RefusalCopy>, startOwn: () -> Unit) {
    val assets = LocalContext.current.assets
    val states = remember { StateLand.book(assets).worksheetStates }
    val checked = remember(model.ownDraft, model.electionEras) { model.ownDraft.check(model.electionEras.orEmpty()) }
    var facts by remember { mutableStateOf(StateLand.Facts()) }
    var date by rememberSaveable { mutableStateOf(LocalDate.now().toString()) }
    var asked by remember { mutableStateOf<Pair<StateFamily, String>?>(null) }
    val calls = (checked as? OwnFamilyEntry.Checked.Ready)?.calls
    if (calls == null || calls.stop != null) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text("Enter the family on \"Start your own family\" first. Then come back here and pick the state the land is in.")
            Action("Start your own family", startOwn, Modifier.fillMaxWidth().testTag("state-start-own"), arrow = true)
        }
        return
    }
    val people = calls.entries.filterIsInstance<com.stephensookra.everyheir.engine.StoreRunner.Entry.Person>().map { it.person }
    val tractName = calls.entries.filterIsInstance<com.stephensookra.everyheir.engine.StoreRunner.Entry.Holding>()
        .firstOrNull()?.holding?.tractName.orEmpty()
    val shown = asked
    if (shown != null) {
        Column {
            Action("Change the answers", { asked = null }, Modifier.padding(horizontal = 16.dp).fillMaxWidth().testTag("state-change"))
            StateWorksheetView(ownTitle, shown.first, shown.second, catalog)
        }
        return
    }
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(stateLegal, fontWeight = FontWeight.Bold)
        Choice(
            "State the land is in", "state-pick", facts.state, states.map { it to States.names.getValue(it) }, enabled = true,
        ) { facts = facts.copy(state = it, homestead = emptyMap(), parents = emptyMap(), survival = emptyMap()) }
        for (person in people) {
            key(person.id) {
                Column(Modifier.fillMaxWidth().border(1.dp, Palette.rule).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(person.name, fontWeight = FontWeight.Bold)
                    OutlinedTextField(
                        facts.born[person.id].orEmpty(), { facts = facts.copy(born = facts.born + (person.id to it)) },
                        Modifier.fillMaxWidth().testTag("state-born-${person.id}"), singleLine = true,
                        label = { Text("Born (a year or YYYY-MM-DD)") },
                    )
                    if (person.died != null) {
                        YesNo("Are all of ${person.name}'s children, grandchildren and later generations listed?",
                            "state-complete-${person.id}", facts.complete[person.id]) {
                            facts = facts.copy(complete = facts.complete.with(person.id, it))
                        }
                        if (facts.state in usualShareStates) {
                            YesNo("Does ${person.name}'s estate record show that nothing changes the usual land shares?",
                                "state-rights-${person.id}", facts.rights[person.id]) {
                                facts = facts.copy(rights = facts.rights.with(person.id, it))
                            }
                        }
                        if (facts.state == "AL") {
                            YesNo("Are all of ${person.name}'s parents who could inherit entered, each with a child link to ${person.name}?",
                                "state-parents-${person.id}", facts.parents[person.id]) {
                                facts = facts.copy(parents = facts.parents.with(person.id, it))
                            }
                            YesNo(
                                "Does ${person.name}'s estate record show that each surviving heir lived at least five days after the death," +
                                    " counted as Ala. Code § 43-8-1(4) says?",
                                "state-survival-${person.id}", facts.survival[person.id],
                            ) { facts = facts.copy(survival = facts.survival.with(person.id, it)) }
                        }
                        if (facts.state == "FL") {
                            YesNo("Was $tractName ${person.name}'s homestead at death?", "state-homestead-${person.id}",
                                facts.homestead[person.id]) { facts = facts.copy(homestead = facts.homestead.with(person.id, it)) }
                        }
                    }
                }
            }
        }
        OutlinedTextField(date, { date = it }, Modifier.fillMaxWidth().testTag("state-own-date"), singleLine = true,
            label = { Text("Date to check") })
        if (facts.bornProblem) Text("Enter each birth as a year, such as 1950, or as YYYY-MM-DD.", color = Palette.stop)
        Action("Work out shares", { asked = facts.family(calls) to date.trim() },
            Modifier.fillMaxWidth().testTag("state-work-out"), Palette.green, enabled = !facts.bornProblem && date.isNotBlank())
    }
}

private fun Map<String, Boolean>.with(id: String, value: Boolean?) = if (value == null) this - id else this + (id to value)

@Composable
private fun YesNo(question: String, tag: String, value: Boolean?, change: (Boolean?) -> Unit) {
    Choice(
        question, tag, when (value) { true -> "yes"; false -> "no"; null -> "" },
        listOf("" to "Not sure", "yes" to "Yes", "no" to "No"), enabled = true, plainLabel = true,
    ) { change(when (it) { "yes" -> true; "no" -> false; else -> null }) }
}
