package com.stephensookra.everyheir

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
import android.print.pdf.PrintedPdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import androidx.core.content.FileProvider
import com.stephensookra.everyheir.core.CivilDate
import com.stephensookra.everyheir.engine.FamilySnapshot
import com.stephensookra.everyheir.engine.Land
import java.io.File
import java.io.IOException
import java.time.ZoneOffset

internal fun worksheetDate(): String = CivilDate.now(ZoneOffset.UTC).toString()

internal fun worksheetText(snapshot: FamilySnapshot, land: Land, made: String = worksheetDate()): String = buildString {
    appendLine("EVERY HEIR WORKSHEET")
    appendLine(snapshot.tract)
    appendLine("As of ${land.day}")
    appendLine()
    appendLine("OWNERS")
    for (holding in land.holdings) {
        appendLine("${holding.owner.name}: ${holding.share} (${holding.share.spoken()})")
        if (holding.owner.diedUnsettled) appendLine("  $diedStatus")
        for ((index, path) in holding.paths.withIndex()) {
            appendLine("  Line ${index + 1} of ${holding.paths.size}")
            for (transfer in path.transfers) {
                appendLine("    ${transfer.passage(transfer.share.toString())}")
                if (transfer.statute.line.isNotEmpty()) appendLine("      \"${transfer.statute.line}\"")
                if (transfer.statute.source.isNotEmpty()) appendLine("      Source: ${transfer.statute.source}")
            }
        }
    }
    appendLine()
    appendLine("FACTS STILL MISSING")
    for (line in land.missing.ifEmpty { listOf(nothingMissing) }) appendLine(line)
    appendLine()
    appendLine(limitLine)
    appendLine("Made $made on Relate ${snapshot.version}")
    appendLine("Store SHA-256 ${snapshot.storeHash}")
    appendLine()
    append(legalFooter)
}

private val layoutPaint = TextPaint(TextPaint.ANTI_ALIAS_FLAG).apply {
    color = Color.BLACK
    textSize = 11f
    typeface = Typeface.create(Typeface.SANS_SERIF, Typeface.NORMAL)
}

private class WorksheetPages(text: String, private val bounds: Rect) {
    private val layout = StaticLayout.Builder.obtain(text, 0, text.length, layoutPaint, bounds.width())
        .setAlignment(Layout.Alignment.ALIGN_NORMAL).setIncludePad(false).setLineSpacing(3f, 1f).build()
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

private inline fun <T : PdfDocument, R> T.useDocument(block: (T) -> R): R = try {
    block(this)
} finally {
    close()
}

internal fun writeWorksheetPdf(file: File, text: String) {
    val pages = WorksheetPages(text, Rect(42, 42, 570, 750))
    PdfDocument().useDocument { pdf ->
        for (index in 0 until pages.count) {
            val page = pdf.startPage(PdfDocument.PageInfo.Builder(612, 792, index + 1).create())
            pages.draw(page, index)
            pdf.finishPage(page)
        }
        file.outputStream().use(pdf::writeTo)
    }
}

internal fun shareWorksheet(context: Context, text: String): Boolean = try {
    val folder = context.cacheDir.resolve("worksheets").apply { mkdirs() }
    val file = File.createTempFile("Every-Heir-", ".pdf", folder)
    writeWorksheetPdf(file, text)
    val uri = FileProvider.getUriForFile(context, "${context.packageName}.worksheets", file)
    val share = Intent(Intent.ACTION_SEND).apply {
        type = "application/pdf"
        putExtra(Intent.EXTRA_STREAM, uri)
        clipData = ClipData.newRawUri("Every Heir worksheet", uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    context.startActivity(Intent.createChooser(share, "Share worksheet"))
    true
} catch (_: IOException) {
    false
} catch (_: android.content.ActivityNotFoundException) {
    false
}

internal fun printWorksheet(context: Context, text: String): Boolean {
    val manager = context.getSystemService(PrintManager::class.java) ?: return false
    return try {
        manager.print(
            "Every Heir worksheet", WorksheetPrintAdapter(context, text),
            PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.NA_LETTER).build(),
        )
        true
    } catch (_: IllegalStateException) {
        false
    }
}

private class WorksheetPrintAdapter(private val context: Context, private val text: String) : PrintDocumentAdapter() {
    private var attributes: PrintAttributes? = null

    override fun onLayout(
        oldAttributes: PrintAttributes, newAttributes: PrintAttributes, cancellationSignal: CancellationSignal,
        callback: LayoutResultCallback, extras: Bundle,
    ) {
        if (cancellationSignal.isCanceled) {
            callback.onLayoutCancelled()
            return
        }
        attributes = newAttributes
        PrintedPdfDocument(context, newAttributes).useDocument { pdf ->
            val count = WorksheetPages(text, pdf.pageContentRect).count
            val info = PrintDocumentInfo.Builder("Every-Heir.pdf")
                .setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).setPageCount(count).build()
            callback.onLayoutFinished(info, oldAttributes != newAttributes)
        }
    }

    override fun onWrite(
        ranges: Array<out PageRange>, destination: ParcelFileDescriptor,
        cancellationSignal: CancellationSignal, callback: WriteResultCallback,
    ) {
        try {
            ParcelFileDescriptor.AutoCloseOutputStream(destination).use { output ->
                PrintedPdfDocument(context, checkNotNull(attributes)).useDocument { pdf ->
                    val pages = WorksheetPages(text, pdf.pageContentRect)
                    val printed = mutableListOf<PageRange>()
                    for (index in 0 until pages.count) {
                        if (cancellationSignal.isCanceled) {
                            callback.onWriteCancelled()
                            return
                        }
                        if (ranges.none { index in it.start..it.end }) continue
                        val page = pdf.startPage(index)
                        pages.draw(page, index)
                        pdf.finishPage(page)
                        printed.add(PageRange(index, index))
                    }
                    pdf.writeTo(output)
                    output.flush()
                    callback.onWriteFinished(printed.toTypedArray())
                }
            }
        } catch (_: IOException) {
            callback.onWriteFailed("Could not write the worksheet.")
        }
    }
}
