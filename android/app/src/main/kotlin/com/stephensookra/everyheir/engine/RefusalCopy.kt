package com.stephensookra.everyheir.engine

import android.content.res.AssetManager
import org.json.JSONObject

/** Display copy from the shared catalog. The core keeps the engine's detailed diagnostic. */
data class RefusalCopy(val reason: String, val fix: String) {
    companion object {
        fun load(assets: AssetManager): Map<String, RefusalCopy> {
            val text = assets.open("docs/refusals.json").bufferedReader().use { it.readText() }
            val items = JSONObject(text).getJSONArray("refusals")
            val copy = mutableMapOf<String, RefusalCopy>()
            for (index in 0 until items.length()) {
                val row = items.getJSONObject(index)
                val code = row.getString("code")
                check(copy.put(code, RefusalCopy(row.getString("reason"), row.getString("fix"))) == null) {
                    "refusal catalog repeats $code"
                }
            }
            return copy.toMap()
        }
    }
}
