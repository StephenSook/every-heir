package com.stephensookra.everyheir.core

private val word = Regex("[\\p{L}\\p{N}]{2,}")

/** Keeps runs of at least two Unicode letters or numbers for the full-text search. */
fun terms(text: String): String? = word.findAll(text).joinToString(" ") { it.value }.ifEmpty { null }
