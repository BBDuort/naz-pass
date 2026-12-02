import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

android {
    namespace = "com.nazpass"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.nazpass"
        minSdk = 26
        targetSdk = 36
        versionCode = 6
        versionName = "2.4.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
    }

    val vectorsFile = rootProject.layout.projectDirectory.file("../spec/vectors.json")
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            it.inputs.file(vectorsFile)
            it.systemProperty("nazpass.vectors", vectorsFile.asFile.absolutePath)
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.icons.extended)
    implementation(libs.jackson.core)
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.compose.test)
    debugImplementation(libs.compose.test.manifest)
}
