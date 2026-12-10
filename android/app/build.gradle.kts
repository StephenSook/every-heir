import java.security.MessageDigest
import javax.inject.Inject
import org.gradle.process.ExecOperations

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

val relateLockVersion: String =
    rootDir.resolve("relate-android.lock").readLines()
        .single { it.startsWith("version=") }
        .substringAfter("=")

android {
    namespace = "com.stephensookra.everyheir"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.stephensookra.everyheir"
        // 26 is the relate-android AAR's floor.
        minSdk = 26
        targetSdk = 36
        versionCode = 3
        versionName = "1.5.0"
        // The engine library ships only these two ABIs. Without this filter JNA's other ABIs
        // would let the APK install on a phone where the engine cannot load.
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // The instrumented tests assert the engine version that relate-android.lock names.
        testInstrumentationRunnerArguments["relateLockVersion"] = relateLockVersion
    }

    // The release key comes from the environment only: android/scripts/release-android.sh sets
    // these three from the keystore outside the repo and its password in the Keychain. No file in
    // the repo names the keystore's path or holds its password. A release package without them
    // fails (see the doFirst below), so an unsigned release is never mistaken for a signed one.
    val releaseStore: String? = System.getenv("EVERY_HEIR_RELEASE_STORE_FILE")
    val releasePassword: String? = System.getenv("EVERY_HEIR_RELEASE_STORE_PASSWORD")
    val releaseAlias: String? = System.getenv("EVERY_HEIR_RELEASE_KEY_ALIAS")
    signingConfigs {
        if (releaseStore != null && releasePassword != null && releaseAlias != null) {
            create("release") {
                storeFile = file(releaseStore)
                storePassword = releasePassword
                keyAlias = releaseAlias
                // A PKCS12 store has one password for the store and its key.
                keyPassword = releasePassword
                storeType = "pkcs12"
            }
        }
    }

    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.findByName("release")
            // No shrinking: the engine library reaches its native code through JNA by name, and
            // every test ran on unshrunk code.
            isMinifyEnabled = false
            isShrinkResources = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures { compose = true }

    packaging {
        // The engine's native library is stored uncompressed and page-aligned in the APK.
        jniLibs.useLegacyPackaging = false
    }
}

/**
 * Copies files into one folder of a variant's assets, byte for byte. The app's copy is the
 * engine's shared statements (the repo's cypher/ folder) as cypher/: the app runs no Cypher
 * that is not in that folder.
 */
abstract class CopyIntoAssets : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.NAME_ONLY)
    abstract val files: ConfigurableFileCollection

    @get:Input
    abstract val folder: Property<String>

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val dir = outputDir.get().asFile.resolve(folder.get())
        dir.deleteRecursively()
        dir.mkdirs()
        files.files.forEach { it.copyTo(dir.resolve(it.name)) }
    }
}

val repoCypher = rootDir.resolve("../cypher")
val bundleCypher = tasks.register<CopyIntoAssets>("bundleCypher") {
    files.from(fileTree(repoCypher) { include("*.cypher") })
    folder.set("cypher")
}

// The court store and the rules-only store (the rules and no family, the store a person's own
// family is entered into), each checked against its MANIFEST.sha256 line before it is bundled.
val engineStores = listOf("data/every-heir.rl", "data/rules-only.rl")
val engineManifest = rootDir.resolve("../data/MANIFEST.sha256")
val bundleStore = tasks.register<CopyIntoAssets>("bundleStore") {
    files.from(engineStores.map { rootDir.resolve("../$it") }, engineManifest)
    folder.set("data")
    doFirst { engineStores.forEach { checkPinned(it, engineManifest) } }
}

/** Fails the build when a file's SHA-256 is not the one [manifest] pins for it. */
fun checkPinned(file: String, manifest: File) {
    val path = "  $file"
    val pinned = manifest.readLines().single { it.endsWith(path) }.removeSuffix(path)
    val actual = MessageDigest.getInstance("SHA-256").digest(rootDir.resolve("../$file").readBytes())
        .joinToString("") { "%02x".format(it) }
    check(actual == pinned) { "$file has SHA-256 $actual, but MANIFEST.sha256 pins $pinned" }
}

