package com.stephensookra.everyheir

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.os.Bundle
import android.os.CancellationSignal
import android.os.ParcelFileDescriptor
import android.print.PageRange
import android.print.PrintAttributes
import android.print.PrintDocumentAdapter
import android.print.PrintDocumentInfo
import android.print.PrintManager
import android.text.Layout
import android.text.SpannableString
import android.text.Spanned
import android.text.StaticLayout
import android.text.TextPaint
import android.text.style.MetricAffectingSpan
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.FileProvider
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.core.PathArithmetic
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.Land
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.nio.file.Files
import java.nio.file.LinkOption
import java.time.ZoneOffset

/** An entered family's worksheet and land screen say what the app does not read. */
internal const val deedsLine = "No sale or gift by an heir is recorded, and deeds are not read."
internal const val worksheetPrivacyLine = "Private. This lists your family's owners. Share it only with your lawyer."
private const val worksheetTitle = "EVERY HEIR WORKSHEET"

/** The web worksheet's heading over what the shares assume, kept word for word because a lawyer question names it. */
internal const val assumptionsHeading = "What these shares assume"
internal const val questionsHeading = "Questions for your lawyer"

/** The worksheet's questions for a lawyer, the web's lawyer-questions.ts word for word. */
internal object LawyerQuestions {
    private const val sale =
        "Ask your lawyer: has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds."
    private const val sign = "Ask your lawyer: who must sign for each owner listed here?"
    private const val assumptions = "Ask your lawyer: does each line under \"What these shares assume\" hold for this family?"

    /** Two or three plain questions built from what the worksheet shows. Questions only, never advice. */
    fun questions(missingFor: List<String>, assumes: Boolean): List<String> {
        val asked = mutableListOf<String>()
        if (missingFor.isNotEmpty()) {
            val names = if (missingFor.size > 1) missingFor.dropLast(1).joinToString(", ") + " and " + missingFor.last()
            else missingFor.joinToString("")
            asked += "Ask your lawyer: what record would settle the facts still missing for $names?"
        }
        if (assumes) asked += assumptions
        asked += listOf(sale, sign)
        return asked.take(3)
    }

    /** The questions a worksheet ends with: none when no owner is shown, as on the web. */
    fun forWorksheet(snapshot: FamilySnapshot, land: Land): List<String> {
        if (land.asOfRefusal != null || land.holdings.isEmpty()) return emptyList()
        val missingFor = land.holdings.filter { it.missing.isNotEmpty() }.map { it.owner.name }.distinct()
        val assumes = land.holdings.any { holding ->
            holding.paths.any { path ->
                path.transfers.any { snapshot.noSpouse(it) != null || snapshot.assumptions(it).isNotEmpty() }
            }
        }
        return questions(missingFor, assumes)
    }
}

internal fun worksheetDate(): String = CivilDate.now(ZoneOffset.UTC).toString()

internal fun worksheetText(snapshot: FamilySnapshot, land: Land, made: String = worksheetDate()): String = buildString {
    if (snapshot.own) {
        appendLine(worksheetPrivacyLine)
        appendLine()
    }
    appendLine(worksheetTitle)
    appendLine(snapshot.worksheetTitle)
    appendLine("As of ${land.day}")
    appendLine()
    val refusal = land.asOfRefusal
    if (refusal == null) {
        appendOwnership(snapshot, land)
    } else {
        for (range in refusal.ranges) appendLine(range)
        appendLine(refusal.stop.code)
        appendLine(refusal.stop.reason)
        appendLine(refusal.stop.fix)
        appendLine()
    }
    if (snapshot.own) appendLine(deedsLine)
    val questions = LawyerQuestions.forWorksheet(snapshot, land)
    if (questions.isNotEmpty()) {
        appendLine()
        appendLine(questionsHeading.uppercase())
        for (question in questions) appendLine(question)
        appendLine()
    }
    appendLine("Made $made on Relate ${snapshot.version}")
    appendLine("Store SHA-256 ${snapshot.storeHash}")
    appendLine()
    append(legalFooter)
}

