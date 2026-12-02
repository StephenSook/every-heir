package com.stephensookra.everyheir

import android.app.Activity
import android.graphics.Typeface
import android.os.Bundle
import android.widget.LinearLayout
import android.widget.TextView
import com.stephensookra.everyheir.engine.EngineVersion

/** The first shell: the app name and the engine cell. The Land screen replaces it. */
class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val engineCell = TextView(this).apply {
            typeface = Typeface.MONOSPACE
            textSize = 14f
            text = "Opening the engine"
            contentDescription = "engine-cell"
        }
        val title = TextView(this).apply {
            text = "Every Heir"
            textSize = 32f
            setTypeface(typeface, Typeface.BOLD)
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 160, 48, 48)
            addView(title)
            addView(engineCell)
        })
        Thread {
            val line = EngineVersion.line(assets)
            runOnUiThread { engineCell.text = line }
        }.start()
    }
}