// Court exports are checked here and again by the app. The optional manifest is for the pin test.
val courtExports = fileTree(rootDir.resolve("../data/export")) {
    include("*.json")
    exclude("schema.json", "rules-only.json")
}
val courtManifest = (findProperty("everyheirCourtManifest") as String?)?.let(::file) ?: engineManifest
val bundleCourtExport = tasks.register<CopyIntoAssets>("bundleCourtExport") {
    files.from(courtExports)
    folder.set("data/export")
    inputs.file(courtManifest)
    doFirst {
        val pinned = courtManifest.readLines().map { it.substringAfter("  ") }
            .filter { it.startsWith("data/export/") && it.endsWith(".json") }
            .filterNot { it == "data/export/schema.json" || it == "data/export/rules-only.json" }
            .toSet()
        val bundled = courtExports.files.map { "data/export/${it.name}" }.toSet()
        check(pinned == bundled) { "Court exports and their manifest entries differ." }
        bundled.forEach { checkPinned(it, courtManifest) }
    }
}

// The state land page's rules, the same files the web worker reads: each other state's eras and
// quotes (state-checks.json, made by web/scripts/generate-state-checks.py), the release list, the
// worked example, and the rules-only export for Georgia's eras, checked against its manifest line.
val stateRulesExport = "data/export/rules-only.json"
val bundleStates = tasks.register<CopyIntoAssets>("bundleStates") {
    files.from(
        rootDir.resolve("../web/src/engine/state-checks.json"),
        rootDir.resolve("../web/src/engine/state-release.json"),
        rootDir.resolve("../web/src/engine/state-worked-example.json"),
        rootDir.resolve("../$stateRulesExport"),
    )
    inputs.file(engineManifest)
    folder.set("states")
    doFirst { checkPinned(stateRulesExport, engineManifest) }
}

val bundleRefusals = tasks.register<CopyIntoAssets>("bundleRefusals") {
    files.from(rootDir.resolve("../docs/refusals.json"))
    folder.set("docs")
}

val parityExports = tasks.register<CopyIntoAssets>("stageParityExports") {
    // rules-only.json is the rules-only store's export: the rules and no family.
    files.from(fileTree(rootDir.resolve("../data/export")) { include("*.json"); exclude("schema.json", "rules-only.json") })
    folder.set("export")
}

// The rules-only store's export, apart from the families: the election eras the app reads with
// election_eras are checked against its Rule nodes.
val rulesExport = tasks.register<CopyIntoAssets>("stageRulesExport") {
    files.from(rootDir.resolve("../data/export/rules-only.json"))
    folder.set("rules-export")
}

val parityVectors = tasks.register<CopyIntoAssets>("stageParityVectors") {
    files.from(
        rootDir.resolve("../vectors/random.json"),
        rootDir.resolve("../vectors/remote-heirs.json"),
        rootDir.resolve("../vectors/edits.json"),
        rootDir.resolve("../vectors/from-empty.json"),
        rootDir.resolve("../vectors/search-terms.json"),
        rootDir.resolve("../vectors/states.json"),
        rootDir.resolve("../web/tests/fixtures/own-family-vectors.json"),
        rootDir.resolve("../ios/EveryHeirCore/Tests/Vectors/edit-vectors.json"),
    )
    folder.set("vectors")
}

// The recorded edit file has reads and expectations, but no starting facts for six families.
// Ask the same generator for those facts. The expected outcomes still come from the checked-in vectors.
abstract class StageEditFacts : DefaultTask() {
    @get:Inject
    abstract val exec: ExecOperations

    @get:InputFile
    @get:PathSensitive(PathSensitivity.NONE)
    abstract val script: RegularFileProperty

    @get:InputFiles
    @get:PathSensitive(PathSensitivity.NAME_ONLY)
    abstract val generators: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun stage() {
        val input = script.get().asFile
        exec.exec {
            workingDir(input.parentFile.parentFile.parentFile)
            commandLine("uv", "run", "--frozen", "python", "-I", input.path, outputDir.get().asFile.path)
        }
    }
}

val editFacts = tasks.register<StageEditFacts>("stageEditFacts") {
    script.set(rootDir.resolve("scripts/stage-edit-facts.py"))
    generators.from(fileTree(rootDir.resolve("../ios/EveryHeirCore/Tests/Vectors")) {
        include("make_core_vectors.py", "make_edit_vectors.py")
    })
}

