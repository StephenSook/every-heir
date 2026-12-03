package com.stephensookra.everyheir

import java.io.File
import java.nio.file.Files
import java.nio.file.LinkOption

internal fun clearLaunchItem(file: File, remove: (File) -> Boolean): Boolean {
    val path = file.toPath()
    repeat(2) {
        try {
            remove(file)
        } catch (_: Exception) {
            // The file may be gone even if removal threw.
        }
        val gone = try {
            Files.notExists(path, LinkOption.NOFOLLOW_LINKS)
        } catch (_: SecurityException) {
            false
        }
        if (gone) return true
    }
    return false
}