private fun StringBuilder.appendOwnership(snapshot: FamilySnapshot, land: Land) {
    appendLine("OWNERS")
    for (holding in land.holdings) {
        appendLine("${holding.owner.name}: ${holding.share} (${holding.share.spoken()})")
        if (holding.paths.size > 1) appendLine("  ${PathArithmetic.sum(holding.paths.map { it.share }, holding.share)}")
        for ((index, path) in holding.paths.withIndex()) {
            val arithmetic = path.arithmetic.transfers()
            appendLine("  Line ${index + 1} of ${holding.paths.size}")
            for ((step, transfer) in path.transfers.withIndex()) {
                appendLine("    ${transfer.passage(transfer.share.toString())}")
                appendLine("      ${arithmetic[step]}")
                appendLine("      ${transfer.deathText()}")
                val quote = transfer.quote
                appendLine("      \"${quote.readingText}\"")
                val source = listOf(quote.cite, quote.url).filter { it.isNotEmpty() }.joinToString(", ")
                if (source.isNotEmpty()) appendLine("      Source: $source")
                val noSpouse = snapshot.noSpouse(transfer)
                val assumed = snapshot.assumptions(transfer)
                if (noSpouse != null || assumed.isNotEmpty()) appendLine("      ${assumptionsHeading.uppercase()}")
                noSpouse?.let { appendLine("      $it") }
                for (line in assumed) appendLine("      $line")
            }
            appendLine("    ${path.arithmetic.equation()}")
        }
        val missing = holding.missing
        if (missing.isNotEmpty()) {
            appendLine("FACTS STILL MISSING")
            for (line in missing) appendLine(line)
        }
    }
    appendLine()
    appendLine(limitLine)
}

private const val letterWidth = 612
private const val letterHeight = 792
private const val letterMargin = 54

