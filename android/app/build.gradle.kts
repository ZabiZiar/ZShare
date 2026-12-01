plugins {
    id("com.android.application") version "8.7.3"
    kotlin("android") version "2.0.21"
}
android {
    namespace = "org.zshare.app"
    compileSdk = 35
    defaultConfig {
        applicationId = "org.zshare.app"
        minSdk = 30
        targetSdk = 35
        versionCode = 1
        versionName = "7.0-dev"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
dependencies { implementation(project(":core")) }
