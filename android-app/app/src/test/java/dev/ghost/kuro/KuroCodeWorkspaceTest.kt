package dev.ghost.kuro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class KuroCodeWorkspaceTest {
    @Test
    fun importsSeveralLanguagesAndFindsLikelyEntrypoints() {
        val workspace = KuroCodeWorkspace()
        assertTrue(workspace.addFile("main.py", "print('hello')\n# TODO: finish").accepted)
        assertTrue(workspace.addFile("MainActivity.kt", "package demo\nfun main() {}").accepted)
        assertTrue(workspace.addFile("index.ts", "export const ready = true").accepted)

        val report = workspace.inspect()
        assertEquals(3, report.fileCount)
        assertTrue(report.languageCounts.containsKey(KuroSourceLanguage.PYTHON))
        assertTrue(report.languageCounts.containsKey(KuroSourceLanguage.KOTLIN))
        assertTrue(report.languageCounts.containsKey(KuroSourceLanguage.TYPESCRIPT))
        assertTrue(report.likelyEntryPoints.contains("main.py"))
        assertEquals(1, report.todoCount)
    }

    @Test
    fun recognisesCSharpEntryPointThatIsListedAsSupported() {
        val workspace = KuroCodeWorkspace()
        assertTrue(workspace.addFile("Program.cs", "static void Main() {}").accepted)
        val report = workspace.inspect()
        assertTrue(report.languageCounts.containsKey(KuroSourceLanguage.C_SHARP))
        assertTrue(report.likelyEntryPoints.contains("Program.cs"))
    }

    @Test
    fun rejectsUnsupportedBinaryAndOversizedFiles() {
        val workspace = KuroCodeWorkspace()
        assertFalse(workspace.addFile("photo.png", "not really code").accepted)
        assertFalse(workspace.addFile("payload.py", "abc" + 0.toChar() + "def").accepted)
        assertFalse(
            workspace.addFile("large.py", "x".repeat(KuroCodeWorkspace.MAX_FILE_CHARACTERS + 1)).accepted,
        )
        assertTrue(workspace.isEmpty)
    }

    @Test
    fun flagsPossibleSecretsWithoutDisplayingTheSecretValue() {
        val workspace = KuroCodeWorkspace()
        val secret = "SAMPLE_NOT_A_REAL_TOKEN_123456"
        workspace.addFile("config.py", "api_key = \"$secret\"")

        val report = workspace.inspect()
        assertEquals(1, report.possibleSecretCount)
        assertFalse(report.toDisplayText().contains(secret))
    }

    @Test
    fun contextBundleHasAnExplicitCharacterLimitAndOmitsWholeFiles() {
        val workspace = KuroCodeWorkspace()
        workspace.addFile("one.py", "a".repeat(300))
        workspace.addFile("two.py", "b".repeat(300))

        val bundle = workspace.contextBundle(maxCharacters = 400)
        assertTrue(bundle.totalCharacters <= 400)
        assertEquals(1, bundle.files.size)
        assertEquals(1, bundle.omittedFileCount)
    }

    @Test
    fun duplicateFileNamesReceiveSafeDistinctLabelsAndClearRemovesAllContent() {
        val workspace = KuroCodeWorkspace()
        workspace.addFile("Main.kt", "fun a() = 1")
        workspace.addFile("Main.kt", "fun b() = 2")

        assertEquals(listOf("Main.kt", "Main (2).kt"), workspace.summaries().map { it.name })
        workspace.clear()
        assertTrue(workspace.isEmpty)
        assertEquals(0, workspace.inspect().totalCharacters)
    }
}
