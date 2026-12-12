package com.example.vuln

import org.springframework.boot.autoconfigure.SpringBootApplication
import org.springframework.boot.runApplication

@SpringBootApplication
class VulnApplication

fun main(args: Array<String>) {
    runApplication<VulnApplication>(*args)
}
