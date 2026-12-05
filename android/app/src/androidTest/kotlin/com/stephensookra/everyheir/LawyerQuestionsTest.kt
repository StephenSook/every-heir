package com.stephensookra.everyheir

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/** The worksheet's questions for a lawyer, the web's lawyer-questions.test.ts case for case. */
@RunWith(AndroidJUnit4::class)
class LawyerQuestionsTest {
    private val sale =
        "Ask your lawyer: has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds."
    private val sign = "Ask your lawyer: who must sign for each owner listed here?"
    private val assumes = "Ask your lawyer: does each line under \"What these shares assume\" hold for this family?"

    @Test
    fun withNothingMissingAndNothingAssumedItAsksAboutSalesAndWhoSigns() {
        assertEquals(listOf(sale, sign), LawyerQuestions.questions(emptyList(), false))
    }

    @Test
    fun namesEachOwnerWithFactsStillMissingFirst() {
        assertEquals(
            "Ask your lawyer: what record would settle the facts still missing for J. C. Reed?",
            LawyerQuestions.questions(listOf("J. C. Reed"), false).first(),
        )
        assertTrue(LawyerQuestions.questions(listOf("A", "B"), false)[0].contains("missing for A and B?"))
        assertTrue(LawyerQuestions.questions(listOf("A", "B", "C"), false)[0].contains("missing for A, B and C?"))
    }

    @Test
    fun asksWhetherTheAssumptionsHoldWhenTheWorksheetListsThem() {
        assertEquals(listOf(assumes, sale, sign), LawyerQuestions.questions(emptyList(), true))
    }

    @Test
    fun keepsToThreeQuestionsDroppingWhoSignsWhenBothConditionsShow() {
        val asked = LawyerQuestions.questions(listOf("J. C. Reed"), true)
        assertEquals(3, asked.size)
        assertEquals(listOf(assumes, sale), asked.drop(1))
    }

    @Test
    fun everyQuestionIsAQuestionForALawyerNeverAdvice() {
        val advice = Regex("\\b(should|must not|you must|we recommend|file|sue)\\b", RegexOption.IGNORE_CASE)
        for ((missing, assumed) in listOf(emptyList<String>() to false, listOf("A") to true)) {
            for (question in LawyerQuestions.questions(missing, assumed)) {
                assertTrue(question, question.startsWith("Ask your lawyer: "))
                assertTrue(question, question.contains("?"))
                assertFalse(question, advice.containsMatchIn(question))
            }
        }
    }
}
