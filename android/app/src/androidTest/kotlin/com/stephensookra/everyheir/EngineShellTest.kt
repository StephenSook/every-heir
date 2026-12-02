package com.stephensookra.everyheir

import ai.relatedb.Database
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.stephensookra.everyheir.engine.BundledCypher
import com.stephensookra.everyheir.engine.EngineVersion
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class EngineShellTest {
    private val assets = InstrumentationRegistry.getInstrumentation().targetContext.assets

    /** The version relate-android.lock names, passed in by the build. */
    private val lockVersion: String =
        requireNotNull(InstrumentationRegistry.getArguments().getString("relateLockVersion")) {
            "the build did not pass relateLockVersion"
        }

    @Test
    fun theVersionComesFromTheBundledStatementAndEqualsTheLockFile() {
        val database = Database.open(":memory:")
        try {
            val version = database.connect().use { EngineVersion.read(it, assets) }
            assertEquals(lockVersion, version)
        } finally {
            database.close()
        }
    }

    @Test
    fun theEngineCellNamesTheVersion() {
        assertEquals("RELATE $lockVersion", EngineVersion.line(assets))
    }

    @Test
    fun aMissingStatementIsRefusedByName() {
        val e = assertThrows(BundledCypher.Missing::class.java) {
            BundledCypher.text(assets, "no_such_statement")
        }
        assertEquals("no_such_statement", e.name)
    }
}