abstract class DigestAssets : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.NAME_ONLY)
    abstract val statements: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun digest() {
        val digest = MessageDigest.getInstance("SHA-256")
        val lines = statements.files.sortedBy { it.name }.map { file ->
            val hash = digest.digest(file.readBytes()).joinToString("") { "%02x".format(it) }
            "$hash  ${file.name}"
        }
        outputDir.get().asFile.apply { mkdirs() }.resolve("cypher.sha256").writeText(lines.joinToString("\n"))
    }
}

val cypherDigests = tasks.register<DigestAssets>("stageCypherDigests") {
    statements.from(fileTree(repoCypher) { include("*.cypher") })
}

// The N1 contract spike's input, for the instrumented tests only, from the folder
// -PeveryheirFixtureDir names (ios/scripts/build_fixture_store.py writes it): court, the Relate
// store folder the Python engine wrote and settled from the Reed v. Norman family, with its
// ontology and opt-in inside, and court.json, the figures the engine read back. The store goes
// in as one zip because asset packaging drops dotfiles and the store keeps its schema in
// .relate/. Without the property the spike tests fail; they do not skip.
val spikeFixtureDir: String? = providers.gradleProperty("everyheirFixtureDir").orNull
val zipSpikeStore = tasks.register<Zip>("zipSpikeStore") {
    if (spikeFixtureDir != null) from(spikeFixtureDir) { include("court/**") }
    archiveFileName.set("court.zip")
    destinationDirectory.set(layout.buildDirectory.dir("spike-store"))
    isPreserveFileTimestamps = false
    isReproducibleFileOrder = true
}
val spikeFixtures = tasks.register<CopyIntoAssets>("stageSpikeFixtures") {
    if (spikeFixtureDir != null) {
        files.from(zipSpikeStore)
        files.from(fileTree(spikeFixtureDir) { include("court.json") })
    }
    folder.set("fixtures")
}

// A release APK or AAB is only ever built signed with the release key.
tasks.configureEach {
    if (name == "packageRelease" || name == "signReleaseBundle") {
        doFirst {
            check(System.getenv("EVERY_HEIR_RELEASE_STORE_FILE") != null &&
                System.getenv("EVERY_HEIR_RELEASE_STORE_PASSWORD") != null &&
                System.getenv("EVERY_HEIR_RELEASE_KEY_ALIAS") != null) {
                "no release key: build a release with android/scripts/release-android.sh"
            }
        }
    }
}

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(bundleCypher, CopyIntoAssets::outputDir)
        variant.sources.assets?.addGeneratedSourceDirectory(bundleStore, CopyIntoAssets::outputDir)
        variant.sources.assets?.addGeneratedSourceDirectory(bundleRefusals, CopyIntoAssets::outputDir)
        variant.sources.assets?.addGeneratedSourceDirectory(bundleStates, CopyIntoAssets::outputDir)
        variant.sources.assets?.addGeneratedSourceDirectory(bundleCourtExport, CopyIntoAssets::outputDir)
        variant.androidTest?.sources?.assets
            ?.addGeneratedSourceDirectory(spikeFixtures, CopyIntoAssets::outputDir)
        variant.androidTest?.sources?.assets
            ?.addGeneratedSourceDirectory(parityExports, CopyIntoAssets::outputDir)
        variant.androidTest?.sources?.assets
            ?.addGeneratedSourceDirectory(parityVectors, CopyIntoAssets::outputDir)
        variant.androidTest?.sources?.assets
            ?.addGeneratedSourceDirectory(rulesExport, CopyIntoAssets::outputDir)
        variant.androidTest?.sources?.assets
            ?.addGeneratedSourceDirectory(editFacts, StageEditFacts::outputDir)
        variant.androidTest?.sources?.assets
            ?.addGeneratedSourceDirectory(cypherDigests, DigestAssets::outputDir)
    }
}

dependencies {
    implementation(project(":core"))
    implementation("ai.relatedb:relate-android:$relateLockVersion")
    implementation(platform("androidx.compose:compose-bom:2025.08.00"))
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.compose.material3:material3")

    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    // The Compose test library brings Espresso 3.5.0, which reflects on the hidden
    // InputManager.getInstance. Android 17 removed it, so every Compose test failed on the Pixel
    // 10 at setup. 3.7.0 (the same AndroidX Test release as runner 1.7.0) uses getSystemService.
    androidTestImplementation("androidx.test.espresso:espresso-core:3.7.0")
    androidTestImplementation(platform("androidx.compose:compose-bom:2025.08.00"))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("junit:junit:4.13.2")
}
