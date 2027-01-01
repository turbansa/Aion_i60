plugins {
    id("com.android.application")
    kotlin("android")
}

android {
    namespace = "org.aionlink.open"
    compileSdk = 35

    defaultConfig {
        applicationId = "org.aionlink.mirror.redmi"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0-experimental"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_21
        targetCompatibility = JavaVersion.VERSION_21
    }
}

kotlin {
    jvmToolchain(21)
}

dependencies {
    implementation(project(":protocol-iccoa"))
    implementation(project(":transport-bluetooth"))
    implementation(project(":transport-wifi"))
    implementation(project(":projection"))
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.1")
    testImplementation("junit:junit:4.13.2")
}
