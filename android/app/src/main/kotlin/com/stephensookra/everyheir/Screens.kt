package com.stephensookra.everyheir

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.FamilyStore
import com.stephensookra.everyheir.engine.Holding
import com.stephensookra.everyheir.engine.Land
import java.math.BigDecimal
import java.math.MathContext

internal const val legalFooter = "Information, not legal advice. Bring this worksheet to a lawyer."

@Composable
internal fun EveryHeir(model: FamilyViewModel) {
    var screen by rememberSaveable { mutableStateOf("land") }
    var ownerId by rememberSaveable { mutableStateOf<String?>(null) }
    val snapshot = model.snapshot
    val land = snapshot?.days?.get(model.selected)
    BackHandler(screen != "land") { screen = "land" }
    Column(Modifier.fillMaxSize().background(Palette.paper).safeDrawingPadding()) {
        Row(
            Modifier.fillMaxWidth().background(Palette.panel).padding(horizontal = 20.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Label("EVERY HEIR", Modifier.weight(1f), Palette.paper)
            Label("GEORGIA", color = Palette.lime)
        }
        Box(Modifier.weight(1f).imePadding()) {
            key(screen, ownerId) {
                val scroll = rememberScrollState()
                LaunchedEffect(model.busy, model.before, model.stop) {
                    if (screen == "family" && !model.busy && (model.before != null || model.stop != null)) {
                        scroll.scrollTo(0)
                    }
                }
                Column(
                    Modifier.fillMaxSize().verticalScroll(scroll).padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    if (model.failure) {
                        Label("This copy did not verify", color = Palette.stop)
                    }
                    if (snapshot == null || land == null) {
                        if (!model.failure) Label("Checking the bundled store")
                    } else {
                        if (screen != "land") Action("Back to land", { screen = "land" })
                        when (screen) {
                            "family" -> FamilyScreen(snapshot, model)
                            "worksheet" -> WorksheetScreen(snapshot, land, ownerId) { ownerId = null }
                            else -> LandScreen(snapshot, land, model, { screen = "family" }) {
                                ownerId = it
                                screen = "worksheet"
                            }
                        }
                    }
                    Text(legalFooter, color = Palette.quiet)
                }
            }
        }
    }
}

@Composable
private fun LandScreen(
    snapshot: FamilySnapshot, land: Land, model: FamilyViewModel, family: () -> Unit, worksheet: (String?) -> Unit,
) {
    if (!model.failure) Label("RELATE ${snapshot.version} / VERIFIED ON THIS PHONE")
    Label(if (snapshot.whatIf) "REED V. NORMAN / WHAT IF" else "REED V. NORMAN")
    val count = land.holdings.size
    Title("$count ${if (count == 1) "owner" else "owners"}", 62, Modifier.testTag("owner-count"))
    val smallest = land.holdings.minOf { it.share }
    Label(
        "Smallest share  $smallest",
        Modifier.clearAndSetSemantics { contentDescription = "Smallest share ${smallest.spoken()}" },
    )
    LandBar(land.holdings)
    Text(snapshot.tract.replaceFirstChar { it.uppercase() })
    Label(if (land.day == snapshot.today.day) "Today  ·  ${land.day}" else land.day.toString())
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Action("Previous death", { model.step(-1) }, Modifier.weight(1f), enabled = model.selected > 0)
        val next = model.selected + 1
        val nextText = if (next == snapshot.days.lastIndex) "Today" else "Next death"
        Action(nextText, { model.step(1) }, Modifier.weight(1f), enabled = next in snapshot.days.indices)
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Action("Add a relative", family, Modifier.weight(1f), fill = Palette.lime)
        Action("Worksheet", { worksheet(null) }, Modifier.weight(1f), fill = Palette.slate)
    }
    Title("Owners", 30)
    Column {
        for (holding in land.holdings) {
            OwnerRow(holding) { worksheet(holding.owner.id) }
        }
    }
}

