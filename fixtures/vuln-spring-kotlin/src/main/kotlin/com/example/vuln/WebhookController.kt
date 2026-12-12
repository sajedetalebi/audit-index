package com.example.vuln

import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController

@RestController
class WebhookController {

    @GetMapping("/api/fetch")
    fun fetch(@RequestParam url: String): String {
        // VULN-4: SSRF — user-controlled URL fetched server-side without validation
        val client = HttpClient.newHttpClient()
        val request = HttpRequest.newBuilder().uri(URI.create(url)).build()
        return client.send(request, HttpResponse.BodyHandlers.ofString()).body()
    }
}
