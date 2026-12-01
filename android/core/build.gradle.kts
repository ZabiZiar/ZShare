plugins { kotlin("jvm") version "2.0.21" }
kotlin { jvmToolchain(17) }
dependencies {
    implementation("org.json:json:20240303")
    testImplementation(kotlin("test-junit"))
}
