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
        versionCode = 13
        versionName = "4.1.0"
        manifestPlaceholders["appLabel"] = "NazPass v$versionName"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
    }

    val keystorePath = System.getenv("NAZPASS_KEYSTORE_PATH")
    val keystorePassword = System.getenv("NAZPASS_KEYSTORE_PASSWORD")
    val signingAlias = System.getenv("NAZPASS_KEY_ALIAS")
    val signingPassword = System.getenv("NAZPASS_KEY_PASSWORD")
    val releaseSigning = if (
        !keystorePath.isNullOrBlank() && !keystorePassword.isNullOrBlank() &&
        !signingAlias.isNullOrBlank() && !signingPassword.isNullOrBlank() &&
        file(keystorePath).isFile
    ) {
        signingConfigs.create("release") {
            storeFile = file(keystorePath)
            storePassword = keystorePassword
            keyAlias = signingAlias
            keyPassword = signingPassword
        }
    } else null

    buildTypes {
        release {
            signingConfig = releaseSigning
            isMinifyEnabled = false
            isShrinkResources = false
        }
    }

    packaging.jniLibs.keepDebugSymbols += "**/libandroidx.graphics.path.so"

    val vectorsFile = rootProject.layout.projectDirectory.file("../spec/vectors.json")
    val roundTripScript = rootProject.layout.projectDirectory.file("../spec/round_trip.py")
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            it.inputs.file(vectorsFile)
            it.inputs.file(roundTripScript)
            it.inputs.property("nazpass.pc.python", providers.environmentVariable("NAZPASS_PC_PYTHON").orElse(""))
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
    implementation(libs.androidx.autofill)
    implementation(libs.androidx.biometric)
    implementation(libs.androidx.fragment)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.icons.extended)
    implementation(libs.jackson.core)
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.compose.test)
    debugImplementation(libs.compose.test.manifest)
}
