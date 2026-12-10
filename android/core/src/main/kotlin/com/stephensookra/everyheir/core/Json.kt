package com.stephensookra.everyheir.core

import java.math.BigInteger

/**
 * A small strict JSON reader for the committed rule, worked-example and vector files. Objects keep
 * their key order and refuse a repeated key. A number keeps its exact text, as the web's
 * parseExactJson keeps integers exact, so no share loses digits on the way in.
 */
object Json {
    class Number(val text: String) {
        val integer: BigInteger get() = BigInteger(text)
        override fun toString() = text
    }

    class Malformed(message: String) : IllegalArgumentException(message)

    fun parse(text: String): Any? {
        val reader = Reader(text)
        reader.space()
        val value = reader.value()
        reader.space()
        if (reader.at < text.length) throw Malformed("trailing text at ${reader.at}")
        return value
    }

    private class Reader(val text: String) {
        var at = 0

        fun space() {
            while (at < text.length && text[at] in " \t\r\n") at++
        }

        fun value(): Any? {
            if (at >= text.length) throw Malformed("unexpected end")
            return when (val c = text[at]) {
                '{' -> obj()
                '[' -> list()
                '"' -> string()
                't' -> word("true", true)
                'f' -> word("false", false)
                'n' -> word("null", null)
                else -> if (c == '-' || c in '0'..'9') number() else throw Malformed("unexpected '$c' at $at")
            }
        }

        private fun word(word: String, value: Any?): Any? {
            if (!text.startsWith(word, at)) throw Malformed("bad literal at $at")
            at += word.length
            return value
        }

        private fun number(): Number {
            val start = at
            if (text[at] == '-') at++
            while (at < text.length && (text[at] in '0'..'9' || text[at] in ".eE+-")) at++
            val raw = text.substring(start, at)
            if (!Regex("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?").matches(raw)) throw Malformed("bad number $raw")
            return Number(raw)
        }

        private fun string(): String {
            at++
            val out = StringBuilder()
            while (true) {
                if (at >= text.length) throw Malformed("unterminated string")
                val c = text[at++]
                when {
                    c == '"' -> return out.toString()
                    c == '\\' -> {
                        if (at >= text.length) throw Malformed("unterminated escape")
                        when (val e = text[at++]) {
                            '"' -> out.append('"')
                            '\\' -> out.append('\\')
                            '/' -> out.append('/')
                            'b' -> out.append('\b')
                            'f' -> out.append('\u000c')
                            'n' -> out.append('\n')
                            'r' -> out.append('\r')
                            't' -> out.append('\t')
                            'u' -> {
                                if (at + 4 > text.length) throw Malformed("short unicode escape")
                                out.append(text.substring(at, at + 4).toInt(16).toChar())
                                at += 4
                            }
                            else -> throw Malformed("bad escape \\$e")
                        }
                    }
                    c < ' ' -> throw Malformed("control character in string")
                    else -> out.append(c)
                }
            }
        }

        private fun list(): List<Any?> {
            at++
            val out = mutableListOf<Any?>()
            space()
            if (at < text.length && text[at] == ']') {
                at++
                return out
            }
            while (true) {
                space()
                out += value()
                space()
                if (at >= text.length) throw Malformed("unterminated list")
                when (text[at++]) {
                    ',' -> continue
                    ']' -> return out
                    else -> throw Malformed("expected , or ] at ${at - 1}")
                }
            }
        }

        private fun obj(): Map<String, Any?> {
            at++
            val out = LinkedHashMap<String, Any?>()
            space()
            if (at < text.length && text[at] == '}') {
                at++
                return out
            }
            while (true) {
                space()
                if (at >= text.length || text[at] != '"') throw Malformed("expected a key at $at")
                val key = string()
                space()
                if (at >= text.length || text[at++] != ':') throw Malformed("expected : at ${at - 1}")
                space()
                if (out.containsKey(key)) throw Malformed("repeated key $key")
                out[key] = value()
                space()
                if (at >= text.length) throw Malformed("unterminated object")
                when (text[at++]) {
                    ',' -> continue
                    '}' -> return out
                    else -> throw Malformed("expected , or } at ${at - 1}")
                }
            }
        }
    }
}

/** Typed reads of a parsed JSON object, each failing loudly on the wrong type. */
internal typealias JsonObject = Map<String, Any?>

@Suppress("UNCHECKED_CAST")
internal fun Any?.asObject(what: String = "value"): JsonObject =
    this as? Map<String, Any?> ?: throw Json.Malformed("$what must be an object")

internal fun Any?.asList(what: String = "value"): List<Any?> = this as? List<Any?> ?: throw Json.Malformed("$what must be a list")

internal fun JsonObject.text(key: String): String = get(key) as? String ?: throw Json.Malformed("$key must be a string")
internal fun JsonObject.optionalText(key: String): String? = when (val v = get(key)) {
    null -> null
    is String -> v
    else -> throw Json.Malformed("$key must be a string or null")
}
internal fun JsonObject.flag(key: String): Boolean = get(key) as? Boolean ?: throw Json.Malformed("$key must be a Boolean")
internal fun JsonObject.optionalFlag(key: String): Boolean? = when (val v = get(key)) {
    null -> if (containsKey(key)) throw Json.Malformed("$key must be a Boolean") else null
    is Boolean -> v
    else -> throw Json.Malformed("$key must be a Boolean")
}
internal fun JsonObject.list(key: String): List<Any?> = get(key).asList(key)
internal fun JsonObject.objects(key: String): List<JsonObject> = list(key).map { it.asObject(key) }
internal fun JsonObject.strings(key: String): List<String> = list(key).map { it as? String ?: throw Json.Malformed("$key must hold strings") }
internal fun JsonObject.obj(key: String): JsonObject = get(key).asObject(key)
internal fun JsonObject.integer(key: String): BigInteger =
    (get(key) as? Json.Number)?.integer ?: throw Json.Malformed("$key must be an integer")
