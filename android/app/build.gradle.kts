plugins {
    id("com.android.application")
    kotlin("android")
}
android {
    namespace = "org.zshare.app"
    compileSdk = 35
    sourceSets["main"].res.srcDir("../../shared/res")
    defaultConfig {
        applicationId = "org.zshare.app"
        testInstrumentationRunner = "org.zshare.app.TransferInstrumentation"
        minSdk = 30
        targetSdk = 35
        versionCode = 4
        versionName = "7.0-studio-qr"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    implementation(project(":core"))
    implementation("com.google.zxing:core:3.5.3")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
