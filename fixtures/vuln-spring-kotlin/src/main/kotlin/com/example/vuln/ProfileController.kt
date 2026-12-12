package com.example.vuln

import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RestController

@RestController
class ProfileController(private val users: UserRepository) {

    @PostMapping("/api/profile")
    fun updateProfile(@RequestBody update: User): User {
        // VULN-2: body binds directly to the entity — clients can set role and id
        return users.save(update)
    }
}