private class WorksheetPages(
    context: Context, text: String,
    private val bounds: Rect = Rect(letterMargin, letterMargin, letterWidth - letterMargin, letterHeight - letterMargin),
) {
    private val layout = paginate(context, text)
    private val pages = buildList {
        var first = 0
        for (line in 0 until layout.lineCount) {
            if (layout.getLineBottom(line) - layout.getLineTop(first) > bounds.height() && line > first) {
                add(first until line)
                first = line
            }
        }
        add(first until layout.lineCount)
    }
    val count: Int get() = pages.size

    private fun paginate(context: Context, text: String): StaticLayout {
        val typeset = SpannableString(text)
        val phudu = WorksheetFace(context.resources.getFont(R.font.phudu_bold), 18f)
        val geist = WorksheetFace(context.resources.getFont(R.font.geist_mono_medium), 9f)
        var start = 0
        val titleIndex = if (text.startsWith(worksheetPrivacyLine)) 2 else 0
        for ((index, line) in text.lineSequence().withIndex()) {
            val end = start + line.length
            val face = when {
                index == titleIndex -> phudu
                line == "OWNERS" || line == "FACTS STILL MISSING" || line == questionsHeading.uppercase() ||
                    line.trim() == assumptionsHeading.uppercase() || line.trimStart().startsWith("Source:") ||
                    line.startsWith("Store SHA-256") -> geist
                else -> null
            }
            if (face != null) typeset.setSpan(face.copy(), start, end, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            start = end + 1
        }
        val body = TextPaint(TextPaint.ANTI_ALIAS_FLAG).apply {
            color = Color.BLACK
            textSize = 10f
            typeface = Typeface.create(Typeface.SANS_SERIF, Typeface.NORMAL)
        }
        return StaticLayout.Builder.obtain(typeset, 0, typeset.length, body, bounds.width())
            .setAlignment(Layout.Alignment.ALIGN_NORMAL).setIncludePad(false).setLineSpacing(2f, 1f).build()
    }

    fun draw(page: PdfDocument.Page, index: Int) {
        val canvas = page.canvas
        val lines = pages[index]
        val top = layout.getLineTop(lines.first)
        canvas.save()
        canvas.clipRect(bounds.left, bounds.top, bounds.right, bounds.top + layout.getLineBottom(lines.last) - top)
        canvas.translate(bounds.left.toFloat(), (bounds.top - top).toFloat())
        layout.draw(canvas)
        canvas.restore()
    }
}

private data class WorksheetFace(val face: Typeface, val size: Float) : MetricAffectingSpan() {
    override fun updateDrawState(paint: TextPaint) = updateMeasureState(paint)
    override fun updateMeasureState(paint: TextPaint) {
        paint.typeface = face
        paint.textSize = size
    }
}

/** Share and the Android print service receive this same fixed Letter document. */
internal class WorksheetPdf(context: Context, text: String) {
    private val pages by lazy { WorksheetPages(context, text) }
    val pageCount: Int get() = pages.count
    private val allPages by lazy { (0 until pageCount).toList() }
    private val fullDocument by lazy {
        ByteArrayOutputStream().apply { drawTo(this, allPages) }.toByteArray()
    }

    fun writeTo(output: OutputStream, selectedPages: List<Int> = allPages) {
        if (selectedPages == allPages) output.write(fullDocument) else drawTo(output, selectedPages)
    }

    private fun drawTo(output: OutputStream, selectedPages: List<Int>) {
        val pdf = PdfDocument()
        try {
            for (index in selectedPages) {
                val page = pdf.startPage(PdfDocument.PageInfo.Builder(letterWidth, letterHeight, index + 1).create())
                pages.draw(page, index)
                pdf.finishPage(page)
            }
            pdf.writeTo(output)
        } finally {
            pdf.close()
        }
    }
}

private fun worksheetCache(context: Context) = context.cacheDir.resolve("worksheets")

internal fun clearCachedWorksheets(context: Context, remove: (File) -> Boolean = File::delete): Boolean {
    val folder = worksheetCache(context)
    val files = try {
        folder.listFiles { file ->
            file.isFile && file.extension.equals("pdf", ignoreCase = true)
        } ?: return Files.notExists(folder.toPath(), LinkOption.NOFOLLOW_LINKS)
    } catch (_: SecurityException) {
        return false
    }
    var cleared = true
    for (file in files) {
        if (!clearLaunchItem(file, remove)) cleared = false
    }
    return cleared
}

/**
 * One share at a time. The chooser returns as soon as a target is picked, and its result does not
 * say whether that app has read the file yet, so a shared PDF stays in the app's private cache
 * until the next cold start, when launch cleanup clears cache/worksheets. Only a share that never
 * opened removes its PDF at once.
 */
internal class WorksheetShare(private val context: Context) {
    private var pending by mutableStateOf<File?>(null)
    val active: Boolean get() = pending != null
    var cleanupFailed by mutableStateOf(false)
        private set

    fun start(pdf: WorksheetPdf, launch: (Intent) -> Unit): Boolean {
        if (active) return false
        var launched = false
        try {
            val folder = worksheetCache(context).apply { mkdirs() }
            val file = File.createTempFile("Every-Heir-", ".pdf", folder)
            pending = file
            file.outputStream().use { pdf.writeTo(it) }
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.worksheets", file)
            val share = Intent(Intent.ACTION_SEND).apply {
                type = "application/pdf"
                putExtra(Intent.EXTRA_STREAM, uri)
                clipData = ClipData.newRawUri("Every Heir worksheet", uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            launch(Intent.createChooser(share, "Share worksheet"))
            launched = true
        } catch (_: IOException) {
            return false
        } catch (_: ActivityNotFoundException) {
            return false
        } catch (_: SecurityException) {
            return false
        } finally {
            if (!launched) discard()
        }
        return true
    }

    /** The chooser returned: allow the next share and leave the file for launch cleanup. */
    fun finish() {
        pending = null
    }

    private fun discard() {
        val file = pending ?: return
        if (!clearLaunchItem(file, File::delete)) cleanupFailed = true
        pending = null
    }
}

internal fun printWorksheet(context: Context, pdf: WorksheetPdf): Boolean {
    val manager = context.getSystemService(PrintManager::class.java) ?: return false
    return try {
        manager.print(
            "Every Heir worksheet", WorksheetPrintAdapter(pdf),
            PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.NA_LETTER).build(),
        )
        true
    } catch (_: IllegalStateException) {
        false
    }
}

private class WorksheetPrintAdapter(private val pdf: WorksheetPdf) : PrintDocumentAdapter() {
    override fun onLayout(
        oldAttributes: PrintAttributes, newAttributes: PrintAttributes, cancellationSignal: CancellationSignal,
        callback: LayoutResultCallback, extras: Bundle,
    ) {
        if (cancellationSignal.isCanceled) {
            callback.onLayoutCancelled()
            return
        }
        val info = PrintDocumentInfo.Builder("Every-Heir.pdf")
            .setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).setPageCount(pdf.pageCount).build()
        callback.onLayoutFinished(info, oldAttributes != newAttributes)
    }

    override fun onWrite(
        ranges: Array<out PageRange>, destination: ParcelFileDescriptor,
        cancellationSignal: CancellationSignal, callback: WriteResultCallback,
    ) {
        try {
            // Write directly to the system print destination.
            val selected = ParcelFileDescriptor.AutoCloseOutputStream(destination).use { output ->
                if (cancellationSignal.isCanceled) {
                    callback.onWriteCancelled()
                    return
                }
                val indices = (0 until pdf.pageCount).filter { index -> ranges.any { index in it.start..it.end } }
                if (indices.isEmpty()) {
                    callback.onWriteFailed("No worksheet pages were selected.")
                    return
                }
                pdf.writeTo(output, indices)
                indices
            }
            if (cancellationSignal.isCanceled) {
                callback.onWriteCancelled()
            } else {
                callback.onWriteFinished(selected.map { PageRange(it, it) }.toTypedArray())
            }
        } catch (_: IOException) {
            callback.onWriteFailed("Could not write the worksheet.")
        }
    }
}
