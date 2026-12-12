package com.example.vuln

import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.RestController

@RestController
class UserController(private val users: UserRepository) {

    @GetMapping("/api/users/{id}")
    fun getUser(@PathVariable id: Long): User? = users.findById(id).orElse(null)
}
