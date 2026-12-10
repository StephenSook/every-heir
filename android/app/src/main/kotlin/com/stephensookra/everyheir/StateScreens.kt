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
import androidx.compose.runtime.produceState
import androidx.compose.runtime.saveable.listSaver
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
import kotlinx.coroutines.withContext

internal const val stateLegal = "Land follows the law of the state it is in. Not legal advice."
private const val workedTitle = "Georgia and Florida worked example"
private const val ownTitle = "Your land shares"
// The states whose rules read the usual-shares answer (state-family-fields.tsx): New York for a
// spouse under EPTL 5-1.2, the others for their ordinary outright shares.
private val usualShareStates = setOf("NY", "NC", "SC", "TX", "VA", "AL")
private const val newYorkNote = "For New York land, this includes N.Y. EPTL § 5-1.2, which can bar a spouse, for example after a " +
    "divorce, a final separation judgment against the spouse, abandonment or a failure to support."

/**
 * "Land in other states": the web's state land page on the phone. The worked example, and a family
 * entered on "Start your own family" with its land in any of the eight states. The core's state
 * engine works the shares out on the phone, from the bundled rule files.
 */
@Composable
internal fun StateLandScreen(model: FamilyViewModel, back: () -> Unit, editFamily: () -> Unit) {
    var view by rememberSaveable { mutableStateOf("menu") }
    BackHandler(view != "menu") { view = "menu" }
    val assets = LocalContext.current.assets
    val catalog = remember { runCatching { RefusalCopy.load(assets) }.getOrDefault(emptyMap()) }
    when (view) {
        "worked" -> Column {
            DocumentHeader(workedTitle, { view = "menu" })
            // Read off the main thread; a missing or broken file shows as an error, not a crash.
            val worked by produceState<Result<StateLand.Worked>?>(null) {
                value = withContext(Dispatchers.IO) { runCatching { StateLand.worked(assets) } }
            }
            val read = worked
            if (read == null) {
                Text("Reading the worked example", Modifier.padding(16.dp), color = Palette.quiet)
            } else {
                val example = read.getOrNull()
                if (example == null) {
                    Text("The worked example could not be read.", Modifier.padding(16.dp).testTag("state-error"), color = Palette.stop)
                } else {
                    StateWorksheetView(
                        workedTitle, example.family, example.asOf, catalog,
                        intro = listOf("This worked example uses a family made for the calculation. It has no court case.", example.basis),
                    )
                }
            }
        }
        "own" -> Column {
            DocumentHeader(ownTitle, { view = "menu" })
            OwnStateLand(model, catalog, editFamily)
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
    // The rule files are read and checked once, off the main thread.
    val loaded by produceState<Result<List<String>>?>(null) {
        value = withContext(Dispatchers.Default) { runCatching { StateLand.book(assets).worksheetStates } }
    }
    val states = loaded?.getOrNull()
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Title("Land in eight states", 32, Modifier.testTag("state-menu-title"))
        Text(stateLegal)
        Text("Each state has its own rules for who inherits land when there is no will.")
        if (loaded == null) {
            Text("Reading the state rules", color = Palette.quiet)
        } else if (states == null) {
            Text("The state rules could not be read.", Modifier.testTag("state-error"), color = Palette.stop)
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
internal fun StateWorksheetView(
    title: String, family: StateFamily, initialDate: String, catalog: Map<String, RefusalCopy>,
    intro: List<String> = emptyList(), modifier: Modifier = Modifier,
) {
    val assets = LocalContext.current.assets
    val focus = LocalFocusManager.current
    // The typed date and the date last checked are both kept across a rotation, so the shares shown
    // are always the ones for the date they name.
    // Saved under the family's identity: a date saved for one family is never restored for another,
    // even when the process was killed and the screen comes back with a different family.
    val identity = remember(family) { StateLand.identity(family.toString()) }
    var date by rememberSaveable(family, key = "state-date-$identity") { mutableStateOf(initialDate) }
    var checked by rememberSaveable(family, key = "state-checked-$identity") { mutableStateOf(initialDate) }
    var sheet by remember(family) { mutableStateOf<StateWorksheet?>(null) }
    var error by remember(family) { mutableStateOf<String?>(null) }
    var busy by remember(family) { mutableStateOf(false) }
    LaunchedEffect(family, checked) {
        busy = true
        error = null
        val result = withContext(Dispatchers.Default) { runCatching { StateLand.read(assets, family, checked) } }
        busy = false
        when (val read = result.getOrNull()) {
            is StateLand.Read.Shares -> sheet = read.worksheet
            is StateLand.Read.Refused -> {
                // A refused date shows no shares: the last date's shares would read as this date's.
                sheet = null
                error = read.messages.firstOrNull() ?: read.codes.firstOrNull()?.let { "The shares could not be read for that date ($it)." }
            }
            null -> {
                sheet = null
                error = "The shares could not be read for that date."
            }
        }
    }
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
                checked = date.trim()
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
private fun OwnStateLand(model: FamilyViewModel, catalog: Map<String, RefusalCopy>, editFamily: () -> Unit) {
    val assets = LocalContext.current.assets
    val loaded by produceState<Result<List<String>>?>(null) {
        value = withContext(Dispatchers.Default) { runCatching { StateLand.book(assets).worksheetStates } }
    }
    val checked = remember(model.ownDraft, model.electionEras) { model.ownDraft.check(model.electionEras.orEmpty()) }
    val calls = (checked as? OwnFamilyEntry.Checked.Ready)?.calls
    if (calls == null || calls.stop != null) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text("Enter the family on \"Start your own family\" first. Then come back here and pick the state the land is in.")
            // The form opens on what was already typed, as the family is not finished yet.
            Action("Enter your family", editFamily, Modifier.fillMaxWidth().testTag("state-start-own"), arrow = true)
        }
        return
    }
    val states = loaded?.getOrNull()
    if (states == null) {
        Text(
            if (loaded == null) "Reading the state rules" else "The state rules could not be read.",
            Modifier.padding(16.dp), color = if (loaded == null) Palette.quiet else Palette.stop,
        )
        return
    }
    // The answers, the date and whether the shares are showing are kept across a rotation, saved under
    // this family's identity, so a different family never opens on them.
    val identity = remember(calls) { StateLand.identity(calls.entries.toString()) }
    var facts by rememberSaveable(calls, stateSaver = factsSaver, key = "state-facts-$identity") { mutableStateOf(StateLand.Facts()) }
    var date by rememberSaveable(calls, key = "state-own-date-$identity") { mutableStateOf(LocalDate.now().toString()) }
    var askedDate by rememberSaveable(calls, key = "state-asked-$identity") { mutableStateOf<String?>(null) }
    val people = calls.entries.filterIsInstance<com.stephensookra.everyheir.engine.StoreRunner.Entry.Person>().map { it.person }
    val shownDate = askedDate
    if (shownDate != null) {
        val family = remember(facts, calls) { facts.family(calls) }
        Column {
            Action(
                "Change the answers", { askedDate = null },
                Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp).fillMaxWidth().testTag("state-change"),
            )
            StateWorksheetView(ownTitle, family, shownDate, catalog)
        }
        return
    }
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(stateLegal, fontWeight = FontWeight.Bold)
        // Opens "Start your own family" on this family, with nothing cleared.
        Action("Edit the family", editFamily, Modifier.fillMaxWidth().testTag("state-edit-family"), arrow = true)
        Choice(
            "State the land is in", "state-pick", facts.state, states.map { it to States.names.getValue(it) }, enabled = true,
        ) { facts = facts.withState(it) }
        for (person in people) {
            key(person.id) {
                Column(Modifier.fillMaxWidth().border(1.dp, Palette.rule).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(person.name, fontWeight = FontWeight.Bold)
                    OutlinedTextField(
                        facts.born[person.id].orEmpty(), { facts = facts.copy(born = facts.born + (person.id to it)) },
                        Modifier.fillMaxWidth().testTag("state-born-${person.id}"), singleLine = true,
                        label = { Text("Born (a year or YYYY-MM-DD)") },
                    )
                    YesNo("Are all of ${person.name}'s children, grandchildren and later generations listed?",
                        "state-complete-${person.id}", facts.complete[person.id]) {
                        facts = facts.copy(complete = facts.complete.with(person.id, it))
                    }
                    if (person.died != null) {
                        if (facts.state in usualShareStates) {
                            YesNo("Does ${person.name}'s estate record show that nothing changes the usual land shares?",
                                "state-rights-${person.id}", facts.rights[person.id]) {
                                facts = facts.copy(rights = facts.rights.with(person.id, it))
                            }
                            if (facts.state == "NY") {
                                Text(newYorkNote, Modifier.testTag("state-ny-note"), color = Palette.quiet, fontSize = 14.sp)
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
                            YesNo("Was this tract ${person.name}'s homestead at death?", "state-homestead-${person.id}",
                                facts.homestead[person.id]) { facts = facts.copy(homestead = facts.homestead.with(person.id, it)) }
                        }
                    }
                }
            }
        }
        OutlinedTextField(date, { date = it }, Modifier.fillMaxWidth().testTag("state-own-date"), singleLine = true,
            label = { Text("Date to check") })
        if (facts.bornProblem) Text("Enter each birth as a year, such as 1950, or as YYYY-MM-DD.", color = Palette.stop)
        Action("Work out shares", { askedDate = date.trim() },
            Modifier.fillMaxWidth().testTag("state-work-out"), Palette.green, enabled = !facts.bornProblem && date.isNotBlank())
    }
}

private fun Map<String, Boolean>.with(id: String, value: Boolean?) = if (value == null) this - id else this + (id to value)

/** Each answer map as a flat list of strings, which a saved state can hold. */
private val factsSaver = listSaver<StateLand.Facts, Any>(
    save = { f ->
        fun flags(map: Map<String, Boolean>) = ArrayList(map.flatMap { (id, value) -> listOf(id, if (value) "yes" else "no") })
        listOf(
            f.state, ArrayList(f.born.flatMap { (id, text) -> listOf(id, text) }),
            flags(f.complete), flags(f.rights), flags(f.parents), flags(f.survival), flags(f.homestead),
        )
    },
    restore = { saved ->
        fun pairs(item: Any) = (item as List<*>).map { it as String }.chunked(2)
        fun flags(item: Any) = pairs(item).associate { (id, value) -> id to (value == "yes") }
        StateLand.Facts(
            saved[0] as String, pairs(saved[1]).associate { (id, text) -> id to text },
            flags(saved[2]), flags(saved[3]), flags(saved[4]), flags(saved[5]), flags(saved[6]),
        )
    },
)

@Composable
private fun YesNo(question: String, tag: String, value: Boolean?, change: (Boolean?) -> Unit) {
    Choice(
        question, tag, when (value) { true -> "yes"; false -> "no"; null -> "" },
        listOf("" to "Not sure", "yes" to "Yes", "no" to "No"), enabled = true, plainLabel = true,
    ) { change(when (it) { "yes" -> true; "no" -> false; else -> null }) }
}
