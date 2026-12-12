package com.example.sample

import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RestController

@RestController
class SampleController {

    @GetMapping("/api/sample")
    fun sampleEndpoint(): String = "ok"

    private fun helper(x: Int): Int = x + 1

    fun runCommand(cmd: String) {
        Runtime.getRuntime().exec(cmd)
    }
}

data class Payload(val id: Long, val name: String)

fun topLevel(s: String): String = s.uppercase()
