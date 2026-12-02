plugins {
    id("com.android.application")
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
        versionCode = 1
        versionName = "1.0.0"
        // The engine library ships only these two ABIs. Without this filter JNA's other ABIs
        // would let the APK install on a phone where the engine cannot load.
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // The instrumented tests assert the engine version that relate-android.lock names.
        testInstrumentationRunnerArguments["relateLockVersion"] = relateLockVersion
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    packaging {
        // The engine's native library is stored uncompressed and page-aligned in the APK.
        jniLibs.useLegacyPackaging = false
    }
}

/**
 * Copies the engine's shared statements (the repo's cypher/ folder) into the app's assets as
 * cypher/, byte for byte. The app runs no Cypher that is not in this folder.
 */
abstract class BundleCypher : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.NAME_ONLY)
    abstract val statements: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val dir = outputDir.get().asFile.resolve("cypher")
        dir.deleteRecursively()
        dir.mkdirs()
        statements.files.forEach { it.copyTo(dir.resolve(it.name)) }
    }
}

val repoCypher = rootDir.resolve("../cypher")
val bundleCypher = tasks.register<BundleCypher>("bundleCypher") {
    statements.from(fileTree(repoCypher) { include("*.cypher") })
}

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(bundleCypher, BundleCypher::outputDir)
    }
}

dependencies {
    implementation("ai.relatedb:relate-android:$relateLockVersion")

    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
}
