package com.stephensookra.everyheir.core

private val word = Regex("[\\p{L}\\p{N}]{2,}")

/**
 * Keeps runs of at least two Unicode letters or numbers for the full-text search, lowercased, as
 * src/everyheir/search.py does. Lowercasing keeps a person's "AND", "OR" or "NOT" a plain word: the
 * parser reads those uppercase words as operators. Kotlin's lowercase() is locale-independent.
 */
fun terms(text: String): String? = word.findAll(text).joinToString(" ") { it.value.lowercase() }.ifEmpty { null }