@Composable
private fun LandBar(holdings: List<Holding>) {
    val colors = listOf(Palette.lime, Palette.forest, Palette.green, Palette.slate)
    val segments = holdings.map {
        BigDecimal(it.share.num).divide(BigDecimal(it.share.den), MathContext.DECIMAL64).toFloat()
    }
    Canvas(
        Modifier.fillMaxWidth().height(38.dp).background(Palette.soft).border(1.dp, Palette.ink)
            .semantics { contentDescription = "Land split into ${holdings.size} shares. Fractions are listed below." }
            .testTag("land-bar"),
    ) {
        var left = 0f
        for ((index, part) in segments.withIndex()) {
            val end = (left + size.width * part).coerceAtMost(size.width)
            drawRect(colors[index % colors.size], Offset(left, 0f), Size(end - left, size.height))
            if (index > 0) drawLine(Palette.paper, Offset(left, 0f), Offset(left, size.height), 1.dp.toPx())
            left = end
        }
    }
}

@Composable
private fun OwnerRow(holding: Holding, open: () -> Unit) {
    HorizontalDivider(color = Palette.rule)
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp)
            .clickable(role = Role.Button, onClickLabel = "Show share path", onClick = open)
            .semantics { contentDescription = "${holding.owner.name}, ${holding.share.spoken()}" }
            .testTag("owner-${holding.owner.id}").padding(vertical = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(holding.owner.name, Modifier.weight(1f).clearAndSetSemantics {})
        Label(holding.share.toString(), Modifier.clearAndSetSemantics {})
        Label("›", Modifier.clearAndSetSemantics {})
    }
}

@Composable
private fun FamilyScreen(snapshot: FamilySnapshot, model: FamilyViewModel) {
    val presetParent = snapshot.deaths.last()
    val focus = LocalFocusManager.current
    var name by rememberSaveable(snapshot.people.size) { mutableStateOf("") }
    var born by rememberSaveable(snapshot.people.size) { mutableStateOf("") }
    var alive by rememberSaveable(snapshot.people.size) { mutableStateOf("") }
    var parent by rememberSaveable { mutableStateOf(presetParent.id) }
    var picking by remember { mutableStateOf(false) }
    val canEdit = !model.busy && !model.failure
    val people = snapshot.people.associate { it.id to it.name }

    Title("Add a relative", 42)
    if (snapshot.whatIf) Label("WHAT-IF EDIT")
    Action(
        "A child nobody listed",
        {
            name = "A child nobody listed"
            parent = presetParent.id
            born = ""
            alive = snapshot.recordDate?.toString().orEmpty()
        },
        Modifier.fillMaxWidth().testTag("preset-child"), fill = Palette.lime, enabled = canEdit,
    )
    model.stop?.let { StopCard(it) }
    model.before?.let { before ->
        val old = before.holdings.associateBy { it.owner.id }
        val shrank = snapshot.today.holdings.count { row -> old[row.owner.id]?.share?.let { row.share < it } == true }
        Title("$shrank ${if (shrank == 1) "share got" else "shares got"} smaller", 30, Modifier.testTag("share-change"))
        LandBar(snapshot.today.holdings)
        for (row in snapshot.today.holdings) {
            val prior = old[row.owner.id]?.share
            if (prior == row.share) continue
            val change = if (prior == null) "New · ${row.share}" else "$prior → ${row.share}"
            Text(
                "${row.owner.name}  $change",
                Modifier.clearAndSetSemantics {
                    contentDescription = "${row.owner.name}, " + if (prior == null) "new share ${row.share.spoken()}"
                    else "from ${prior.spoken()} to ${row.share.spoken()}"
                },
            )
        }
    }
    if (snapshot.whatIf) Action("Undo", model::undo, Modifier.testTag("undo"), enabled = canEdit)
    Label("${snapshot.today.holdings.size} owners today", Modifier.testTag("edit-owner-count"))
    Box {
        Action("Child of ${people[parent] ?: presetParent.name}", { picking = true }, enabled = canEdit)
        DropdownMenu(expanded = picking, onDismissRequest = { picking = false }) {
            for (person in snapshot.people.sortedBy { it.name }) {
                DropdownMenuItem(
                    text = { Text(person.name) },
                    onClick = { parent = person.id; picking = false },
                    modifier = Modifier.heightIn(min = 48.dp),
                )
            }
        }
    }
    EditField(name, { name = it }, "Name or role", "child-name", canEdit)
    EditField(born, { born = it }, "Birth year (optional)", "child-birth", canEdit, KeyboardType.Number)
    EditField(alive, { alive = it }, "Alive on (YYYY-MM-DD, optional)", "child-alive", canEdit)
    Action(
        if (model.busy) "Checking edit" else "Add child",
        {
            focus.clearFocus()
            model.add(name, parent, born, alive)
        },
        Modifier.fillMaxWidth().testTag("add-child"), fill = Palette.slate, enabled = canEdit,
    )
    Action("Try a child as their own parent", { model.breakIt(parent) }, enabled = canEdit)
    Title("Family", 30)
    for (person in snapshot.people.sortedBy { it.name }) {
        val parents = snapshot.links.filter { it.child == person.id }.map { people.getValue(it.parent) }
        Text(if (parents.isEmpty()) person.name else "${person.name} · Child of ${parents.joinToString()}")
    }
}

