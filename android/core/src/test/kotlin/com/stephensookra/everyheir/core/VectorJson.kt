package com.stephensookra.everyheir.core

import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import java.io.File

internal val mapper = ObjectMapper()
internal val repo = File(requireNotNull(System.getProperty("everyheir.repo")))
internal fun vectors(name: String): JsonNode =
    mapper.readTree(repo.resolve("ios/EveryHeirCore/Tests/Vectors/$name.json"))

internal fun JsonNode.fieldsOf(key: String): List<JsonNode> = required(key).elements().asSequence().toList()
    .also { check(required(key).isArray) { "$key must be an array" } }

internal fun JsonNode.text(key: String): String = required(key).strictText()
internal fun JsonNode.optionalText(key: String): String? = get(key)?.takeUnless { it.isNull }?.strictText()
internal fun JsonNode.strictText(): String = checkNotNull(textValue()) { "expected a JSON string, got $this" }
internal fun JsonNode.flag(key: String): Boolean = required(key).let {
    check(it.isBoolean) { "$key must be a Boolean" }
    it.booleanValue()
}
internal fun JsonNode.integer(key: String): Long = required(key).let {
    check(it.isIntegralNumber && it.canConvertToLong()) { "$key must be a 64-bit integer" }
    it.longValue()
}
internal fun JsonNode.strings(key: String): List<String> = fieldsOf(key).map { it.strictText() }
internal fun JsonNode.day(key: String): CivilDate? = get(key).day()
internal fun JsonNode?.day(): CivilDate? = this?.takeUnless { it.isNull }?.strictText()?.let {
    checkNotNull(civilDate(it)) { "invalid calendar day $it" }
}

internal fun JsonNode.reason() = Reason(text("code"), text("message"))
internal fun JsonNode.era() = Era(
    text("id"), text("title"), requireNotNull(day("start")), day("end_before"), flag("verified"),
    strings("problems"), flag("person_checked"), strings("person_problems"), optionalText("gap_code"),
    optionalText("gap_reason").orEmpty(), optionalText("descendants"), optionalText("spouse_mode")?.let {
        SpouseRule(
            it, integer("floor_num"), integer("floor_den"), flag("requires_election"), text("applies_to"),
            if (get("unsettled_line_counts")?.isArray == true) fieldsOf("unsettled_line_counts").map { n -> n.intValue() }
            else emptyList(),
            floorQuote = optionalText("floor_quote"),
        )
    },
    strings("quote_ids"),
)
internal fun JsonNode.kin() = Kin(
    text("id"), text("name"), text("status"), optionalText("parent"), path("depth").asInt(),
    optionalText("sex"), path("birth_unrecorded").asBoolean(), day("born_from"), day("born_to"),
)
internal fun JsonNode.survivorship() = SurvivorshipRule(
    text("id"), requireNotNull(day("start")), day("end_before"), text("cite"), flag("verified"),
    strings("problems"), flag("person_checked"), strings("person_problems"), required("quote").text("text"),
    required("quote").text("url"),
)
internal fun JsonNode.fraction() = Rational.fromWire(text("num"), text("den"))
