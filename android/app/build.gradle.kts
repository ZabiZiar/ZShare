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
        versionCode = 10
        versionName = "7.2-studio-compact-qr"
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
    implementation("androidx.activity:activity:1.9.3")
    implementation("androidx.camera:camera-camera2:1.4.2")
    implementation("androidx.camera:camera-lifecycle:1.4.2")
    implementation("androidx.camera:camera-view:1.4.2")
}
