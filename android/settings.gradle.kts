pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        // relate-android 1.5.1 is not on Maven Central. scripts/fetch-relate-aar.sh puts the
        // pinned AAR and POM here and refuses any file whose hash differs from relate-android.lock.
        maven {
            url = uri("local-maven")
            content { includeGroup("ai.relatedb") }
        }
        google()
        mavenCentral()
    }
}

rootProject.name = "EveryHeir"
include(":app")
include(":core")