@Composable
private fun EditField(
    value: String, change: (String) -> Unit, label: String, tag: String, enabled: Boolean,
    keyboard: KeyboardType = KeyboardType.Text,
) {
    OutlinedTextField(
        value, change, Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag(tag), enabled = enabled,
        label = { Text(label) }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = keyboard),
    )
}

@Composable
private fun StopCard(stop: FamilyStore.Stop) {
    Column(
        Modifier.fillMaxWidth().border(2.dp, Palette.stop).padding(14.dp)
            .semantics { liveRegion = LiveRegionMode.Polite }.testTag("stop-card"),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Label("▲ EDIT STOPPED", color = Palette.stop)
        Label(stop.code, color = Palette.stop)
        Text(stop.reason)
        if (stop.fix.isNotEmpty()) Text(stop.fix)
    }
}

@Composable
private fun WorksheetScreen(snapshot: FamilySnapshot, land: Land, ownerId: String?, allOwners: () -> Unit) {
    val context = LocalContext.current
    var exportError by rememberSaveable { mutableStateOf(false) }
    val focused = land.holdings.firstOrNull { it.owner.id == ownerId }
    Title(focused?.owner?.name ?: "Worksheet", 42)
    Label(if (snapshot.whatIf) "WHAT-IF WORKSHEET  ·  ${land.day}" else "As of ${land.day}")
    if (focused == null) {
        val worksheet = remember(snapshot, land) { worksheetText(snapshot, land) }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Action("Share PDF", { exportError = !shareWorksheet(context, worksheet) }, Modifier.weight(1f))
            Action("Print", { exportError = !printWorksheet(context, worksheet) }, Modifier.weight(1f))
        }
        if (exportError) Label("Could not prepare the worksheet.", color = Palette.stop)
    } else {
        Action("All owners", allOwners)
    }
    for (holding in focused?.let(::listOf) ?: land.holdings) {
        Column(
            Modifier.fillMaxWidth().border(1.dp, Palette.rule).padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (focused == null) Title(holding.owner.name, 28)
            Label(
                "Share  ${holding.share}",
                Modifier.clearAndSetSemantics { contentDescription = "Share ${holding.share.spoken()}" },
            )
            for (path in holding.paths) {
                HorizontalDivider(color = Palette.rule)
                Label(
                    "${path.share} from ${path.holder}",
                    Modifier.clearAndSetSemantics { contentDescription = "${path.share.spoken()} from ${path.holder}" },
                )
                if (path.transfers.isEmpty()) Text("Original holding")
                for (transfer in path.transfers) {
                    Text(
                        "${transfer.from} → ${transfer.to}  ·  ${transfer.share}",
                        Modifier.clearAndSetSemantics {
                            contentDescription = "${transfer.from} to ${transfer.to}, ${transfer.share.spoken()}"
                        },
                    )
                    Label(transfer.statute.title)
                    Text(transfer.statute.line, Modifier.testTag("statute-line"))
                    Label(transfer.statute.source)
                }
            }
        }
    }
    if (focused == null) {
        Title("Facts still missing", 28)
        for (line in land.missing.ifEmpty { listOf("None flagged for this date.") }) Text(line)
        Label("Store SHA-256\n${snapshot.storeHash}")
    }
}
