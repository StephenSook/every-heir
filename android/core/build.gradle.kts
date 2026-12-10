plugins {
    kotlin("jvm")
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("com.fasterxml.jackson.core:jackson-databind:2.23.0")
}

tasks.test {
    val repo = rootDir.parentFile
    systemProperty("everyheir.repo", repo.absolutePath)
    inputs.files(
        repo.resolve("ios/EveryHeirCore/Tests/Vectors/core-vectors.json"),
        repo.resolve("ios/EveryHeirCore/Tests/Vectors/edit-vectors.json"),
        repo.resolve("vectors/random.json"),
        repo.resolve("vectors/search-terms.json"),
        repo.resolve("vectors/opening-and-status.json"),
        repo.resolve("vectors/states.json"),
        repo.resolve("web/src/engine/state-checks.json"),
        repo.resolve("web/src/engine/state-release.json"),
        repo.resolve("web/src/engine/state-worked-example.json"),
        repo.resolve("data/export"),
        repo.resolve("docs/refusals.json"),
    )
}
